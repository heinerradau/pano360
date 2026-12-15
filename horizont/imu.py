"""IMU der Insta360 X5 (.insv) lesen und Schwerkraftrichtung je Zeitpunkt schaetzen (Gyro + Beschleunigung, komplementaer)."""
import math, numpy as np
import telemetry_parser as T

def lesen(pfad):
    imu = T.Parser(str(pfad)).normalized_imu()
    if not imu: return None
    t = np.array([d['timestamp_ms'] for d in imu]) / 1000.0
    g = np.array([d['gyro'] for d in imu], float)   # Grad/s
    a = np.array([d['accl'] for d in imu], float)   # m/s^2
    return t, g, a

def schwerkraft(t, gyro, acc, alpha=0.01, deg=True):
    """Schwerkraftrichtung im Koerperrahmen der Kamera je IMU-Sample (Einheitsvektor, zeigt nach unten)."""
    w = np.radians(gyro) if deg else gyro
    g = acc[0] / np.linalg.norm(acc[0]); out = np.empty_like(acc)
    for i in range(len(t)):
        if i:
            dt = t[i] - t[i - 1]
            g = g - np.cross(w[i], g) * dt           # Vektor dreht sich gegen die Koerperdrehung
        an = np.linalg.norm(acc[i])
        k = alpha if abs(an - 9.81) < 2.5 else alpha * 0.1   # bei starker Beschleunigung dem Gyro mehr trauen
        g = (1 - k) * g + k * acc[i] / max(an, 1e-6)
        g /= np.linalg.norm(g); out[i] = g
    return out

def basis_aus_g(gc):
    """Schwerkraft im v360-Kamerarahmen (+y = unten) -> pano360-Basis (yaw=0, pitch, roll) in Grad."""
    gx, gy, gz = gc / np.linalg.norm(gc)
    r = math.degrees(math.asin(max(-1, min(1, -gx))))
    p = math.degrees(math.atan2(gz, gy))
    return (0.0, p, r)

def alle_M():
    import itertools
    for perm in itertools.permutations(range(3)):
        for s in itertools.product([1, -1], repeat=3):
            M = np.zeros((3, 3))
            for i, j in enumerate(perm): M[i, j] = s[i]
            yield M
