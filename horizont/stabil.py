#!/usr/bin/env python3
"""Volle 3D-Stabilisierung (wie FlowState) und Motiv-Tracking fuer Insta360-X5-Aufnahmen.
Full 3D stabilization (FlowState-like) and subject tracking (Deep-Track-like) for Insta360 X5 recordings.

  stabil.py drehung   FILE.insv [--versatz S]                -> FILE.horizont.json (yaw/pitch/roll per frame, world stays still)
  stabil.py equirect  FILE.insv EQ.mp4 --ab A --dauer D [--breite 2048]   working video for measuring/tracking
  stabil.py versatz   FILE.insv EQ.mp4 [--ab A]               measure the gyro <-> video time offset (X5: 0.00 s)
  stabil.py ruhe      FILE.insv EQ.mp4 --ab A --yaw Y --pitch P   residual motion of a fixed view in pixels
  stabil.py ausschnitt FILE.insv EQ.mp4 OUT.png --ab A --bild N --yaw Y --pitch P [--fov 90]
                      stabilized 480x480 view to read the tracking box (x,y,w,h) from
  stabil.py verfolgen FILE.insv EQ.mp4 PATH.json --ab A --box x,y,w,h --yaw Y --pitch P [--bild N] [--fov 90]
                      track the subject and write a ready camera path ("basis": "imu") for pano360.py render
Needs numpy, opencv-contrib-python, telemetry-parser (see requirements.txt).
"""
import argparse, json, math, subprocess, sys
from pathlib import Path
import numpy as np, cv2
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER)); sys.path.insert(0, str(HIER.parent))
import imu, remap as rm
import pano360 as p
from horizont import M_X5

# ------------------------------------------------------------------ Orientierung (Mahony-Filter)
def quat_mul(a, b):
    w1, x1, y1, z1 = a; w2, x2, y2, z2 = b
    return np.array([w1*w2 - x1*x2 - y1*y2 - z1*z2, w1*x2 + x1*w2 + y1*z2 - z1*y2,
                     w1*y2 - x1*z2 + y1*w2 + z1*x2, w1*z2 + x1*y2 - y1*x2 + z1*w2])

def quat_R(q):
    w, x, y, z = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)],
                     [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])

def orientierung(t, gyro, acc, kp=0.6, unten=np.array([0, 1.0, 0]), q0=None):
    """R_wb je Sample (Koerper -> Welt), Welt: +y = unten (wie v360), Gier frei (Start = 0)."""
    w = np.radians(gyro)
    a0 = acc[:200].mean(0); a0 /= np.linalg.norm(a0)
    # Startlage: Koerper-'unten' (a0) auf Welt-unten drehen
    v = np.cross(a0, unten); s = np.linalg.norm(v); c = float(a0 @ unten)
    q = np.array([1.0, 0, 0, 0]) if s < 1e-8 else np.r_[math.cos(math.atan2(s, c) / 2), v / s * math.sin(math.atan2(s, c) / 2)]
    if q0 is not None: q = np.array(q0, float)
    out = np.empty((len(t), 4))
    for i in range(len(t)):
        dt = abs(t[i] - t[i - 1]) if i else 0.0
        an = np.linalg.norm(acc[i]); om = w[i].copy()
        if 6.0 < an < 14.0:
            R = quat_R(q); g_est = R.T @ unten          # Welt-unten im Koerper
            om = om + kp * np.cross(acc[i] / an, g_est) * (1.0 if abs(an - 9.81) < 1.5 else 0.3)
        th = np.linalg.norm(om) * dt
        if th > 0:
            ax = om / np.linalg.norm(om); dq = np.r_[math.cos(th / 2), ax * math.sin(th / 2)]
            q = quat_mul(q, dq); q /= np.linalg.norm(q)
        out[i] = q
    return out

# IMU-Achsen (Gyro und Beschleunigung) -> v360-Kamerarahmen, fuer die volle Drehung eingemessen 30.11.2026 an der
# J-Train-Aufnahme (alle 48 Achsenvarianten gegen Stillstand fester Weltblicke getestet, eindeutig beste).
M_IMU = np.array([[0, -1, 0], [-1, 0, 0], [0, 0, -1]], float)

def basis_je_bild(pfad, versatz=0.0):
    r = imu.lesen(pfad)
    t, g, a = r
    G, A = g @ M_IMU.T, a @ (-M_IMU).T  # Beschleunigung: Gegenkraft -> Vorzeichen umdrehen
    Q = orientierung(t, G, A)
    # Anfang: Filter braucht ~2 s zum Einschwingen -> ab 3 s rueckwaerts rechnen und fuer die ersten 3 s nehmen
    k = int(np.searchsorted(t, min(3.0, t[-1] / 2)))
    if k > 10:
        Qb = orientierung(t[k::-1], -G[k::-1], A[k::-1], q0=Q[k])[::-1]
        w = np.clip((t[:k + 1] - (t[k] - 1.0)) / 1.0, 0, 1)[:, None]   # letzte Sekunde weich ueberblenden
        mix = Qb * (1 - w) + Q[:k + 1] * w * np.sign((Qb * Q[:k + 1]).sum(1))[:, None]
        Q[:k + 1] = mix / np.linalg.norm(mix, axis=1)[:, None]
    q = p.Quelle(pfad); fps = q.fps; n = int(q.dauer * fps) + 1
    tv = np.arange(n) / fps + versatz
    idx = np.clip(np.searchsorted(t, tv), 0, len(t) - 1)
    ypr = []
    for i in idx:
        Rb = quat_R(Q[i]).T                 # Basis-Drehung fuer v360 (Ausgabe in Weltkoordinaten)
        ypr.append(p.to_ypr(Rb.tolist()))
    return fps, np.array(ypr)

def speichern(pfad, fps, ypr, versatz, extra=None):
    ziel = Path(pfad).with_suffix('.horizont.json')
    alt = json.loads(ziel.read_text()) if ziel.exists() else {}
    d = {'quelle': str(pfad), 'fps': fps, 'yaw': [round(x, 3) for x in ypr[:, 0]], 'pitch': [round(x, 3) for x in ypr[:, 1]],
         'roll': [round(x, 3) for x in ypr[:, 2]], 'versatz_s': versatz, 'art': 'voll (Gyro+Beschleunigung, Welt still)'}
    if extra: d.update(extra)
    ziel.write_text(json.dumps(d)); return ziel

def stillstand(eqs, ypr_fn, fps, schritt=2):
    """Mittlere Bildaenderung fester Weltblicke (kleiner = ruhiger)."""
    d = []
    for y in (0, 90, 180, 270):
        prev = None
        for k in range(0, len(eqs), schritt):
            im = cv2.cvtColor(rm.flach(eqs[k], rm.rot_ypr(*ypr_fn(k / fps)) @ rm.rot_ypr(y, 0, 0), 70, 160, 160),
                              cv2.COLOR_BGR2GRAY).astype(float)
            im = cv2.GaussianBlur(im, (5, 5), 0)
            if prev is not None: d.append(np.mean(np.abs(im - prev)))
            prev = im
    return float(np.mean(d))

def versatz_kalibrieren(pfad, eqvideo, ab=0.0, bilder=360):
    """Zeitversatz Gyro<->Video: Stillstand fester Weltblicke fuer Versaetze -0,1..+0,1 s, dann fein (0,005 s)."""
    eqs = [f for i, f in zip(range(bilder), frames(eqvideo))]
    q = p.Quelle(pfad); fps = q.fps; ergebnis = {}
    def wert(off):
        if off not in ergebnis:
            f2, ypr = basis_je_bild(pfad, off); fn = ypr_funktion(f2, ypr)
            ergebnis[off] = stillstand(eqs, lambda ts: fn(ab + ts), fps)
        return ergebnis[off]
    best = min((wert(round(o, 3)), round(o, 3)) for o in np.arange(-0.1, 0.101, 0.02))
    best = min([best] + [(wert(round(best[1] + o, 3)), round(best[1] + o, 3)) for o in np.arange(-0.015, 0.0151, 0.005)])
    return best[1], {str(k): round(v, 3) for k, v in sorted(ergebnis.items())}

# ------------------------------------------------------------------ Arbeitsvideo equirektangular
def equirect(pfad, aus, ab, dauer, W=2048):
    q = p.Quelle(pfad); k = q.kal; F = k['ih_fov']; H = W // 2
    fc = (f"[1:v]format=gray,loop=-1:1:0[m];[0:v:0]{p.lc(q)},format=yuva420p[a];[a][m]alphamerge,"
          f"v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:interp=linear[v0];"
          f"[0:v:1]{p.lc(q)},v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:"
          f"yaw={k['yaw1']}:pitch={k['pitch1']}:roll={k['roll1']}:interp=linear[v1];[v1][v0]overlay=format=auto,format=yuv420p[out]")
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + p.eingaenge(q, ab, dauer) + ['-filter_complex', fc, '-map', '[out]',
                    '-t', f'{dauer:.3f}', '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', str(aus)], check=True)

def frames(eqvideo):
    cap = cv2.VideoCapture(str(eqvideo))
    while True:
        ok, f = cap.read()
        if not ok: break
        yield f

# ------------------------------------------------------------------ Restbewegung eines festen Blicks
def restbewegung(eqvideo, ab, fps, ypr_fn, yaw, pitch, fov=70, w=480, h=480, max_bilder=None):
    """Fester Weltblick: Merkmale von Bild zu Bild verfolgen; mittlere Verschiebung (px, bezogen auf 1080 Breite)."""
    prev = None; wege = []; dr = []
    for i, eq in enumerate(frames(eqvideo)):
        if max_bilder and i >= max_bilder: break
        b = ypr_fn(ab + i / fps)
        R = rm.rot_ypr(*b) @ rm.rot_ypr(yaw, pitch, 0)
        im = cv2.cvtColor(rm.flach(eq, R, fov, w, h), cv2.COLOR_BGR2GRAY)
        if prev is not None:
            p0 = cv2.goodFeaturesToTrack(prev, 200, 0.01, 8)
            if p0 is not None:
                p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, im, p0, None)
                d = (p1 - p0)[st[:, 0] == 1].reshape(-1, 2)
                if len(d) > 10:
                    m = np.median(d, axis=0); wege.append(m)
        prev = im
    wege = np.array(wege) * (1080 / w)
    if not len(wege): return None
    pos = np.cumsum(wege, axis=0)
    return {'bilder': len(wege) + 1, 'zittern_px_median': round(float(np.median(np.linalg.norm(wege, axis=1))), 2),
            'zittern_px_p95': round(float(np.percentile(np.linalg.norm(wege, axis=1), 95)), 2),
            'drift_px_gesamt': round(float(np.linalg.norm(pos[-1])), 1),
            'max_abweichung_px': round(float(np.max(np.linalg.norm(pos, axis=1))), 1)}

def ypr_funktion(fps, ypr):
    n = len(ypr)
    def f(ts):
        x = max(0.0, min(n - 1.0, ts * fps)); i = int(x); u = x - i; j = min(i + 1, n - 1)
        a, b = ypr[i], ypr[j]
        if abs(b[0] - a[0]) > 180: return tuple(a)
        return tuple(a + (b - a) * u)
    return f

# ------------------------------------------------------------------ Motiv-Tracking
def richtung(u, v, w, h, fov, R):
    t = math.tan(math.radians(fov) / 2)
    d = np.array([(u / w * 2 - 1) * t, (v / h * 2 - 1) * t * h / w, 1.0]); d = R @ (d / np.linalg.norm(d))
    return math.degrees(math.atan2(d[0], d[2])), math.degrees(math.asin(max(-1, min(1, -d[1]))))

def verfolgen(eqvideo, ab, fps, ypr_fn, yaw0, pitch0, box, fov=70, w=480, h=480, zeigen=None, start=0):
    """Ziel in einem perspektivischen Ausschnitt um das Ziel verfolgen (CSRT), Rueckrechnung in Welt-yaw/pitch.
    box = (x, y, bw, bh) im Startausschnitt (yaw0/pitch0, fov, w x h). Liefert je Bild yaw, pitch, Winkelhoehe, ok."""
    cy, cp = yaw0, pitch0; tr = None; erg = []; fpx = (w / 2) / math.tan(math.radians(fov) / 2)
    for i, eq in enumerate(frames(eqvideo)):
        if i < start: continue
        b = ypr_fn(ab + i / fps)
        Rv = rm.rot_ypr(*b) @ rm.rot_ypr(cy, cp, 0)
        im = rm.flach(eq, Rv, fov, w, h)
        if tr is None:
            tr = cv2.TrackerCSRT_create(); tr.init(im, tuple(int(x) for x in box)); ok, bb = True, box
        else:
            ok, bb = tr.update(im)
        if ok:
            x, y, bw, bh = bb; u, v = x + bw / 2, y + bh / 2
            # Richtung in Weltkoordinaten (Basis herausrechnen: nur Blickdrehung)
            ty, tp = richtung(u, v, w, h, fov, rm.rot_ypr(cy, cp, 0))
            ang = math.degrees(2 * math.atan(bh / 2 / fpx))
            erg.append({'i': i, 'yaw': ty, 'pitch': tp, 'hoehe_grad': ang, 'ok': True})
            if zeigen is not None and i % 15 == 0:
                cv2.rectangle(im, (int(x), int(y)), (int(x + bw), int(y + bh)), (0, 0, 255), 2)
                cv2.putText(im, f'{i / fps:.1f}s', (5, 20), 0, 0.6, (0, 255, 255), 2); zeigen.append(im)
            # Ausschnitt neu zentrieren, wenn das Ziel aus der Mitte laeuft; Tracker mit neuer Lage starten
            if abs(u - w / 2) > w * 0.18 or abs(v - h / 2) > h * 0.18:
                cy, cp = ty, tp
                Rv = rm.rot_ypr(*b) @ rm.rot_ypr(cy, cp, 0); im2 = rm.flach(eq, Rv, fov, w, h)
                tr = cv2.TrackerCSRT_create(); tr.init(im2, (int(w / 2 - bw / 2), int(h / 2 - bh / 2), int(bw), int(bh)))
        else:
            erg.append({'i': i, 'yaw': None, 'pitch': None, 'hoehe_grad': None, 'ok': False})
    return erg

class OneEuro:
    def __init__(self, fmin=0.6, beta=0.02, dcut=1.0, totzone=0.0):
        self.fmin, self.beta, self.dcut, self.tz = fmin, beta, dcut, totzone; self.x = None; self.dx = 0.0
    @staticmethod
    def _a(fc, dt): r = 2 * math.pi * fc * dt; return r / (r + 1)
    def __call__(self, x, dt):
        if self.x is None: self.x = x; return x
        if abs(x - self.x) < self.tz: x = self.x  # kleine Bewegungen ignorieren -> ruhige Kamera
        dx = (x - self.x) / dt; a = self._a(self.dcut, dt); self.dx = a * dx + (1 - a) * self.dx
        fc = self.fmin + self.beta * abs(self.dx); a = self._a(fc, dt); self.x = a * x + (1 - a) * self.x
        return self.x

def kamerapfad(erg, fps, ziel_anteil=1 / 3, fov_min=60, fov_max=110, ruhig=1.0, versatz_pitch=0.0):
    """Aus Tracking-Ergebnis geglaettete Keyframes (je Bild) machen; Ziel ~ 1/3 Bildhoehe, verloren -> halten."""
    fy, fp, ff = OneEuro(0.5 / ruhig, 0.01, totzone=0.4 * ruhig), OneEuro(0.5 / ruhig, 0.01, totzone=0.4 * ruhig), OneEuro(0.25 / ruhig, 0.0, totzone=0.8)
    dt = 1 / fps; kf = []; last = None; lastyaw = None
    for e in erg:
        if e['ok']:
            y = e['yaw']
            if lastyaw is not None:
                while y - lastyaw > 180: y -= 360
                while y - lastyaw < -180: y += 360
            lastyaw = y
            vf = min(170, 3.0 / (ziel_anteil * 3) * e['hoehe_grad'] * 3 * ziel_anteil * (1 / ziel_anteil) / 3)
            vf = e['hoehe_grad'] / ziel_anteil
            hf = math.degrees(2 * math.atan(math.tan(math.radians(min(vf, 160)) / 2) * 9 / 16))
            hf = max(fov_min, min(fov_max, hf))
            last = (fy(y, dt), fp(e['pitch'] + versatz_pitch, dt), ff(hf, dt))
        if last is None: continue
        kf.append({'t': round(e['i'] / fps, 4), 'yaw': round(last[0], 3), 'pitch': round(last[1], 3), 'fov': round(last[2], 2), 'ease': 'linear'})
    return kf


# ------------------------------------------------------------------ Kommandozeile
def _ypr_fn(pfad):
    d = json.loads(Path(pfad).with_suffix('.horizont.json').read_text())
    if 'yaw' not in d: raise SystemExit('Erst "stabil.py drehung" ausfuehren / run "stabil.py drehung" first.')
    return d['fps'], ypr_funktion(d['fps'], np.c_[d['yaw'], d['pitch'], d['roll']])

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('drehung', aliases=['stabilize']); a.add_argument('datei'); a.add_argument('--versatz', '--offset', type=float, default=0.0)
    a = sp.add_parser('equirect'); a.add_argument('datei'); a.add_argument('aus')
    a.add_argument('--ab', '--start', type=float, default=0.0); a.add_argument('--dauer', '--duration', type=float, required=True)
    a.add_argument('--breite', '--width', type=int, default=2048)
    a = sp.add_parser('versatz', aliases=['offset']); a.add_argument('datei'); a.add_argument('eq'); a.add_argument('--ab', '--start', type=float, default=0.0)
    a = sp.add_parser('ruhe', aliases=['residual']); a.add_argument('datei'); a.add_argument('eq')
    a.add_argument('--ab', '--start', type=float, default=0.0); a.add_argument('--yaw', type=float, default=0); a.add_argument('--pitch', type=float, default=0)
    a = sp.add_parser('ausschnitt', aliases=['crop']); a.add_argument('datei'); a.add_argument('eq'); a.add_argument('aus')
    a.add_argument('--ab', '--start', type=float, default=0.0); a.add_argument('--bild', '--frame', type=int, default=0)
    a.add_argument('--yaw', type=float, default=0); a.add_argument('--pitch', type=float, default=0); a.add_argument('--fov', type=float, default=90)
    a = sp.add_parser('verfolgen', aliases=['track']); a.add_argument('datei'); a.add_argument('eq'); a.add_argument('aus')
    a.add_argument('--ab', '--start', type=float, default=0.0); a.add_argument('--bild', '--frame', type=int, default=0)
    a.add_argument('--box', required=True, help='x,y,w,h in the 480x480 crop'); a.add_argument('--yaw', type=float, default=0)
    a.add_argument('--pitch', type=float, default=0); a.add_argument('--fov', type=float, default=90)
    a.add_argument('--ziel-anteil', '--target-share', type=float, default=0.42, help='subject height as share of frame height')
    a.add_argument('--fov-min', type=float, default=62); a.add_argument('--fov-max', type=float, default=85)
    args = ap.parse_args()
    cmd = {'stabilize': 'drehung', 'offset': 'versatz', 'residual': 'ruhe', 'crop': 'ausschnitt', 'track': 'verfolgen'}.get(args.cmd, args.cmd)
    if cmd == 'drehung':
        fps, ypr = basis_je_bild(args.datei, args.versatz); print(speichern(args.datei, fps, ypr, args.versatz))
    elif cmd == 'equirect':
        equirect(args.datei, args.aus, args.ab, args.dauer, args.breite)
    elif cmd == 'versatz':
        print(json.dumps(versatz_kalibrieren(args.datei, args.eq, args.ab)))
    elif cmd == 'ruhe':
        fps, fn = _ypr_fn(args.datei)
        print(json.dumps(restbewegung(args.eq, args.ab, fps, fn, args.yaw, args.pitch), indent=1))
    elif cmd == 'ausschnitt':
        fps, fn = _ypr_fn(args.datei)
        for i, eq in enumerate(frames(args.eq)):
            if i == args.bild:
                R = rm.rot_ypr(*fn(args.ab + i / fps)) @ rm.rot_ypr(args.yaw, args.pitch, 0)
                cv2.imwrite(args.aus, rm.flach(eq, R, args.fov, 480, 480)); print(args.aus); break
    else:
        fps, fn = _ypr_fn(args.datei)
        box = tuple(float(x) for x in args.box.split(','))
        erg = verfolgen(args.eq, args.ab, fps, fn, args.yaw, args.pitch, box, fov=args.fov, start=args.bild)
        kf = kamerapfad(erg, fps, ziel_anteil=args.ziel_anteil, fov_min=args.fov_min, fov_max=args.fov_max)
        if not kf: raise SystemExit('Ziel nicht gefunden / subject not found.')
        dauer = float(int(cv2.VideoCapture(str(args.eq)).get(cv2.CAP_PROP_FRAME_COUNT)) / fps)
        pfad = {'quelle_ab': args.ab, 'dauer': round(dauer, 3), 'basis': 'imu', 'ton': 'original', 'keyframes': kf}
        Path(args.aus).write_text(json.dumps(pfad, indent=1))
        print(f"{args.aus}: {sum(e['ok'] for e in erg)}/{len(erg)} frames tracked")

if __name__ == '__main__':
    main()
