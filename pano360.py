#!/usr/bin/env python3
"""pano360 - reframe Insta360 X5 360-degree footage (.insv or equirectangular .mp4) into flat videos (9:16, 16:9, ...),
without Insta360 Studio. Needs only the Python standard library + ffmpeg (+ ImageMagick for contact sheets).
See README.md.

Commands (German original name / English alias):
  edit               PROJECT.json OUT.mp4         render a proxy cut or --master from the originals
  info               FILE                        format, camera, motion data, calibration, sharpness limit
  sehen  / view      FILE [--zeiten N] [--t S]   contact sheet (equirect with degree grid) + 12 flat look-around views
  bild   / frame     FILE OUT.png --t S --yaw Y --pitch P [--roll R] [--fov F]   one flat view as a still
  render             FILE PATH.json OUT.mp4      camera move from keyframes -> H.264, 9:16 or --format 16:9 / 1:1 / 4:5
  folge  / sequence  FILE TEMPLATE.json OUT.mp4  several segments (e.g. the "Heiner style" template) with cuts/transitions
  naht   / seam      FILE [--t S]                re-calibrate the stitching seam for this recording
  stitch             FILE.insv OUT.mp4           full equirectangular video (slow, only if needed)

(Code comments are German - the tool was built for a German artist. Translations welcome.)
"""
import argparse, json, math, os, re, shutil, struct, subprocess, sys, time
from pathlib import Path

HIER = Path(__file__).resolve().parent
CACHE = Path(os.path.expanduser('~/Library/Caches/pano360' if sys.platform == 'darwin' else
                                 os.environ.get('XDG_CACHE_HOME', '~/.cache') + '/pano360'))
MAGICK = shutil.which('magick') or shutil.which('convert') or '/opt/ImageMagick/bin/convert'
INSV_MAGIC = b'8db42d694ccc418790edff439fe026bf'
# Zoomgrenzen (waagerechtes Sichtfeld bei 1080 px Breite), gemessen 29.11.2026 an High Line (zoomstufen.jpg):
# >=30 Grad scharf, 24 Grad gut (leicht weich), 18 Grad sichtbar weich (Hochrechnen 2,2x + HEVC-Kompression).
ZOOM_GUT = 24.0      # darunter Warnung
ZOOM_MIN = 18.0      # darunter Abbruch (ausser Pfad hat "zoom_erzwingen": true)

# ---------------------------------------------------------------- Drehungen (wie ffmpeg v360: q = qy*qp*qr)
def rot_ypr(yaw, pitch, roll):
    a, b, c = (math.radians(v) for v in (yaw, pitch, roll))
    Ry = [[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]
    Rx = [[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]
    Rz = [[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]]
    return mul(mul(Ry, Rx), Rz)

def mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

def to_ypr(R):
    b = math.asin(max(-1, min(1, -R[1][2])))
    a = math.atan2(R[0][2], R[2][2])
    c = math.atan2(R[1][0], R[1][1])
    return tuple(math.degrees(v) for v in (a, b, c))

def compose(*angles):
    R = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    for ypr in angles:
        R = mul(R, rot_ypr(*ypr))
    return to_ypr(R)

def fov_params(proj, hfov, w, h):
    """v360-Sichtfeld-Parameter fuer die Ausgabeprojektion: flat (geradlinig) oder sg (stereographisch, Kugel/Little Planet)."""
    if proj == 'sg':
        v = math.degrees(4 * math.atan(math.tan(math.radians(min(hfov, 359)) / 4) * h / w))
        return {'h_fov': min(hfov, 359.0), 'v_fov': min(v, 359.0)}
    return {'d_fov': dfov_for(hfov, w, h)}

# Ausgabeformate. "fov" in Pfaden gilt immer fuer die KURZE Bildseite: Hochformat = waagerecht, Querformat = senkrecht.
# So ergibt derselbe Pfad in jedem Format dieselbe Vergroesserung (und dieselbe Schaerfegrenze); Querformat zeigt
# einfach mehr links/rechts. Output formats; "fov" always refers to the SHORT side of the frame.
FORMATE = {'9:16': (1080, 1920), '16:9': (1920, 1080), '1:1': (1080, 1080), '4:5': (1080, 1350),
           '4:3': (1440, 1080), '16:9-4k': (3840, 2160), '9:16-4k': (2160, 3840)}

def format_groesse(fmt):
    """'16:9' / '9:16' / ... oder 'BREITExHOEHE' -> (w, h)."""
    if fmt in FORMATE: return FORMATE[fmt]
    try:
        w, h = (int(x) for x in str(fmt).lower().split('x')); return w - w % 2, h - h % 2
    except ValueError:
        raise SystemExit(f"Unbekanntes Format {fmt!r}. Moeglich / possible: {', '.join(FORMATE)} oder WxH, z. B. 1920x1080")

def breiten_fov(fov, w, h, proj='flat'):
    """fov der kurzen Seite -> waagerechtes fov (das v360 bzw. fov_params erwartet)."""
    if w <= h: return fov
    if proj == 'sg':
        return min(359.0, math.degrees(4 * math.atan(math.tan(math.radians(min(fov, 359)) / 4) * w / h)))
    return math.degrees(2 * math.atan(math.tan(math.radians(min(fov, 179)) / 2) * w / h))

def vfov_for(hfov, w, h):
    return math.degrees(2 * math.atan(math.tan(math.radians(hfov) / 2) * h / w))

def dfov_for(hfov, w, h):
    """Diagonales Sichtfeld fuer v360 'd_fov' (flat), aus waagerechtem Sichtfeld."""
    return math.degrees(2 * math.atan(math.tan(math.radians(hfov) / 2) * math.hypot(w, h) / w))

# ---------------------------------------------------------------- Quelle untersuchen
def ffprobe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                          'format=duration,size:stream=index,codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames',
                          '-of', 'json', str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)

def insv_trailer(path):
    """Liest den Insta360-Anhang: Kamera, Firmware, Kalibrierung, Datenbloecke (Gyro usw.)."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        f.seek(size - 72); tail = f.read(72)
        if tail[-32:] != INSV_MAGIC:
            return None
        tsize = struct.unpack('<I', tail[32:36])[0]
        f.seek(size - tsize); d = f.read(tsize)
    end = len(d); p = end - 72
    fmt, rid, isz = struct.unpack('<BBI', d[p - 6:p])
    idx = d[p - 6 - isz:p - 6]
    bloecke = {}
    for i in range(0, len(idx) - 9, 10):
        r, sz, off = struct.unpack('<HII', idx[i:i + 10])
        if r: bloecke[hex(r)] = sz
    txt = re.findall(rb'[ -~]{5,}', d[-6000:])
    txt = [t.decode() for t in txt]
    kamera = next((t for t in txt if t.startswith('Insta360')), '?')
    firmware = next((t for t in txt if re.match(r'v\d+\.\d+', t)), '?').split('*')[0]
    omni = [t for t in txt if t.startswith('2_2.000000_')]
    return {'kamera': kamera, 'firmware': firmware, 'bloecke': bloecke, 'omni': omni[0] if omni else None,
            'anhang_bytes': tsize}

def parse_omni(s):
    """'2_xi_fx_fy_cx_cy_r1_r2_r3_t1_t2_t3_k1_k2_k3_p1_p2_W_H_..._xi_...' -> Liste je Linse."""
    v = s.split('_')
    linsen = []; i = 1
    for _ in range(2):
        xi, fx, fy, cx, cy = map(float, v[i:i + 5])
        k1, k2, k3 = map(float, v[i + 11:i + 14])
        linsen.append(dict(xi=xi, fx=fx, fy=fy, cx=cx, cy=cy, k1=k1, k2=k2, k3=k3))
        i += 17 + 3
    return linsen

class Quelle:
    def __init__(self, path):
        self.path = Path(path)
        pr = ffprobe(self.path)
        vs = [s for s in pr['streams'] if s['codec_type'] == 'video']
        self.dauer = float(vs[0].get('duration') or pr['format']['duration'])
        num, den = vs[0]['avg_frame_rate'].split('/')
        self.fps = float(num) / float(den)
        self.ton = any(s['codec_type'] == 'audio' for s in pr['streams'])
        self.packed = self.path.suffix.lower() == ".lrv"
        if self.packed and (len(vs) != 1 or vs[0]["width"] != 2 * vs[0]["height"]):
            raise ValueError("Expected one side-by-side dual-fisheye LRV stream")
        if self.packed or (len(vs) >= 2 and vs[0]['width'] == vs[0]['height']):
            self.art = 'insv'; self.linse = vs[0]['height']
            self.trailer = None if self.packed else insv_trailer(self.path)
            self.kal = kalibrierung(self)
            # aufloesung in px/grad in der Linsenmitte (aequidistant nach Korrektur)
            self.px_grad = self.linse / self.kal['ih_fov']
        else:
            self.art = 'equirect'; self.w, self.h = vs[0]['width'], vs[0]['height']
            self.trailer = None
            self.px_grad = self.w / 360.0

def kalibrierung(q):
    """Standardwerte fuer Insta360 X5 (eingemessen 29.11.2026), ueberschreibbar per kalibrierung.json."""
    from linse import fit_lenscorrection
    kal = json.loads((HIER / 'kalibrierung_x5.json').read_text())
    eigene = q.path.with_suffix('.kalibrierung.json')
    if eigene.exists():
        kal.update(json.loads(eigene.read_text()))
    if q.trailer and q.trailer.get('omni') and 'k1_lc' not in kal:
        L = parse_omni(q.trailer['omni'])[0]
        a, b, *_ = fit_lenscorrection(L['xi'], L['fx'], L['k1'], L['k2'], L['k3'], q.linse)
        kal['k1_lc'], kal['k2_lc'] = a, b
    return kal

# ---------------------------------------------------------------- Bausteine fuer ffmpeg
def maske(q):
    """Weiche Ueberblendmaske der vorderen Linse im (entzerrten) Fischaugenbild: 1 innen, 0 ab Naht+Band."""
    k = q.kal; n = q.linse
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"smooth_{n}_{k['ih_fov']:.3f}_{k['naht_grad']}_{k['band_grad']}.png"
    if not p.exists():
        half = k['ih_fov'] / 2; a = k['naht_grad'] + k['band_grad'] / 2; bnd = k['band_grad']
        weight = f"clip(({a}-hypot(X-W/2\\,Y-H/2)/(W/2)*{half})/{bnd}\\,0\\,1)"
        expr = f"st(0\\,{weight})\\;255*ld(0)*ld(0)*(3-2*ld(0))"
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=black:s={n}x{n},format=gray',
                        '-vf', f"geq=lum='{expr}'", '-frames:v', '1', str(p)], check=True)
    return p

def lc(q):
    k = q.kal
    return f"lenscorrection=k1={k['k1_lc']:.6f}:k2={k['k2_lc']:.6f}:i=bilinear"

def winkel(q, basis, yaw, pitch, roll):
    """Liefert die v360-Winkel je Linse (bzw. fuer equirect) fuer einen Blick."""
    vw = compose(basis, (yaw, pitch, roll))
    if q.art == 'equirect':
        return [vw]
    k = q.kal
    l1 = compose((k['yaw1'], k['pitch1'], k['roll1']), vw)
    return [vw, l1]

def lens_inputs(q, filters):
    """X5 proxy packs rear then front. Project each lens before blending pixels."""
    if not q.packed:
        return filters
    split = ("[0:v:0]split=2[left][right];"
             "[left]crop=ih:ih:0:0[rear];[right]crop=ih:ih:iw-ih:0[front];")
    return split + filters.replace("[0:v:0]", "[front]").replace("[0:v:1]", "[rear]")


def graph(q, w, h, ss, start, interp, mit_cmd, proj='flat'):
    """filter_complex fuer flache Ausgabe w*ss x h*ss -> w x h. Eingaenge: 0=Quelle, 1=Maske (bei insv)."""
    W, H = w * ss, h * ss
    cmd = 'sendcmd=f=CMDFILE,' if mit_cmd else ''
    y0, p0, r0, hf, vf = start
    vf = ':'.join(f'{k}={x:.4f}' for k, x in fov_params(proj, hf, W, H).items())
    if q.art == 'equirect':
        return (f"[0:v:0]{cmd}v360@v0=input=e:output={proj}:w={W}:h={H}:yaw={y0[0]}:pitch={y0[1]}:roll={y0[2]}:"
                f"{vf}:reset_rot=1:interp={interp},scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[out]")
    F = q.kal['ih_fov']
    a0, a1 = y0, p0  # Winkel Linse 0 und 1
    return lens_inputs(q, (f"[1:v]format=gray,loop=-1:1:0[m];"
            f"[0:v:0]{lc(q)},format=yuva420p[l0a];[l0a][m]alphamerge,{cmd}"
            f"v360@v0=input=fisheye:ih_fov={F}:iv_fov={F}:output={proj}:w={W}:h={H}:yaw={a0[0]}:pitch={a0[1]}:roll={a0[2]}:"
            f"{vf}:reset_rot=1:interp={interp}[v0];"
            f"[0:v:1]{lc(q)},{cmd.replace('CMDFILE', 'CMDFILE1')}"
            f"v360@v1=input=fisheye:ih_fov={F}:iv_fov={F}:output={proj}:w={W}:h={H}:yaw={a1[0]}:pitch={a1[1]}:roll={a1[2]}:"
            f"{vf}:reset_rot=1:interp={interp}[v1];"
            f"[v1][v0]overlay=format=auto,scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[out]"))

def eingaenge(q, ab=None, dauer=None):
    a = ['-hwaccel', 'videotoolbox'] if sys.platform == 'darwin' and not os.getenv('PANO360_SOFTWARE_DECODE') else []
    if ab: a += ['-ss', f'{math.floor(ab * 1_000_000) / 1_000_000:.6f}']
    if dauer: a += ['-t', f'{dauer:.8f}']
    a += ['-i', str(q.path)]
    if q.art == 'insv':
        a += ['-i', str(maske(q))]
    return a

def basis_funktion(q, pfad):
    """Basis (Horizont) als Funktion der Quellzeit. "basis": "imu" nutzt <datei>.horizont.json aus den Bewegungsdaten
    (erzeugt mit horizont/horizont.py daten), optional "basis_extra": [yaw, pitch, roll] als feste Zusatzdrehung."""
    b = pfad.get('basis', [0, 0, 0]); extra = tuple(pfad.get('basis_extra', [0, 0, 0]))
    if b != 'imu':
        b = tuple(b); return lambda ts: b
    d = json.loads(q.path.with_suffix('.horizont.json').read_text())
    fps = d['fps']; P = d['pitch']; Rr = d['roll']; n = len(P)
    Y = d.get('yaw')  # volle Stabilisierung (stabil.py): Welt steht still, Blickrichtungen in Weltkoordinaten
    kor = sorted((float(k), v) for k, v in d.get('korrektur', {}).items())  # bildbasierte Nachkorrektur (horizont.py)
    def k_at(ts):
        if not kor: return (0.0, 0.0)
        if ts <= kor[0][0]: return tuple(kor[0][1])
        if ts >= kor[-1][0]: return tuple(kor[-1][1])
        for (ta, va), (tb, vb) in zip(kor, kor[1:]):
            if ta <= ts <= tb:
                u = (ts - ta) / (tb - ta); return (va[0] + (vb[0] - va[0]) * u, va[1] + (vb[1] - va[1]) * u)
    def f(ts):
        x = max(0.0, min(n - 1.0, ts * fps)); i = int(x); u = x - i; j = min(i + 1, n - 1)
        if Y is not None:
            if abs(Y[j] - Y[i]) > 180 or abs(Rr[j] - Rr[i]) > 180: u = 0.0
            bb = (Y[i] + (Y[j] - Y[i]) * u, P[i] + (P[j] - P[i]) * u, Rr[i] + (Rr[j] - Rr[i]) * u)
        else:
            bb = (0.0, P[i] + (P[j] - P[i]) * u, Rr[i] + (Rr[j] - Rr[i]) * u)
        kp, kr = k_at(ts)
        if kp or kr: bb = compose(bb, (0, kp, kr))
        return compose(bb, extra) if any(extra) else bb
    return f

def standbild(q, t, yaw, pitch, roll, hfov, out, w=1080, h=1920, basis=(0, 0, 0), ss=2, interp='linear', proj='flat'):
    if basis == 'imu': basis = basis_funktion(q, {'basis': 'imu'})(t)
    ang = winkel(q, basis, yaw, pitch, roll)
    hfov = breiten_fov(hfov, w, h, proj)
    vf = dfov_for(hfov, w, h)
    start = (ang[0], ang[1] if len(ang) > 1 else None, None, hfov, vf)
    fc = graph(q, w, h, ss, start, interp, False, proj)
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + eingaenge(q, t) + ['-filter_complex', fc, '-map', '[out]',
                    '-frames:v', '1', str(out)], check=True)

# ---------------------------------------------------------------- Englische Namen in Pfad-/Vorlagen-JSON
# Path and template files may use English keys/values; they are translated to the internal German names on load.
EN_KEYS = {'source_start': 'quelle_ab', 'duration': 'dauer', 'base': 'basis', 'base_extra': 'basis_extra',
           'audio': 'ton', 'projection': 'projektion', 'shake': 'hand', 'transition': 'uebergang',
           'type': 'art', 'continue': 'anschluss', 'targets': 'ziele', 'segments': 'segmente', 'target': 'ziel',
           'force_zoom': 'zoom_erzwingen', 'title': 'titel', 'origin': 'herkunft', 'notes': 'anleitung'}
EN_VALUES = {'ease': {'smooth': 'weich', 'in': 'ein', 'out': 'aus', 'swing': 'schwung'},
             'ton': {'none': 'ohne'}, 'art': {'fade': 'blende'}}

def deutsch(obj):
    """Uebersetzt englische Schluessel/Werte (EN_KEYS, EN_VALUES) rekursiv; 'ziele' (eigene Namen) bleiben."""
    if isinstance(obj, list):
        return [deutsch(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        k = EN_KEYS.get(k, k)
        if k == 'ziele' and isinstance(v, dict):
            out[k] = {n: deutsch(z) for n, z in v.items()}; continue
        v = deutsch(v)
        if isinstance(v, str) and k in EN_VALUES: v = EN_VALUES[k].get(v, v)
        out[k] = v
    return out

def json_laden(pfad):
    return deutsch(json.loads(Path(pfad).read_text()))

# ---------------------------------------------------------------- Kamerapfad
def ease(u, art):
    if art == 'linear': return u
    if art == 'ein': return u * u * u
    if art == 'aus': return 1 - (1 - u) ** 3
    if art == 'schwung':  # Handbewegung: zuegig, ~4 % ueber das Ziel, dann zurueck (wie ein echter Handschwenk)
        c1 = 0.9; c3 = c1 + 1
        return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2
    return u * u * (3 - 2 * u) if art == 'weich' else 0.5 - 0.5 * math.cos(math.pi * u)

def zittern(t, kanal):
    """Weiche, unregelmaessige Bewegung (-1..1) aus ueberlagerten Sinuswellen, wie eine ruhige Hand."""
    w = [(0.37, 1.3, 0.5), (0.71, 2.9, 0.3), (1.13, 5.3, 0.2)]
    return sum(a * math.sin(2 * math.pi * f * t + kanal * ph * 7.1) for ph, f, a in w)

def unwrap(keys):
    out = []; prev = None
    for k in keys:
        k = dict(k)
        if prev is not None:
            while k['yaw'] - prev > 180: k['yaw'] -= 360
            while k['yaw'] - prev < -180: k['yaw'] += 360
        prev = k['yaw']; out.append(k)
    return out

def pfad_werte(pfad, t):
    keys = unwrap(sorted(pfad['keyframes'], key=lambda k: k['t']))
    for k in keys:
        k.setdefault('roll', 0); k.setdefault('fov', 90); k.setdefault('pitch', 0)
    if t <= keys[0]['t']: return keys[0]
    if t >= keys[-1]['t']: return keys[-1]
    for a, b in zip(keys, keys[1:]):
        if a['t'] <= t <= b['t']:
            u = (t - a['t']) / (b['t'] - a['t']) if b['t'] > a['t'] else 1
            e = ease(u, b.get('ease', pfad.get('ease', 'weich')))
            r = {n: a[n] + (b[n] - a[n]) * e for n in ('yaw', 'pitch', 'roll')}
            # Zoom logarithmisch interpolieren -> gleichmaessige Wirkung
            r['fov'] = math.exp(math.log(a['fov']) + (math.log(b['fov']) - math.log(a['fov'])) * e)
            return r

def zoom_pruefen(pfad, log=print):
    kl = min(float(k.get('fov', 90)) for k in pfad['keyframes'])
    if kl < ZOOM_MIN and not pfad.get('zoom_erzwingen'):
        raise SystemExit(f"Sichtfeld {kl} Grad ist unter der Zoomgrenze {ZOOM_MIN} Grad (zu weich). "
                         f"Falls gewollt: \"zoom_erzwingen\": true in den Pfad schreiben.")
    if kl < ZOOM_GUT:
        log(f"Hinweis: Sichtfeld {kl} Grad < {ZOOM_GUT} Grad - wird sichtbar weich, nur kurz einsetzen.")
    return kl

def render(q, pfad, out, ss=2, interp=None, crf=17, preset='slow', w=None, h=None, log=print):
    if pfad.get('framing'):
        import tempfile
        import framing
        settings = dict(pfad)
        options = settings.pop('framing')
        with tempfile.TemporaryDirectory(prefix='pano360-') as folder:
            video = Path(folder) / 'shot.mp4'
            start = time.time()
            render(q, settings, video, ss, interp, min(crf, 13), preset, w, h, log)
            framing.apply(video, out, q.fps, options, crf, preset, log)
            return time.time() - start
    kl = zoom_pruefen(pfad, log)
    if w is None or h is None: w, h = format_groesse(pfad.get('format', '9:16'))
    # lanczos ist bei starkem Zoom etwas klarer, rechnet aber ~2,5x so lange (95 statt 38 s je Videosekunde)
    interp = interp or pfad.get('interp') or 'linear'
    quelle_t0 = float(pfad.get('quelle_ab', 0)); dauer = float(pfad['dauer'])
    bfn = basis_funktion(q, pfad)
    fps = q.fps; n = int(round(dauer * fps))
    proj = pfad.get('projektion', 'flat')
    hand = float(pfad.get('hand', 0))  # Grad: natuerliche Unruhe wie Handkamera (0 = mechanisch glatt)
    cmds = [[] for _ in range(2)]; last = [{}, {}]
    first = None
    for i in range(n):
        t = i / fps
        v = dict(pfad_werte(pfad, t))
        if hand:
            v['yaw'] += hand * zittern(t, 1); v['pitch'] += hand * zittern(t, 2); v['roll'] += 0.5 * hand * zittern(t, 3)
        ang = winkel(q, bfn(quelle_t0 + t), v['yaw'], v['pitch'], v['roll'])
        hf = breiten_fov(v['fov'], w, h, proj); vf = None
        if first is None: first = (ang[0], ang[1] if len(ang) > 1 else None, None, hf, vf)
        for li, a in enumerate(ang):
            vals = {'yaw': a[0], 'pitch': a[1], 'roll': a[2], **fov_params(proj, hf, w * ss, h * ss)}
            ch = [f"v360@v{li} {k} {x:.4f}" for k, x in vals.items() if abs(last[li].get(k, 1e9) - x) > 0.002]
            last[li].update(vals)
            if ch and i > 0: cmds[li].append(f"{t:.4f} " + ', '.join(ch) + ';')
    tmp = Path(out).with_suffix('.cmd'); tmp1 = Path(out).with_suffix('.cmd1')
    tmp.write_text('\n'.join(cmds[0]) or '0 v360@v0 yaw %.4f;' % first[0][0])
    tmp1.write_text('\n'.join(cmds[1]) or '0 v360@v1 yaw %.4f;' % (first[1][0] if first[1] else 0))
    fc = graph(q, w, h, ss, first, interp, True, proj).replace('CMDFILE1', str(tmp1)).replace('CMDFILE', str(tmp))
    args = ['ffmpeg', '-v', 'error', '-stats', '-y'] + eingaenge(q, quelle_t0, dauer) + ['-filter_complex', fc, '-map', '[out]']
    ton = pfad.get('ton', 'original')
    if ton == 'original' and q.ton:
        args += ['-map', '0:a:0?', '-c:a', 'aac', '-b:a', '192k']
    args += ['-t', f'{dauer:.3f}', '-r', f'{fps:.5f}', '-c:v', 'libx264', '-preset', preset, '-crf', str(crf),
             '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)]
    t0 = time.time(); subprocess.run(args, check=True); dt = time.time() - t0
    tmp.unlink(); tmp1.unlink()
    log(f"fertig: {out}  {dauer:.1f}s Video in {dt:.0f}s Rechenzeit ({dt / dauer:.1f} s je Videosekunde)")
    return dt

# ---------------------------------------------------------------- Vorlagen mit benannten Zielen + Folge aus Segmenten
def vorlage_aufloesen(vorlage, ziele=None):
    """Ersetzt in Keyframes {"ziel": "zeichnung", "dyaw": 0, "dpitch": 10} durch echte yaw/pitch aus 'ziele'."""
    ziele = dict(vorlage.get('ziele', {}), **(ziele or {}))
    segs = vorlage.get('segmente') or [vorlage]
    out = []
    for sg in segs:
        sg = json.loads(json.dumps(sg))
        for k in sg['keyframes']:
            if 'ziel' in k:
                z = ziele[k.pop('ziel')]
                k['yaw'] = z['yaw'] + k.pop('dyaw', 0); k['pitch'] = z['pitch'] + k.pop('dpitch', 0)
                k.setdefault('fov', z.get('fov', 80))
        for n in ('basis', 'basis_extra', 'ton', 'ease', 'interp', 'zoom_erzwingen', 'format'):
            if n in vorlage and n not in sg: sg[n] = vorlage[n]
        out.append(sg)
    return out

def kugel_passend(fov, nach):
    """Sichtfeld fuer den Wechsel flach <-> Kugel (sg) mit gleicher Vergroesserung in der Bildmitte.
    nach='sg': flaches fov -> passendes Kugel-fov; nach='flat': Kugel-fov -> flaches fov."""
    if nach == 'sg':
        return math.degrees(4 * math.atan(math.tan(math.radians(fov) / 2) / 2))
    return math.degrees(2 * math.atan(2 * math.tan(math.radians(fov) / 4)))

def tunnel_expr(n=5, staerke=3.0, blur=0.06):
    """xfade-Ausdruck 'Tunnel': altes Bild saust mit Zoom-Unschaerfe in die Mitte, neues kommt aus der Mitte heraus."""
    def pix(src, x, y):
        return f"if(eq(PLANE,0),{src}0({x},{y}),if(eq(PLANE,1),{src}1({x},{y}),{src}2({x},{y})))"
    def zoomblur(src, s, g):
        teile = []
        for j in range(n):
            f = f"(({s})*(1+{blur * j}*{g}))"
            teile.append(pix(src, f"W/2+(X-W/2)/{f}", f"H/2+(Y-H/2)/{f}"))
        return '(' + '+'.join(teile) + f')/{n}'
    q = '(1-P)'
    a = zoomblur('a', f'1+{staerke}*{q}*{q}', q)
    b = zoomblur('b', f'1+{staerke}*(1-{q})*(1-{q})', f'(1-{q})')
    w = f"clip(({q}-0.35)/0.3,0,1)"
    return f"{a}*(1-{w})+{b}*{w}"

def zusammensetzen(teile, uebergaenge, out, crf=17, fps=29.97):
    """Teile aneinanderhaengen: harter Schnitt, 'blende' (Ueberblendung) oder 'tunnel' (CapCut-artiger Zoom-Tunnel)."""
    if not any(uebergaenge):
        liste = Path(out).with_suffix('.txt'); liste.write_text(''.join(f"file '{t}'\n" for t in teile))
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(liste), '-c', 'copy',
                        '-movflags', '+faststart', str(out)], check=True)
        liste.unlink(); return
    args = ['ffmpeg', '-v', 'error', '-y']
    for t in teile: args += ['-i', str(t)]
    dauer = [float(ffprobe(t)['format']['duration']) for t in teile]
    fc = [f'[{i}:v]settb=AVTB,fps={fps:.5f},format=yuv420p,setsar=1[n{i}]' for i in range(len(teile))]
    cur = '[n0]'; lang = dauer[0]
    for i in range(1, len(teile)):
        u = uebergaenge[i]; nxt = f'[x{i}]'
        if not u:
            fc.append(f'{cur}[n{i}]concat=n=2:v=1:a=0,settb=AVTB,fps={fps:.5f}{nxt}'); lang += dauer[i]
        else:
            d = float(u.get('dauer', 0.4)); off = lang - d
            if u['art'] == 'tunnel':
                fc.append(f"{cur}[n{i}]xfade=transition=custom:duration={d}:offset={off:.4f}:expr='{tunnel_expr()}',settb=AVTB,fps={fps:.5f}{nxt}")
            else:
                fc.append(f"{cur}[n{i}]xfade=transition=fade:duration={d}:offset={off:.4f},settb=AVTB,fps={fps:.5f}{nxt}")
            lang += dauer[i] - d
        cur = nxt
    args += ['-filter_complex', ';'.join(fc), '-map', cur, '-r', f'{fps:.5f}', '-c:v', 'libx264', '-preset', 'slow',
             '-crf', str(crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)]
    subprocess.run(args, check=True)

def folge(q, vorlage, out, ss=2, crf=17, log=print, nur=None, w=None, h=None):
    """Rendert mehrere Segmente (je eigene Quellzeit + Kamerafahrt) und setzt sie zusammen.
    Segment-Felder: "projektion": "flat"|"sg" (Kugel), "hand": Grad Unruhe, "uebergang": {"art": "blende"|"tunnel",
    "dauer": s} (in dieses Segment hinein), "anschluss": true (Quellzeit laeuft nahtlos weiter, inkl. Ueberlappung)."""
    segs = vorlage_aufloesen(vorlage)
    # Bei Ueberblendung mit Anschluss: abgehendes Segment erreicht sein Ziel schon zu Beginn der Blende (dann halten),
    # ankommendes haelt waehrend der Blende sein Startbild. So zeigen beide Seiten dieselbe Kamera -> kein Doppelbild.
    for a, b in zip(segs, segs[1:]):
        u = b.get('uebergang')
        if u and b.get('anschluss') and u.get('art') == 'blende':
            d = float(u.get('dauer', 0.4))
            for sg, f in ((a, lambda t, D=float(a['dauer']): t * (D - d) / D),
                          (b, lambda t, D=float(b['dauer']): d + t * (D - d) / D)):
                ks = sorted(sg['keyframes'], key=lambda k: k['t'])
                neu = [dict(k, t=f(float(k['t']))) if (sg is a or k['t'] > 0) else dict(k) for k in ks]
                if sg is b:  # Startbild waehrend der Blende halten
                    neu.insert(1, dict(ks[0], t=d, ease='linear'))
                sg['keyframes'] = neu
    teile = []; ueb = []; prev = None
    for i, sg in enumerate(segs):
        u = sg.get('uebergang')
        if sg.get('anschluss') and prev is not None:
            sg['quelle_ab'] = float(prev['quelle_ab']) + float(prev['dauer']) - (float(u.get('dauer', 0.4)) if u else 0)
        t = Path(out).with_name(Path(out).stem + f'_teil{i}.mp4')
        if nur is None or i in nur:
            log(f"Segment {i + 1}/{len(segs)}: {sg.get('name', '')} {sg['dauer']} s ab Quelle {float(sg['quelle_ab']):.2f} s")
            render(q, sg, t, ss=ss, crf=max(crf - 3, 10), w=w, h=h, log=log)
        teile.append(t); ueb.append(u if i else None); prev = sg
    zusammensetzen(teile, ueb, out, crf=crf, fps=q.fps)
    for t in teile: t.unlink()
    log(f'fertig: {out}')

# ---------------------------------------------------------------- Schaerfegrenze
def schaerfe(q, w=1080):
    min_fov = w / q.px_grad
    return {'quelle_px_pro_grad': round(q.px_grad, 1),
            'quellpixel_auf_1080_bei_fov': {f: round(f * q.px_grad) for f in (60, 40, 30, 24, 18)},
            'kleinstes_sichtfeld_ohne_hochrechnen_grad': round(min_fov, 1),
            'zoom_gut_bis_grad': ZOOM_GUT, 'zoom_grenze_grad': ZOOM_MIN}

# ---------------------------------------------------------------- Sehen: Kontaktbogen + Rundumblick
def text_auf(png, eintraege, size=30):
    """Beschriftungen [(x, y, text)] auf ein Bild setzen: gelbe Schrift auf schwarzem Kasten.
    Mit Pillow (falls installiert), sonst ImageMagick -annotate (braucht Freetype); geht beides nicht, ohne Text."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        im = Image.open(png).convert('RGB'); dr = ImageDraw.Draw(im)
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:  # aeltere Pillow-Versionen
            font = ImageFont.load_default()
        for x, y, text in eintraege:
            l, t, r, b = dr.textbbox((x, y), text, font=font)
            dr.rectangle((l - 4, t - 4, r + 4, b + 4), fill='#000000'); dr.text((x, y), text, fill='#FFE14D', font=font)
        im.save(png); return
    except ImportError:
        pass
    args = [MAGICK, str(png), '-pointsize', str(size), '-fill', '#FFE14D', '-undercolor', '#000000']
    for x, y, text in eintraege:
        args += ['-annotate', f'+{int(x)}+{int(y) + size}', text]
    r = subprocess.run(args + [str(png)], capture_output=True)
    if r.returncode:
        print('Hinweis/note: labels skipped (install Pillow: pip install pillow)', file=sys.stderr)

def label(png, text, size=40):
    text_auf(png, [(8, 8, text)], size)

def equirect_bild(q, t, out, W=2048):
    """Ein equirektangulares Bild (zum Ansehen) zur Zeit t."""
    H = W // 2
    if q.art == 'equirect':
        fc = f"[0:v:0]scale={W}:{H}[out]"
    else:
        F = q.kal['ih_fov']; k = q.kal
        fc = (f"[1:v]format=gray,scale={q.linse}:{q.linse}[m];[0:v:0]{lc(q)},format=yuva420p[a];[a][m]alphamerge,"
              f"v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:interp=linear[v0];"
              f"[0:v:1]{lc(q)},v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:"
              f"yaw={k['yaw1']}:pitch={k['pitch1']}:roll={k['roll1']}:interp=linear[v1];[v1][v0]overlay[out]")
    fc = lens_inputs(q, fc)
    subprocess.run(['ffmpeg', '-v', 'error', '-y'] + eingaenge(q, t) + ['-filter_complex', fc, '-map', '[out]',
                    '-frames:v', '1', str(out)], check=True)

def raster(png, W):
    """Gradraster: alle 30 Grad Gier (yaw, waagerecht) und Neigung (pitch, senkrecht), beschriftet."""
    H = W // 2; draw = []
    for yaw in range(-180, 181, 30):
        x = (yaw + 180) / 360 * W
        draw += ['-draw', f'line {x:.0f},0 {x:.0f},{H}']
    for p in range(-60, 61, 30):
        y = (90 - p) / 180 * H
        draw += ['-draw', f'line 0,{y:.0f} {W},{y:.0f}']
    subprocess.run([MAGICK, str(png), '-stroke', '#00FFFF90', '-strokewidth', '2', '-fill', 'none'] + draw + [str(png)], check=True)
    ann = []
    for yaw in range(-150, 181, 30):
        x = (yaw + 180) / 360 * W
        ann.append((x + 4, H // 2 + 6, f'y{yaw}'))
    for p in (-60, -30, 30, 60):
        y = (90 - p) / 180 * H
        ann.append((6, y - 30, f'p{p}'))
    text_auf(png, ann, 22)

def sehen(q, aus, zeiten=6, t=None):
    aus = Path(aus); aus.mkdir(parents=True, exist_ok=True); name = q.path.stem
    ts = [q.dauer * (i + 0.5) / zeiten for i in range(zeiten)]
    bilder = []
    for i, tt in enumerate(ts):
        p = aus / f'{name}_eq_{i}.png'; equirect_bild(q, tt, p); raster(p, 2048); label(p, f'{name}  t={tt:.1f}s', 34)
        bilder.append(str(p))
    bogen = aus / f'{name}_kontaktbogen.jpg'
    subprocess.run([MAGICK] + bilder + ['-append', '-resize', '2048x', '-quality', '88', str(bogen)], check=True)
    for b in bilder: os.remove(b)
    # Rundumblick: 8 Richtungen auf Augenhoehe + 4 nach unten (Tisch/Papier) zur Zeit t
    t = q.dauer / 2 if t is None else t
    kacheln = []
    for j, (yw, pt) in enumerate([(y, 0) for y in range(-180, 180, 45)] + [(y, -50) for y in (-135, -45, 45, 135)]):
        p = aus / f'{name}_rb_{j}.png'
        standbild(q, t, yw, pt, 0, 90, p, w=540, h=960, ss=1)
        label(p, f'yaw {yw}  pitch {pt}', 30); kacheln.append(str(p))
    rb = aus / f'{name}_rundumblick_t{t:.0f}.jpg'
    zeilen = []
    for r in range(3):
        zp = aus / f'{name}_rbz{r}.png'
        subprocess.run([MAGICK] + kacheln[r * 4:(r + 1) * 4] + ['+append', str(zp)], check=True); zeilen.append(str(zp))
    subprocess.run([MAGICK] + zeilen + ['-append', '-resize', '2160x', '-quality', '88', str(rb)], check=True)
    for k in kacheln + zeilen: os.remove(k)
    return bogen, rb

# ---------------------------------------------------------------- equirektangular komplett (langsam)
HEVC = ['-c:v', 'hevc_videotoolbox', '-q:v', '75'] if sys.platform == 'darwin' else ['-c:v', 'libx265', '-crf', '18']

def stitch(q, out, W=7680, ab=None, dauer=None):
    H = W // 2; F = q.kal['ih_fov']; k = q.kal
    fc = (f"[1:v]format=gray,loop=-1:1:0[m];[0:v:0]{lc(q)},format=yuva420p[a];[a][m]alphamerge,"
          f"v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:interp=lanczos[v0];"
          f"[0:v:1]{lc(q)},v360=input=fisheye:ih_fov={F}:iv_fov={F}:output=e:w={W}:h={H}:"
          f"yaw={k['yaw1']}:pitch={k['pitch1']}:roll={k['roll1']}:interp=lanczos[v1];[v1][v0]overlay=format=auto,format=yuv420p[out]")
    fc = lens_inputs(q, fc)
    subprocess.run(['ffmpeg', '-v', 'error', '-stats', '-y'] + eingaenge(q, ab, dauer) + ['-filter_complex', fc, '-map', '[out]',
                    '-map', '0:a:0?', '-c:a', 'aac'] + HEVC + ['-tag:v', 'hvc1', str(out)], check=True)

# ---------------------------------------------------------------- Naht je Datei einmessen
def naht(q, t=None):
    """Misst Sichtfeld und Lage der hinteren Linse an dieser Aufnahme neu ein (Szene mit Abstand zur Kamera
    waehlen) und speichert <datei>.kalibrierung.json, die render/bild/sehen danach automatisch nutzen."""
    import tempfile
    t = q.dauer / 2 if t is None else t
    d = Path(tempfile.mkdtemp(prefix='pano360_'))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', str(q.path), '-map', '0:0', '-frames:v', '1',
                    '-vf', lc(q), str(d / 'l0.png'), '-map', '0:1', '-frames:v', '1', '-vf', lc(q), str(d / 'l1.png')], check=True)
    out = subprocess.run([sys.executable, str(HIER / 'naht_fit.py'), str(d / 'l0.png'), str(d / 'l1.png'), str(q.kal['ih_fov'])],
                         capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1]
    r = json.loads(out); yaw1 = r['yaw1'] - 360 if r['yaw1'] > 180 else r['yaw1']
    neu = {'ih_fov': r['ih_fov'], 'yaw1': yaw1, 'pitch1': r['pitch1'], 'roll1': r['roll1'],
           'naht_quelle': f'naht_fit bei t={t:.1f}s, Kosten {r["kosten"]:.2f}'}
    q.path.with_suffix('.kalibrierung.json').write_text(json.dumps(neu, indent=1))
    shutil.rmtree(d)
    return neu

# ---------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('info', help='format, camera, calibration, sharpness limit'); a.add_argument('datei')
    a = sp.add_parser('sehen', aliases=['view'], help='contact sheet + look-around views')
    a.add_argument('datei'); a.add_argument('--aus', '--out', default='.', help='output folder')
    a.add_argument('--zeiten', '--times', type=int, default=6, help='number of moments in the contact sheet'); a.add_argument('--t', type=float, help='time (s) for the look-around')
    a = sp.add_parser('bild', aliases=['frame'], help='one flat view as a still image'); a.add_argument('datei'); a.add_argument('aus'); a.add_argument('--t', type=float, default=0)
    for n in ('yaw', 'pitch', 'roll'): a.add_argument('--' + n, type=float, default=0)
    a.add_argument('--fov', type=float, default=90); a.add_argument('--basis', '--base', default='0,0,0', help="yaw,pitch,roll or imu (horizon correction)")
    a.add_argument('--interp', default='lanczos', help='linear | lanczos | cubic (Standbild: lanczos)')
    a.add_argument('--format', help='9:16 (default), 16:9, 1:1, 4:5, 4:3, 16:9-4k, 9:16-4k or WxH, e.g. 1920x1080')
    a = sp.add_parser('render', help='camera move from a keyframe path -> MP4 (9:16, 16:9, ...)'); a.add_argument('datei'); a.add_argument('pfad'); a.add_argument('aus'); a.add_argument('--ss', type=int, default=2)
    a.add_argument('--format', help='9:16 (default), 16:9, 1:1, 4:5, 4:3, 16:9-4k, 9:16-4k or WxH, e.g. 1920x1080')
    a.add_argument('--crf', type=int, default=17)
    a = sp.add_parser('folge', aliases=['sequence'], help='several segments from a template'); a.add_argument('datei'); a.add_argument('vorlage'); a.add_argument('aus'); a.add_argument('--ss', type=int, default=2)
    a.add_argument('--format', help='9:16 (default), 16:9, 1:1, 4:5, 4:3, 16:9-4k, 9:16-4k or WxH, e.g. 1920x1080')
    a.add_argument('--crf', type=int, default=17)
    a = sp.add_parser('stitch', help='full equirectangular video (slow)'); a.add_argument('datei'); a.add_argument('aus')
    a.add_argument('--breite', '--width', type=int, default=7680)
    a.add_argument('--ab', '--start', type=float); a.add_argument('--dauer', '--duration', type=float)
    a = sp.add_parser('naht', aliases=['seam'], help='re-calibrate the stitching seam for this file'); a.add_argument('datei'); a.add_argument('--t', type=float)
    a = sp.add_parser("edit", help="render a cut from paired proxies or originals")
    a.add_argument("project", type=Path)
    a.add_argument("output", type=Path)
    a.add_argument("--master", action="store_true", help="require original files")
    a.add_argument("--ss", type=int, default=1)
    a = sp.add_parser("archive", aliases=["archiv"], help="combine private edit source maps into an archive inventory")
    a.add_argument("output", type=Path, help="new JSON inventory")
    a.add_argument("maps", type=Path, nargs="+", help="source maps from completed edits")
    args = ap.parse_args()
    if args.cmd in ("archive", "archiv"):
        from archive_manifest import combine, write_new
        write_new(args.output, combine(args.maps))
        return
    if args.cmd == "edit":
        from conform import export
        from archive_manifest import build, write_new
        manifest = args.output.with_name(args.output.name + ".sources.json")
        if manifest.exists():
            raise FileExistsError(f"Source map already exists: {manifest}")
        source_map = build(args.project, args.output, args.master)
        export(args.project, args.output, args.master, args.ss)
        write_new(manifest, source_map)
        print(f"Source map: {manifest}")
        return
    args.cmd = {'view': 'sehen', 'frame': 'bild', 'sequence': 'folge', 'seam': 'naht'}.get(args.cmd, args.cmd)
    q = Quelle(args.datei)
    if args.cmd == 'info':
        i = {'datei': str(q.path), 'art': q.art, 'dauer_s': round(q.dauer, 2), 'fps': round(q.fps, 3), 'ton': q.ton}
        if q.packed:
            i.update(art='dual-fisheye-lrv', linsenbild_px=q.linse)
        elif q.art == 'insv' and q.trailer:
            i.update({'linsenbild_px': q.linse, 'kamera': q.trailer['kamera'], 'firmware': q.trailer['firmware'],
                      'datenbloecke': q.trailer['bloecke'], 'kalibrierung': q.kal})
        elif q.art == 'equirect':
            i.update({'groesse': f'{q.w}x{q.h}'})
        i['schaerfe'] = schaerfe(q)
        print(json.dumps(i, indent=1, ensure_ascii=False))
    elif args.cmd == 'sehen':
        print(*sehen(q, args.aus, args.zeiten, args.t), sep='\n')
    elif args.cmd == 'bild':
        if args.fov < ZOOM_MIN: print(f'Hinweis: {args.fov} Grad liegt unter der Zoomgrenze {ZOOM_MIN} Grad (weich).')
        w, h = format_groesse(args.format or '9:16')
        standbild(q, args.t, args.yaw, args.pitch, args.roll, args.fov, args.aus, w=w, h=h, basis='imu' if args.basis == 'imu' else tuple(map(float, args.basis.split(','))), interp=args.interp)
    elif args.cmd == 'render':
        wh = format_groesse(args.format) if args.format else (None, None)
        render(q, json_laden(args.pfad), args.aus, ss=args.ss, crf=args.crf, w=wh[0], h=wh[1])
    elif args.cmd == 'folge':
        wh = format_groesse(args.format) if args.format else (None, None)
        folge(q, json_laden(args.vorlage), args.aus, ss=args.ss, crf=args.crf, w=wh[0], h=wh[1])
    elif args.cmd == 'naht':
        if q.packed: ap.error("Calibrate the original dual-stream file instead")
        print(json.dumps(naht(q, args.t), indent=1))
    elif args.cmd == 'stitch':
        stitch(q, args.aus, args.breite, args.ab, args.dauer)

if __name__ == '__main__':
    sys.path.insert(0, str(HIER))
    main()
