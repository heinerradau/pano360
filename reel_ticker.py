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
        self.header = Image.new("RGBA", (1080, 130))
        d = ImageDraw.Draw(self.header)
        d.rectangle((0, 50, 1079, 129), fill="black")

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
        items = [("DAILY BURN", f'{prefix}€{m["burn"]:.2f}', RED)]
        if m["income"] is not None:
            items.append((data["income_label"], f'€{m["income"]:.2f}', GREEN))
        if m["days"] is not None:
            items.append(("DAYS UNTIL BROKE", f'{prefix}{m["days"]}', PAPER))
        if totals[0]:
            items.append(("RECOVERED", f'{totals[1]/totals[0]:.1%}', GREEN))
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
            a = art.resize((round(art.width*scale), round(art.height*scale)), Image.Resampling.LANCZOS)
            frame.paste(a, (round(x*scale), round(y*scale)), a)
        pulse = self.pulse.copy()
        intensity = .63 + .37*math.cos(2*math.pi*seconds/1.4)
        pulse.putalpha(pulse.getchannel("A").point(lambda x: x*intensity))
        paste(Image.alpha_composite(self.header, pulse), 0, 263)
        pos = round(seconds*self.speed) % self.width
        paste(self.tape.crop((pos, 0, pos+1080, 98)), 0, 393)
        for begin, end, art in self.captions:
            if begin <= seconds < end:
                paste(art, 130, 1050)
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
