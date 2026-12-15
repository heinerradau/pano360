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

def schwerkraft(t, gyro, acc, alpha=None, deg=True):
    """Estimate down in camera coordinates. Explicit alpha retains per-sample gain.

    Default correction has a 2 s time constant: footsteps should not look like
    changes in roll. The gyro still follows fast rotations at full sample rate.
    """
    t = np.asarray(t, dtype=float)
    acc = np.asarray(acc, dtype=float)
    w = np.radians(gyro) if deg else np.asarray(gyro, dtype=float)
    if t.ndim != 1 or not len(t) or acc.shape != (len(t), 3) or w.shape != acc.shape:
        raise ValueError("Expected one gyro and acceleration vector per timestamp")
    dt = np.diff(t, prepend=t[0])
    if not np.all(np.isfinite(t)) or np.any(dt < 0) or not np.all(np.isfinite(w)):
        raise ValueError("Expected finite gyro samples and nondecreasing timestamps")
    norm = np.linalg.norm(acc, axis=1)
    valid = np.isfinite(norm) & (norm > 1e-6)
    if not valid.any():
        raise ValueError("No usable accelerometer samples")
    down = np.zeros_like(acc)
    down[valid] = acc[valid] / norm[valid, None]
    if alpha is not None and not 0 <= alpha <= 1:
        raise ValueError("alpha must be between zero and one")
    gain = -np.expm1(-dt / 2.0) if alpha is None else np.full_like(t, alpha)
    gain[np.abs(norm - 9.81) >= 2.5] *= 0.1
    gain[~valid] = 0

    # Integrate the midpoint angular velocity using Rodrigues' formula.
    # Precompute the rotation vectors for both directions of the warm-up.
    angles = np.zeros_like(w)
    angles[1:] = (w[:-1] + w[1:]) * (-0.5 * dt[1:, None])
    theta = np.linalg.norm(angles, axis=1)
    axes = angles / np.where(theta > 0, theta, 1)[:, None]
    sine, cosine = np.sin(theta), np.cos(theta)

    def rotate(g, j, direction):
        if theta[j]:
            axis = axes[j]
            g = (cosine[j] * g + (direction * sine[j]) * np.cross(axis, g)
                 + (1 - cosine[j]) * (axis @ g) * axis)
        return g

    def step(g, i):
        g = rotate(g, i, 1)
        k = gain[i]
        estimate = (1 - k) * g + k * down[i]
        length = np.linalg.norm(estimate)
        return estimate / length if length > 1e-9 else g

    # Seed from a short gravity average in a common coordinate frame. Do
    # not let a single jolt at recording start tilt the next few seconds.
    first = int(np.argmax(valid))
    stop = np.searchsorted(t, t[first] + 1.0) if alpha is None else first + 1
    g = down[first]
    if stop > first + 1:
        total = np.zeros(3)
        for i in range(stop - 1, first, -1):
            total = rotate(total + gain[i] * down[i], i, -1)
        length = np.linalg.norm(total)
        if length > 1e-9:
            g = total / length
    out = np.empty_like(acc)
    out[first] = g
    for i in range(first - 1, -1, -1):
        out[i] = rotate(out[i + 1], i + 1, -1)
    for i in range(first + 1, len(t)):
        out[i] = step(out[i - 1], i)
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
