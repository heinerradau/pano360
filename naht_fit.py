"""Naht einmessen: Sichtfeld und Lage der hinteren Linse so waehlen, dass beide Linsen im Ueberlappstreifen
moeglichst dasselbe Bild zeigen. Eingabe: zwei bereits entzerrte (lenscorrection) Linsenbilder (PNG)."""
import subprocess, sys, math, json
W, H = 2048, 1024
def render(png, fov, yaw, pitch, roll):
    vf = (f"v360=input=fisheye:ih_fov={fov}:iv_fov={fov}:output=e:w={W}:h={H}:"
          f"yaw={yaw}:pitch={pitch}:roll={roll}:interp=linear,format=gray")
    return subprocess.run(['ffmpeg','-v','error','-i',png,'-vf',vf,'-f','rawvideo','-'],capture_output=True,check=True).stdout
idx = []
for y in range(0, H, 2):
    lat = (0.5 - (y + .5) / H) * math.pi
    if abs(lat) > math.radians(55): continue
    for x in range(W):
        lon = ((x + .5) / W - 0.5) * 2 * math.pi
        th = math.degrees(math.acos(max(-1, min(1, math.cos(lat) * math.cos(lon)))))
        if 87 <= th <= 99: idx.append(y * W + x)
def cost(a, b):
    return sum(min(abs(a[i] - b[i]), 40) for i in idx) / len(idx)
def main(lc0, lc1, fov0):
    cache = {}
    def f(p):
        fov, dy, dp, dr = p
        k0 = round(fov, 3)
        if k0 not in cache: cache[k0] = render(lc0, fov, 0, 0, 0)
        b = render(lc1, fov, dy - 180 if dy >= 0 else 180 + dy, dp, dr)
        return cost(cache[k0], b)
    p = [fov0, 0.0, 0.0, 0.0]; best = f(p); steps = [2.0, 1.0, 1.0, 1.0]
    print('start', p, round(best, 3), flush=True)
    for it in range(5):
        for k in range(4):
            for sgn in (1, -1):
                while True:
                    q = p[:]; q[k] += sgn * steps[k]; c = f(q)
                    if c < best - 1e-3: p, best = q, c; print(it, [round(v, 3) for v in p], round(best, 3), flush=True)
                    else: break
        steps = [s / 2 for s in steps]
    print(json.dumps({'ih_fov': p[0], 'yaw1': 180 + p[1], 'pitch1': p[2], 'roll1': p[3], 'kosten': best}))
if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]))
