"""maprect.py : the map's edges (objects at exe+0x28690b0: bottom, left, top, right at +0x0c)"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import gamemem, gamewin
P = gamemem.Process(gamewin.game_pid())
from collections import Counter
c = Counter()
for a in P.find_all(struct.pack("<Q", P.base + 0x28690b0), 8):
    d = P.read(a, 0x30)
    c[struct.unpack_from("<4f4i", d, 0x0c)] += 1
for k, n in c.most_common(20):
    print(n, k)
