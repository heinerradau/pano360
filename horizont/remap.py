"""Eigenes Umrechnen equirektangular -> flacher Blick (numpy/cv2), gleiche Winkelkonvention wie pano360/v360 (geprueft)."""
import math, numpy as np, cv2

def rot_ypr(yaw, pitch, roll, sy=1, sp=1, sr=1):
    a, b, c = math.radians(sy * yaw), math.radians(sp * pitch), math.radians(sr * roll)
    Ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Ry @ Rx @ Rz

KONV = dict(sy=1, sp=1, sr=1, ydown=True)

def flach(eq, R, hfov, w, h):
    """eq: equirektangulares Bild, R: 3x3 Drehung (Ausgabe -> Kugel), hfov Grad."""
    H, W = eq.shape[:2]
    tx = math.tan(math.radians(hfov) / 2); ty = tx * h / w
    xs = (np.arange(w) + 0.5) / w * 2 - 1; ys = (np.arange(h) + 0.5) / h * 2 - 1
    X, Y = np.meshgrid(xs * tx, ys * ty)
    if not KONV['ydown']: Y = -Y
    v = np.stack([X, Y, np.ones_like(X)], -1)
    v = v @ R.T
    v /= np.linalg.norm(v, axis=-1, keepdims=True)
    phi = np.arctan2(v[..., 0], v[..., 2]); th = np.arcsin(np.clip(v[..., 1], -1, 1))
    if not KONV['ydown']: th = -th
    mx = ((phi / math.pi + 1) * W / 2).astype(np.float32); my = ((th / (math.pi / 2) + 1) * H / 2).astype(np.float32)
    return cv2.remap(eq, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

def vertikal_abweichung(img, min_len=None, grenze=8.0):
    """Neigung senkrechter Kanten (Grad, + = im Uhrzeigersinn) als Haeufungspunkt (nicht Mittelwert): echte Senkrechte
    stehen in einer Ansicht mit pitch 0 alle gleich schief, fluchtende Linien (Gleise, Daecher) streuen.
    Liefert (abweichung, anzahl_linien_im_haeufungspunkt) oder (None, n) bei zu wenig Belegen."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    e = cv2.Canny(cv2.GaussianBlur(g, (3, 3), 0), 60, 160)
    h = img.shape[0]; min_len = min_len or h * 0.15
    L = cv2.HoughLinesP(e, 1, np.pi / 720, 60, minLineLength=min_len, maxLineGap=6)
    if L is None: return None, 0
    ang, wt = [], []
    W = img.shape[1]; cx, cy = W / 2, h / 2
    for x1, y1, x2, y2 in L.reshape(-1, 4):
        dx, dy = x2 - x1, y2 - y1
        if dy < 0: dx, dy = -dx, -dy
        a = math.degrees(math.atan2(dx, dy))
        if abs(a) >= grenze: continue
        # fluchtende Linien (parallel zur Blickrichtung) laufen durch die Bildmitte -> nicht werten
        d = abs(dy * (cx - x1) - dx * (cy - y1)) / max(math.hypot(dx, dy), 1e-6)
        if d < 0.12 * W: continue
        ang.append(a); wt.append(math.hypot(dx, dy))
    if len(ang) < 3: return None, len(ang)
    ang = np.array(ang); wt = np.array(wt)
    bins = np.arange(-grenze, grenze + 0.01, 0.25)
    hist = np.histogram(ang, bins, weights=wt)[0]
    hist = np.convolve(hist, [1, 2, 3, 2, 1], 'same')
    k = int(np.argmax(hist)); c = (bins[k] + bins[k + 1]) / 2
    sel = np.abs(ang - c) < 1.0
    if wt[sel].sum() < 0.35 * wt.sum() or sel.sum() < 3: return None, int(sel.sum())
    return float(np.average(ang[sel], weights=wt[sel])), int(sel.sum())

def equirect_gedreht(eq, R, W=None):
    """Equirektangulares Bild in gedrehter Lage (R: Welt -> Kamera), z. B. mit Horizont ausgeglichen."""
    H0, W0 = eq.shape[:2]; W = W or W0; H = W // 2
    phi = ((np.arange(W) + 0.5) / W * 2 - 1) * math.pi; th = ((np.arange(H) + 0.5) / H * 2 - 1) * math.pi / 2
    P, Th = np.meshgrid(phi, th)
    v = np.stack([np.cos(Th) * np.sin(P), np.sin(Th), np.cos(Th) * np.cos(P)], -1) @ R.T
    ph2 = np.arctan2(v[..., 0], v[..., 2]); th2 = np.arcsin(np.clip(v[..., 1], -1, 1))
    mx = ((ph2 / math.pi + 1) * W0 / 2).astype(np.float32); my = ((th2 / (math.pi / 2) + 1) * H0 / 2).astype(np.float32)
    return cv2.remap(eq, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)

def raster(img):
    H, W = img.shape[:2]; img = img.copy()
    for y in range(-180, 181, 30):
        x = int((y / 180 + 1) * W / 2); cv2.line(img, (x, 0), (x, H), (255, 255, 0), 1)
        cv2.putText(img, f'y{y}', (x + 3, H // 2 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    for p in (-60, -30, 0, 30, 60):
        yy = int((p / 90 + 1) * H / 2); cv2.line(img, (0, yy), (W, yy), (255, 255, 0), 1)
        cv2.putText(img, f'p{p}', (3, yy - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    return img
