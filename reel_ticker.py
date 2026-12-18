"""Render a portrait scoreboard from an approved snapshot. No network access."""
import json
import math
import sys
from decimal import Decimal as D
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RED, GREEN, PAPER = "#ff6575", "#70ed98", "#fff9ec"


def metrics(data):
    """Money in EUR. Retain decimal precision until presentation."""
    def num(key):
        value = D(str(data[key]))
        if not value.is_finite():
            raise ValueError(key)
        return value

    def daily(amount, days):
        if num(days) <= 0 or num(amount) < 0:
            raise ValueError(days)
        return num(amount) / num(days)

    fixed = daily("fixed", "fixed_days")
    travel = daily("travel_food", "travel_days")
    burn = fixed + travel
    income = num("income") / num("income_days") if num("income_days") > 0 else None
    if num("base") <= 0 or min(num("spent"), num("earned")) < 0:
        raise ValueError("Invalid base or city totals")
    return dict(fixed=fixed, travel=travel, burn=burn, income=income,
                days=int(max(D(0), num("pot")) // burn) if burn else None,
                index=100 * num("pot") / num("base"))


class Ticker:
    """Artwork in 1080x1920 coordinates. Inputs are loaded once per clip."""
    def __init__(self, data, fonts):
        m = metrics(data)
        face = lambda key, size: ImageFont.truetype(fonts[key], size)
        color = GREEN if m["index"] >= 100 else RED
        self.start = data.get("cover_end")
        self.outro = data.get("outro_start")
        self.end = data.get("clip_end")
        self.header_y = int(data.get("header_y", 213))
        self.caption_y = int(data.get("caption_y", 1428))
        self.backing = (0, 0, 0, 178)
        self.cover = None
        if data.get("cover_bridge"):
            if not self.start or self.start < 1:
                raise ValueError("Cover transition requires at least one second")
            self.cover = Image.new("RGBA", (1080, 520))
            title = ImageDraw.Draw(self.cover)
            title.text((129, 95), data["title"], font=face("display", 144),
                       anchor="lm", fill=PAPER)
            for i, line in enumerate(data["hook"]):
                title.text((130, 224+100*i), line, font=face("story", 91), anchor="lm", fill=PAPER)
            self.badge = Image.new("RGBA", (483, 100))
            ImageDraw.Draw(self.badge).text((241, 48), data["badge"],
                font=face("label", 62), fill=PAPER, anchor="mm")
        self.result = None
        if data.get("show_result"):
            if not (0 <= self.start < self.outro - 4 < self.end - 6):
                raise ValueError("Check cover, body and outro durations")
            delta = D(str(data["earned"])) - D(str(data["spent"]))
            if data.get("single_city_demo") and D(str(data["pot"])) != D(str(data["base"])) + delta:
                raise ValueError("Demo pot must include the city result exactly once")
            accent = RED if delta < 0 else GREEN
            button = "#c8102e" if delta < 0 else "#21743d"
            headline = f"€{abs(delta):,.0f} " + ("SHORT." if delta < 0 else "AHEAD.")
            if not delta:
                headline, accent, button = "BREAK EVEN.", PAPER, "#504849"
            self.result = Image.new("RGBA", (1080, 620))
            self.button = Image.new("RGBA", self.result.size)
            card = ImageDraw.Draw(self.result)
            size = 136
            while face("display", size).getlength(headline) > 745:
                size -= 1
            card.text((132, 105), headline, font=face("display", size), fill=accent, anchor="lm")
            prompt = ("Can I afford to", "draw city #{}?") if delta < 0 else ("Can I do it again", "in city #{}?")
            for i, line in enumerate(prompt):
                card.text((132, 245+90*i), line.format(data["next_city"]), anchor="lm",
                          font=face("story", 75), fill=PAPER)
            card = ImageDraw.Draw(self.button)
            card.rounded_rectangle((132, 417, 707, 495), 5, button)
            card.text((420, 456), "FOLLOW TO FIND OUT", font=face("label", 46), anchor="mm", fill=PAPER)
        self.header = Image.new("RGBA", (1080, 130))
        d = ImageDraw.Draw(self.header)


        def fit(x, y, width, text, key, size, fill):
            font = face(key, size)
            while font.getlength(text) > width and size > 28:
                size -= 1
                font = face(key, size)
            if font.getlength(text) > width:
                raise ValueError("Shorten label: " + text)
            d.text((x, y), text, font=font, anchor="lm", fill=fill)

        fit(101, 73, 111, str(data["day"]), "display", 129, color)
        day = Image.new("RGBA", (56, 35))
        ImageDraw.Draw(day).text((28, 19), "DAY", font=face("display", 40),
                                 fill=PAPER, anchor="mm")
        self.header.alpha_composite(day.transpose(Image.Transpose.ROTATE_90), (76, 61))
        fit(218, 91, 212, data["city"], "display", 60, PAPER)
        fit(474, 96, 201, f'€{D(str(data["pot"])):,.2f}', "narrow", 58, color)
        self.pulse = Image.new("RGBA", self.header.size)
        p = ImageDraw.Draw(self.pulse)
        p.ellipse((443, 81, 456, 94), fill=color)
        if data.get("baseline"):
            p.text((705, 72), "BASE", font=face("narrow", 22), anchor="mm", fill=color)
        else:
            sign = 1 if color == GREEN else -1
            p.polygon([(696, 72+7*sign), (714, 72+7*sign), (705, 72-8*sign)], fill=color)
        p.text((705, 101), f'{m["index"]:.0f}', font=face("bold", 23), anchor="mm", fill=color)
        totals = [float(data[k]) for k in ("spent", "earned")]
        for y, v, col in zip((72, 97), totals, (RED, GREEN)):
            d.rounded_rectangle((743, y, 963, y+14), 7, "#504849")
            if v:
                d.rounded_rectangle((743, y, 743+round(220*v/max(totals)), y+14), 7, col)

        prefix = "~" if data.get("estimate") else ""
        self.fill_widths = [round(220*v/max(totals)) if v else 0 for v in totals]
        self.parts = [self.header.crop(rect) for rect in (
            (70, 0, 214, 130), (214, 50, 436, 130), (469, 50, 680, 130))]
        items = [("DAILY BURN", f'{prefix}€{m["burn"]:.2f}', RED)]
        if m["income"] is not None:
            items.append((data["income_label"], f'€{m["income"]:.2f}', GREEN))
        if m["days"] is not None:
            items.append(("DAYS UNTIL BROKE", f'{prefix}{m["days"]}', PAPER))
        if data.get("detail"):
            items.extend([("SPENT", f"€{totals[0]:,.0f}", RED), ("EARNED", f"€{totals[1]:,.0f}", GREEN)])
        if totals[0]:
            items.append(("RECOVERED", f'{totals[1]/totals[0]:.1%}', GREEN))
        if data.get("detail"):
            items.append(("TRAVEL + FOOD / DAY", f'€{m["travel"]:.2f}', PAPER))
            for label_text, amount in data.get("breakdown", []):
                items.append((label_text, f"€{amount:,.0f}", RED))
            items.append(("CITY", data["progress"], PAPER))
        for code, net in data["cities"]:
            v = D(str(net))
            sign = "+" if v > 0 else "−" if v < 0 else ""
            items.append((code, f"{sign}€{abs(v):,.0f}", GREEN if v > 0 else RED if v < 0 else PAPER))

        label, number = face("narrow", 47), face("bold", 46)
        tape = Image.new("RGBA", (sum(200+math.ceil(label.getlength(k)+number.getlength(v))
                                        for k, v, _ in items), 98), (0, 0, 0, 178))
        d = ImageDraw.Draw(tape)
        x = 0
        for i, (k, v, col) in enumerate(items):
            d.line((x, 27, x, 71), "#968f89", 2)
            x += 30
            d.text((x, 53), k, font=label, anchor="lm", fill=PAPER)
            x += round(label.getlength(k)) + 15
            if i >= len(items)-len(data["cities"]) and col != PAPER:
                a = 1 if col == GREEN else -1
                d.polygon([(x, 49+10*a), (x+24, 49+10*a), (x+12, 49-11*a)], fill=col)
                x += 33
            d.text((x, 48), v, font=number, anchor="lm", fill=col)
            x += round(number.getlength(v)) + 30
        self.width = x
        self.tape = Image.new("RGBA", (x+1080, 98))
        for at in range(0, x+1080, x):
            self.tape.paste(tape.crop((0, 0, x, 98)), (at, 0))
        self.lead = int(data.get("lead_px", 0))
        self.speed = data.get("speed", 185)
        self.captions = []
        for begin, end, lines in data.get("subtitles", []):
            if not 1 <= len(lines) <= 2:
                raise ValueError("Use one or two lines")
            art = Image.new("RGBA", (640, 180))
            draw = ImageDraw.Draw(art)
            font = face("speech", 54)
            for i, line in enumerate(reversed(lines)):
                half = math.ceil(font.getlength(line)/2)
                if half > 294:
                    raise ValueError("Wrap subtitle: " + line)
                y = 151 - 84*i
                draw.rounded_rectangle((300-half, y-60, 340+half, y+22), 8, (21,18,14,220))
                draw.text((320, y), line, font=font, anchor="ms", fill=PAPER)
            self.captions.append((begin, end, art))

    def apply(self, frame, seconds):
        if frame.width*16 != frame.height*9:
            raise ValueError("Expected 9:16")
        scale = frame.width/1080
        def paste(art, x, y):
            a = art.resize((round(art.width*scale), max(1, round(art.height*scale))), Image.Resampling.LANCZOS)
            frame.paste(a, (round(x*scale), round(y*scale)), a)
        pulse = self.pulse.copy()
        intensity = .63 + .37*math.cos(2*math.pi*seconds/1.4)
        pulse.putalpha(pulse.getchannel("A").point(lambda x: x*intensity))
        def ease(t):
            t = min(1., max(0., t))
            return t*t*(3-2*t)

        def faded(art, opacity):
            if opacity >= 1:
                return art
            copy = art.copy()
            copy.putalpha(art.getchannel("A").point(lambda x: x*opacity))
            return copy

        t = seconds - self.start if self.start is not None else seconds
        fade = ease((self.end-seconds)/1.15) if self.end else 1
        if self.start is None or t >= 1.65:
            top = Image.alpha_composite(self.header, pulse)
        else:
            top = Image.new("RGBA", self.header.size)
            draw = ImageDraw.Draw(top)

            for part, x, y, delay, zoom in zip(self.parts, (70, 214, 469), (0, 50, 50),
                                              (.18, .38, .60), (.54, .08, .36)):
                u = ease((t-delay)/.39)
                if u:
                    size = 1 - zoom*(1-u) + zoom*.18*math.sin(math.pi*u)
                    w, h = round(part.width*size), round(part.height*size)
                    sprite = part.resize((w, h), Image.Resampling.LANCZOS)
                    top.alpha_composite(faded(sprite, min(1, u*2)),
                                        (x+(part.width-w)//2, y+(part.height-h)//2+round(10*(1-u))))
            for left, right, delay in [(438, 462, .69), (682, 735, .95)]:
                top.alpha_composite(faded(pulse.crop((left, 50, right, 130)), ease((t-delay)/.24)), (left, 50))
            for i, (y, col) in enumerate(((72, RED), (97, GREEN))):
                u = ease((t-1.11-.09*i)/.43)
                if u:
                    draw.rounded_rectangle((743, y, 743+round(220*u), y+14), 7, "#504849")
                    length = round(self.fill_widths[i]*u)
                    if length:
                        draw.rounded_rectangle((743, y, 743+length, y+14), 7, col)
        if self.cover and t < 0:
            arrival = ease(seconds/.22)
            morph = ease(1 + t/.56)
            visibility = arrival * (1-ease(1+(t+.33)/.29))
            paste(faded(self.cover, visibility), 0, 574)
            badge = Image.new("RGBA", (1080, 1920))
            left = round(132*(1-morph))
            y = round(427*(1-morph) + self.header_y*morph)
            fill = tuple(round(a+(b-a)*morph) for a,b in zip((200,16,46,255), self.backing))
            ImageDraw.Draw(badge).rounded_rectangle(
                (left, y, round(614+465*morph), y+99-round(20*morph)),
                round(7*(1-morph)), fill)
            paste(faded(badge, arrival), 0, 0)
            paste(faded(self.badge, visibility), 132, 427)
        if t >= 0:
            base = Image.new("RGBA", top.size)
            height = 80 if self.cover or self.start is None else round(80*ease(t/.26))
            if height:
                ImageDraw.Draw(base).rectangle((0, 130-height, 1079, 129), fill=self.backing)
            paste(faded(Image.alpha_composite(base, top), fade), 0, self.header_y-50)
        run = t-1.65 if self.start is not None else t
        reveal = ease(run/.42) if self.start is not None else 1
        if self.outro:
            reveal *= ease((self.outro-seconds)/1.6)
        height = round(98*reveal)
        if height:
            offset = round(run*self.speed) - self.lead
            pos = max(0, offset) % self.width
            strip = self.tape.crop((pos, 98-height, pos+1080, 98))
            if offset < 0:
                opening = Image.new("RGBA", strip.size, (0, 0, 0, 178))
                opening.paste(strip, (-offset, 0))
                strip = opening
            paste(strip, 0, self.header_y+80)
        if self.result and seconds >= self.outro:
            dt = seconds-self.outro
            paste(faded(self.result, ease(dt/.3)*fade), 0, 470)
            paste(faded(self.button, ease((dt-.72)/.34)*fade), 0, 470)
        for begin, end, art in self.captions:
            if begin <= seconds < end:
                paste(art, 220, self.caption_y-151)
        return frame


def main(snapshot, font_paths, width, fps):
    """Pipe RGB24 frames through this command between decoder and encoder."""
    overlay = Ticker(json.loads(Path(snapshot).read_text()), json.loads(Path(font_paths).read_text()))
    size = int(width), int(width)*16//9
    frame = 0
    while True:
        buf = sys.stdin.buffer.read(3*size[0]*size[1])
        if not buf:
            break
        image = overlay.apply(Image.frombytes("RGB", size, buf), frame/float(fps))
        sys.stdout.buffer.write(image.tobytes())
        frame += 1


if __name__ == "__main__":
    main(*sys.argv[1:])
