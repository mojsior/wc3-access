"""The first Prologue mission as a reporter met it: Thrall (player 0) off the map in the opening
cutscene, his grunts (player 3) on it. The mod must take player 0 as you, and the scanner must
see what Thrall sees as he walks to the murloc huts.

    python tools/sim/prologue_slot.py <campaign-catalog.json>
"""
import json
import os
import sys
import time

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, os.path.join(here, "..", "..", "src")]

import player                                  # noqa: E402  (sets up the fake speech)
import world as W                               # noqa: E402

cat = json.load(open(sys.argv[1], encoding="utf-8"))["maps"]
key = next(k for k, v in cat.items() if v["name"] == "Prologue01")
info = cat[key]


class Fake(W.World):
    """A World on a list of things: snapshot as the real one, sight included."""

    def __init__(self, things):
        self.list = things
        self.eye_owners, self._eye_grid, self.fallen = None, {}, {}
        self.cam_candidates, self.dest_names, self.trees, self.trees_seen = [], {}, {}, set()
        self.obstacles = {}

    def snapshot(self, hidden=False):
        out = [W.Thing(t.addr, t.tid, t.name, t.owner, t.kind, t.x, t.y, 0.0, True,
                       hidden=t.hidden) for t in self.list]
        self._sight([t for t in out if t.in_play])
        return out if hidden else [t for t in out if t.in_play]

    def reread(self, t):
        return next((n for n in self.snapshot(True) if n.addr == t.addr), None)

    def known_trees(self, explored=None):
        return []

    def known_obstacles(self, also=None):
        return []

    def cinematic(self):
        return False

    def camera(self):
        return None


addr = [0x1000]


def thing(tid, name, owner, x, y, kind=W.KIND_GROUND, hidden=False):
    addr[0] += 0x10
    return W.Thing(addr[0], tid.encode(), name, owner, kind, x, y, 0.0, True, hidden=hidden)


thrall = thing("Othr", "Thrall", 0, -6907, -3099, hidden=True)       # in the opening cutscene
things = [thrall, thing("nmdm", "Medivh", 2, 3502, 4076)]
things += [thing("ogru", "Grunt", 3, v[1], v[2]) for v in info["units"].values() if v[0] == "ogru"]
for tid, x, y in info["placed"]:
    kind = W.KIND_BUILDING if tid in ("nmh0", "nmh1", "nfh0", "nfh1", "ngnh", "ngt2") else W.KIND_GROUND
    things.append(thing(tid, {"nmrl": "Murloc", "nmh0": "Murloc Hut", "nmh1": "Murloc Hut"}.get(tid, tid),
                        W.NEUTRAL_HOSTILE if tid != "npig" and tid != "nder" else W.NEUTRAL_PASSIVE, x, y, kind))

wld = Fake(things)
m = player.make_match(type("G", (), {"me": lambda s: type("P", (), {"n": 0})()})(), cat)
m.world = wld
m._identified, m._identify_at, m.known, m.dialog = None, 0.0, None, None
m._saved_map_key = lambda: None
m._quests_back = lambda things: None
m.campaign.objectives = lambda: []
m.cat_now = "Creeps"
m._begun_at = time.time()

bad = []
start = wld.snapshot()
m.me = wld.local_player(start)
print("guess at the start:", m.me)
wld.eye_owners = {m.me}
m.campaign.map, m.campaign.map_key = None, None
m._campaign_check(start)                       # identified at the start, Thrall off the map
print("after the map is told:", m.me, m.campaign.map and m.campaign.map["name"])
m._campaign_check(wld.snapshot(hidden=True))   # the watch loop's look (hidden things too)
print("after the first watch look:", m.me)
if m.me != 0:
    bad.append(f"you are player {m.me}, not 0")

# The cutscene ends; Thrall walks to the murloc huts.
thrall.hidden = False
seen_at = {}
for x, y in [(-6907, -3099), (-4000, -2000), (-1500, -1400), (-600, -1300)]:
    thrall.x, thrall.y = x, y
    wld.eye_owners = m._eye_owners()
    m._explore(wld.snapshot())
    m.refresh()
    names = sorted(e[1].name for e in m.items)
    seen_at[(x, y)] = names
    print(f"Thrall at {x},{y}: creeps {names}")
if "Murloc" not in seen_at[(-600, -1300)]:
    bad.append("the murlocs by the huts are not in the scanner when Thrall is there")
if seen_at[(-6907, -3099)] == seen_at[(-600, -1300)]:
    bad.append("the scanner did not change as Thrall walked")
m.cat_now = "Units"
m.refresh()
if not any(e[1].name == "Thrall" for e in m.items):
    bad.append("Thrall is not in Units")
print("Units:", [e[1].name for e in m.items])
print("FAIL: " + "; ".join(bad) if bad else "PASS")
sys.exit(1 if bad else 0)
