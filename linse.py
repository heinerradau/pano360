"""Linsenmodell Insta360 X5 (aus den Kalibrierdaten im .insv-Anhang) -> Parameter fuer ffmpeg.

Die Kamera speichert pro Linse ein Mei/Omnidir-Modell: xi, fx, fy, cx, cy, Drehung, Verschiebung, k1 k2 k3 p1 p2
(Kalibrierung bezogen auf 5376 px je Linse). ffmpeg kennt nur 'fisheye' (aequidistant). Wir biegen das Bild
mit 'lenscorrection' (k1,k2) auf aequidistant und geben v360 das passende Sichtfeld.
"""
import math

def mei_radius(t, xi, fx, k1, k2, k3):
    m = math.sin(t) / (math.cos(t) + xi); m2 = m * m
    return fx * m * (1 + k1 * m2 + k2 * m2 * m2 + k3 * m2 ** 3)

def fit_lenscorrection(xi, fx, k1, k2, k3, size, calib=5376, tmax=103, seam=(84, 99)):
    """Liefert (lk1, lk2, ih_fov_grad, max_fehler_px, fehler_naht_px) fuer ein quadratisches Linsenbild 'size'."""
    s = size / calib; fe = fx / (1 + xi); D2 = size ** 2 / 2
    rows = []
    for i in range(1, tmax * 2 + 1):
        d = i / 2; t = math.radians(d); rho = s * fe * t; u = rho * rho / D2
        M = mei_radius(t, xi, fx, k1, k2, k3) / (fe * t)
        w = 12.0 if seam[0] <= d <= seam[1] else 1.0
        rows.append((u, M - 1, w, d))
    S11 = sum(w*u*u for u, y, w, _ in rows); S12 = sum(w*u**3 for u, y, w, _ in rows); S22 = sum(w*u**4 for u, y, w, _ in rows)
    T1 = sum(w*u*y for u, y, w, _ in rows); T2 = sum(w*u*u*y for u, y, w, _ in rows)
    det = S11 * S22 - S12 * S12
    a = (T1 * S22 - T2 * S12) / det; b = (S11 * T2 - S12 * T1) / det
    err = lambda d: s * fe * math.radians(d) * (1 + a * (s*fe*math.radians(d))**2/D2 + b * ((s*fe*math.radians(d))**2/D2)**2) - s * mei_radius(math.radians(d), xi, fx, k1, k2, k3)
    mx = max(abs(err(r[3])) for r in rows)
    ms = max(abs(err(r[3])) for r in rows if seam[0] <= r[3] <= seam[1])
    ih_fov = 2 * math.degrees((size / 2) / (s * fe))
    return a, b, ih_fov, mx, ms

if __name__ == '__main__':
    print(fit_lenscorrection(2.0, 4243.49, 0.17223145, 2.11319399, -3.18687344, 5632))
