"""playscan.py : every (bottom, left, top, right) float quad inside the map's edges, tile-aligned,
at least half the map each way: what world.find_playable() chooses from (read-only)."""
import os, sys, struct, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import numpy as np
import gamemem, gamewin
P = gamemem.Process(gamewin.game_pid())
B, L, T, R = map(float, sys.argv[1:5])
t0 = time.time()
found = {}
total = 0
for base, size in P.regions():
    d = P.read(base, size)
    if not d or len(d) < 16:
        continue
    total += len(d)
    a = np.frombuffer(d[:len(d) // 4 * 4], dtype=np.float32)
    b, l, t, r = a[:-3], a[1:-2], a[2:-1], a[3:]
    m = (l >= L) & (r <= R) & (b >= B) & (t <= T) & ((r - l) >= (R - L) / 2) & ((t - b) >= (T - B) / 2)
    idx = np.nonzero(m)[0]
    for i in idx:
        q = (float(b[i]), float(l[i]), float(t[i]), float(r[i]))
        if all(v % 32 == 0 for v in q):
            found.setdefault(q, []).append(base + 4 * int(i))
print(f"{total / 1e6:.0f} MB in {time.time() - t0:.1f} s")
for q, hs in sorted(found.items(), key=lambda kv: -(kv[0][3] - kv[0][1]) * (kv[0][2] - kv[0][0])):
    print(q, len(hs), hex(hs[0]))
