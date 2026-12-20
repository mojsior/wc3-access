"""Page Down and Page Up through every scanner list of every mission, as the keys do.

    python tools/sim/scanlist.py <cache>      (after player.py, which writes the catalog)

Page Down must go through every entry once and stop at the last; Page Up back to the first and
stop there; gold mines and trees from the nearest to your main base to the farthest, also when
a tree is cut on the way. The trees are made up (a fixed scatter); the gold mines are the map's.
"""
import json
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor

import data
import player
from questscript import flat


def walk(m, name, sub, bad, cut=None):
    """Down to the end and back up: what is wrong goes to bad."""
    where = f"{m.campaign.map['name']} {name}, {sub}"
    n = len(m.items)
    order = [e[1] for e in m.items]
    m.index, m.pick = -1, None
    m.move(-1)                                     # Page Up first: the top, not the far end
    if m.index != 0:
        bad.append(f"{where}: opened at {m.index}")
    m.index, m.pick = -1, None
    went = []
    for k in range(n):
        m.move(1)
        went.append(m.pick)
        if cut and k == n // 2:
            cut(m.pick)
    same = player.M.same_thing
    if not cut:
        skipped = [i for i, (a, b) in enumerate(zip(went, order)) if not same(a, b)]
    else:
        while not m.said[-1].startswith("Bottom. ") and len(went) < n + 3:
            m.move(1)
            went.append(m.pick)
        d = [t.dist(*m.main) for t in went]
        skipped = [i for i, t in enumerate(order) if not any(same(t, o) for o in went)]
        if d != sorted(d):
            bad.append(f"{where}: not nearest first after a tree was cut")
    if skipped:
        bad.append(f"{where}: {n} entries, Page Down went wrong at {skipped[:6]}")
    n = len(m.items)                               # one less when the only tree there was cut
    for step, end, word in ((1, n - 1, "Bottom. "), (-1, 0, "Top. ")):
        if step < 0:
            for _ in range(n - 1):
                m.move(-1)
        if m.index != end:
            bad.append(f"{where}: at {m.index}, not {end}")
        for _ in range(2):
            m.move(step)
            if m.index != end or not m.said[-1].startswith(word):
                bad.append(f"{where}: past the end: {m.index}, {m.said[-1][:60]}")
    if name == "Resources":
        d = [t.dist(*m.main) for t in order]
        if d != sorted(d):
            bad.append(f"{where}: not nearest first: {[round(x) for x in d[:8]]}")
    return n


def one(a):
    cache, name, key = a
    with open(os.path.join(cache, "catalog.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    p = player.Player(cache, name, key, catalog)
    p.g.run(2)
    m, c = p.m, p.c
    c.map_key = key.replace("_", ":")
    c.map = catalog[c.map_key]
    c._start_map()
    c.mask_off = True
    for tree in c.map["funcs"].values():           # every quest and objective, told
        for op in flat(tree):
            if op[0] == "item":
                q = c._quest(op[1])
                if q:
                    q.known = True
                    q.items.setdefault(op[2], [op[3], False])
    mine = p.mine()
    if mine:
        m.main = (mine[0].x, mine[0].y)
    r = random.Random(key)
    trees = []
    for _ in range(50):                            # woods of a few trees, and lone ones
        x, y = r.uniform(-9000, 9000), r.uniform(-9000, 9000)
        trees += [(x + r.uniform(-300, 300), y + r.uniform(-300, 300)) for _ in range(r.choice((1, 8)))]
    m.world.known_trees = lambda explored=None: trees

    def cut(t):
        if (t.x, t.y) in trees:
            trees.remove((t.x, t.y))
    bad, n = [], 0
    for name in m.categories():
        m.cat_now, m.sub, m.sub_key = name, 0, None
        for sub in list(m.refresh()):
            m.sub_key = (name, sub)
            m.refresh()
            if m.items:
                n += walk(m, name, sub, bad, cut if sub == "Trees" else None)
    return bad, n


if __name__ == "__main__":
    ms = data.missions(sys.argv[1])
    with ProcessPoolExecutor(10) as ex:
        res = list(ex.map(one, [(sys.argv[1], n, k) for n, k in ms]))
    bad = [b for r in res for b in r[0]]
    print(f"{len(res)} missions, {sum(r[1] for r in res)} entries, {len(bad)} wrong")
    for b in bad[:30]:
        print("  " + b)
