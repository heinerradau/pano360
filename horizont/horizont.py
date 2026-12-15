#!/usr/bin/env python3
"""Horizont aus den Bewegungsdaten (Gyro + Beschleunigung) einer Insta360-X5-Aufnahme.

  horizont.py daten DATEI.insv            -> DATEI.horizont.json (pitch/roll je Videobild, fuer pano360 "basis": "imu")
  horizont.py pruefen DATEI PFAD.json AUSDIR [--alle 0.5]
        Pruefbilder alle 0,5 s (4 Blickrichtungen auf Augenhoehe), misst die Neigung senkrechter Kanten,
        meldet Abweichungen > 1 Grad, schreibt pruefung.json + Kontaktbogen.
Horizon from the X5 motion data (gyro + accelerometer); 'pruefen' = check frames + edge measurement.
Needs numpy, opencv-python, telemetry-parser (see requirements.txt).
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np, cv2
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER)); sys.path.insert(0, str(HIER.parent))
import imu, remap as rm

# IMU-Achsen -> v360-Kamerarahmen (x rechts, y unten, z vorne der vorderen Linse); eingemessen 29.11.2026
# an drei NYC-Aufnahmen (J-Train, Ben's Pizza, Washington Square) ueber senkrechte Kanten + Himmel oben.
M_X5 = np.array([[0, 1, 0], [1, 0, 0], [0, 0, 1]], float)

def daten(pfad, fps=None):
    r = imu.lesen(pfad)
    if r is None: raise SystemExit('Keine Bewegungsdaten in der Datei (Zeitraffer der X5 speichern keine).')
    t, g, a = r
    G = imu.schwerkraft(t, g, a)
    import pano360 as p
    q = p.Quelle(pfad); fps = fps or q.fps
    n = int(q.dauer * fps) + 1; tv = np.arange(n) / fps
    idx = np.clip(np.searchsorted(t, tv), 0, len(t) - 1)
    pr = [imu.basis_aus_g(M_X5 @ G[i]) for i in idx]
    out = {'quelle': str(pfad), 'fps': fps, 'pitch': [round(b[1], 3) for b in pr], 'roll': [round(b[2], 3) for b in pr],
           'achsen': M_X5.astype(int).tolist(), 'hinweis': 'basis = (0, pitch, roll) je Videobild; Schwerkraft = unten'}
    ziel = Path(pfad).with_suffix('.horizont.json'); ziel.write_text(json.dumps(out))
    return ziel, out

def pruefen(pfad, pfadjson, aus, alle=0.5):
    import pano360 as p
    q = p.Quelle(pfad); pf = p.json_laden(pfadjson)
    aus = Path(aus); aus.mkdir(parents=True, exist_ok=True)
    t0 = float(pf.get('quelle_ab', 0)); dauer = float(pf['dauer'])
    bfn = p.basis_funktion(q, pf)
    erg = []; zeilen = []
    for k in range(int(dauer / alle) + 1):
        ts = t0 + k * alle
        eqp = aus / f'_eq_{ts:.2f}.png'; p.equirect_bild(q, ts, eqp, W=2048); eq = cv2.imread(str(eqp)); eqp.unlink()
        b = bfn(ts); R0 = rm.rot_ypr(*b)
        bilder = []; devs = []
        for y in (0, 90, 180, 270):
            im = rm.flach(eq, R0 @ rm.rot_ypr(y, 0, 0), 75, 270, 480)
            v, n = rm.vertikal_abweichung(im)
            devs.append(None if v is None else round(v, 2))
            cv2.putText(im, f'{ts:.1f}s y{y} ' + ('-' if v is None else f'{v:+.1f}'), (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 0, 255) if (v is not None and abs(v) > 1) else (0, 255, 255), 2)
            bilder.append(im)
        zeilen.append(np.hstack(bilder))
        gueltig = [abs(d) for d in devs if d is not None]
        erg.append({'t': round(ts, 2), 'basis': [round(x, 2) for x in b], 'abweichung_je_richtung': devs,
                    'max': max(gueltig) if gueltig else None})
    cv2.imwrite(str(aus / 'pruefbogen.jpg'), np.vstack(zeilen), [cv2.IMWRITE_JPEG_QUALITY, 85])
    meld = [e for e in erg if e['max'] is not None and e['max'] > 1.0]
    (aus / 'pruefung.json').write_text(json.dumps({'pruefpunkte': erg, 'ueber_1_grad': meld}, indent=1))
    return erg, meld

def kanten_basis(eqs, grob=3, fein=(1, 0.5), bereich=24):
    """Feste Basis (pitch, roll) fuer stehende Kamera ohne Bewegungsdaten: senkrechte Kanten in 8 Blickrichtungen
    moeglichst senkrecht, Himmel oben. eqs: Liste equirektangularer Bilder."""
    def guete(p, r):
        R0 = rm.rot_ypr(0, p, r); dev = []; hell = 0
        for eq in eqs:
            for y in range(0, 360, 45):
                im = rm.flach(eq, R0 @ rm.rot_ypr(y, 0, 0), 75, 180, 320)
                v, n = rm.vertikal_abweichung(im)
                if v is not None: dev.append(abs(v))
                hell += float(im[:80].mean() - im[-80:].mean())
        if len(dev) < 4: return 99
        return float(np.median(dev)) - (0 if hell > 0 else -5)
    best = min(((guete(p, r), p, r) for p in range(-bereich, bereich + 1, grob) for r in range(-bereich, bereich + 1, grob)))
    for st in fein:
        _, p0, r0 = best
        best = min([best] + [(guete(p0 + i * st, r0 + j * st), p0 + i * st, r0 + j * st) for i in range(-3, 4) for j in range(-3, 4)])
    return best

def _guete(eq, b, views=(0, 90, 180, 270)):
    R0 = rm.rot_ypr(*b); d = []
    for y in views:
        v, n = rm.vertikal_abweichung(rm.flach(eq, R0 @ rm.rot_ypr(y, 0, 0), 75, 270, 480))
        if v is not None: d.append(abs(v))
    return (float(np.mean(d)) if d else None), len(d)

def feinausgleich(pfad, t0, t1, alle=0.5, bereich=8):
    """Bildbasierte Nachkorrektur der Gyro-Basis: je Pruefpunkt kleine Drehung (dp, dr), die senkrechte Kanten in
    4 Blickrichtungen am besten senkrecht stellt. Ergebnis geglaettet in <datei>.horizont.json als 'korrektur'."""
    import pano360 as p
    q = p.Quelle(pfad); bf = p.basis_funktion(q, {'basis': 'imu'})
    hz = Path(pfad).with_suffix('.horizont.json'); d = json.loads(hz.read_text())
    kor = {float(k): v for k, v in d.get('korrektur', {}).items()}
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    ts = t0
    while ts <= t1 + 1e-6:
        e = tmp / 'eq.png'; p.equirect_bild(q, ts, e, W=2048); eq = cv2.imread(str(e))
        b = bf(ts)
        g0, n0 = _guete(eq, b)
        best = (g0 if g0 is not None else 99, 0.0, 0.0)
        if n0 >= 1:
            for st, rng in ((1.0, bereich), (0.25, 1)):
                _, p0, r0 = best
                for i in np.arange(-rng, rng + 1e-6, st):
                    for j in np.arange(-rng, rng + 1e-6, st):
                        g, n = _guete(eq, p.compose(b, (0, p0 + i, r0 + j)))
                        if g is not None and n >= max(2, n0) and g < best[0]: best = (g, p0 + i, r0 + j)
        kor[round(ts, 2)] = [round(best[1], 2), round(best[2], 2)]
        print(f'{ts:.1f}s vorher {g0} -> nachher {best[0]:.2f}  korrektur {best[1]:+.2f} {best[2]:+.2f}', flush=True)
        ts += alle
    d['korrektur'] = {str(k): v for k, v in sorted(kor.items())}
    hz.write_text(json.dumps(d))
    return d['korrektur']

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('daten', aliases=['data'], help='horizon from gyro -> FILE.horizont.json'); a.add_argument('datei')
    a = sp.add_parser('pruefen', aliases=['check'], help='check frames + tilt of vertical edges'); a.add_argument('datei'); a.add_argument('pfad'); a.add_argument('aus'); a.add_argument('--alle', type=float, default=0.5)
    args = ap.parse_args()
    if args.cmd in ('daten', 'data'):
        z, o = daten(args.datei); print(z, 'pitch', min(o['pitch']), max(o['pitch']), 'roll', min(o['roll']), max(o['roll']))
    else:
        erg, meld = pruefen(args.datei, args.pfad, args.aus, args.alle)
        print(f'{len(erg)} Pruefpunkte, {len(meld)} mit Abweichung > 1 Grad')
        for e in meld: print('  ', e['t'], e['abweichung_je_richtung'])
