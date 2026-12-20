"""Every mission's script, run for two minutes of game time: does the virtual game hold up?

    python tools/sim/smoke.py <cache>
"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import data
from vgame import Game


def one(a):
    cache, n, k = a
    t = time.time()
    try:
        g = Game(cache, k)
        t1 = time.time()
        g.start()
        g.run(120)
    except Exception:
        import traceback
        return n, k, "CRASH " + traceback.format_exc()[-500:]
    return n, k, (f"{t1 - t:.1f}+{time.time() - t1:.1f}s units {len(g.units)} quests "
                  f"{sum(q.disc for q in g.quests)}/{len(g.quests)} texts {len(g.texts)} scenes {len(g.scenes)} "
                  f"over {g.over} err {g.errors[:4]}")


if __name__ == "__main__":
    ms = data.missions(sys.argv[1])
    with ProcessPoolExecutor(10) as ex:
        for r in ex.map(one, [(sys.argv[1], n, k) for n, k in ms]):
            print(*r)
