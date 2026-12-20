"""A virtual player who plays every campaign mission by the mod's Objectives category alone: it
goes where the scanner says, fights what stands there, takes what lies there, and the mission's
own script (vgame.py) says whether that did the objective.

    python tools/sim/player.py <cache> [report file] [mission name part]

For each objective of each mission:
    right     the script completed it as the player did what the scanner said for it
    right in its turn   the same, once the steps the script wants before it were marked done
    along     it completed while doing another objective, or by itself (a timer)
    no place  the scanner told no place for it
    wrong     the scanner told places, and nothing there completed it
    unseen    the mission did not come to it in the virtual game
"""
import collections
import json
import math
import os
import re
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor

import data
import vgame
from vgame import tid

import campaign
from questscript import ASIDE, Places, Script, flat
import match as M
import speech
import world as W

speech.speak = lambda *a, **k: None


class FakeProcess:
    base = 0

    def read(self, a, n):
        return b""

    def u64(self, a):
        return 0

    def i32(self, a):
        return 0


class FakeWorld:
    """The world as the mod's memory reader would tell it, from the virtual game."""

    def __init__(self, g):
        self.g, self.p = g, FakeProcess()
        self.eye_owners, self.cam_candidates, self.dest_names = None, [], {}

    def thing(self, u):
        g = self.g
        kind = W.KIND_BUILDING if g.is_building(u.tid) else W.KIND_AIR if g.is_air(u.tid) else W.KIND_GROUND
        return W.Thing(u.addr, u.tid.encode("latin1"), g.name_of(u), u.owner.n, kind, u.x, u.y, 0.0, True,
                       hidden=u.hidden)

    def snapshot(self, hidden=False):
        g = self.g
        out = [self.thing(u) for u in g.units if u.alive]
        for it in g.items:
            if not it.removed and not it.held and it.vis:
                t = tid(it.t)
                out.append(W.Thing(0x10000000 + id(it) % 0x10000000, t.encode("latin1"), g.unames.get(t, t), 27,
                                   W.KIND_ITEM, it.x, it.y, 0.0, True))
        return out

    def known_obstacles(self, also=None):
        out = []
        for d in self.g.dests:
            t = tid(d.t).encode("latin1")
            if d.life > 0 and not d.removed and also and also(t, d.x, d.y):
                out.append((0x20000000 + id(d) % 0x10000000, t, "Gate", d.x, d.y, 0.0, d.life))
        return out

    def reread(self, t):
        return next((self.thing(u) for u in self.g.units if u.addr == t.addr and u.alive), None)

    def camera(self):
        return None

    def cinematic(self):
        return not self.g.ui


def make_match(g, catalog):
    """The mod's own Match, on the virtual game."""
    m = object.__new__(M.Match)
    m.pid, m.world, m.proc = 0, FakeWorld(g), FakeProcess()
    m.me, m.main = g.me().n, (0.0, 0.0)
    m.hero_names, m.gathering, m.queues = {}, {}, {}
    m.mines, m.bases, m.mines_ever, m.mines_seen = [], [], {}, set()
    m.explored, m._explored_from = set(), set()
    m.enemy_buildings, m.last_seen, m.neutral_seen = {}, {}, set()
    m.cat_now, m.cat_total, m.sub, m.index, m.items, m.pick = "Objectives", 0, 0, -1, [], None
    m.said, m.been = [], {}
    m.say = lambda t, **k: m.said.append(t)
    m.campaign = campaign.Campaign(0)
    m.campaign.catalog = catalog
    return m


class Player:
    def __init__(self, cache, name, key, catalog):
        self.g = vgame.Game(cache, key)
        self.name, self.key, self.cache = name, key, cache
        self.sc = self.places = None
        self.seconds = set()
        self.turned = set()                        # objectives whose steps before were marked done
        self.g.start()
        self.m = make_match(self.g, catalog)
        self.c = self.m.campaign
        self.n_text = self.n_scene = 0
        self.tried = collections.Counter()         # (objective, place) -> times gone there
        self.said_places = {}                      # objective text -> places the scanner told
        self.noplace, self.forced = set(), set()
        self.log = []
        self.identified = None
        self.diffs = collections.Counter()

    # ------------------------------------------------------------ what the game shows
    def feed(self):
        g = self.g
        if self.identified is None and g.now > 1:
            m = self.m
            m.mines = [t for t in m.world.snapshot() if t.is_mine]
            if self.c.identify(self.m.world.snapshot()):
                self.identified = self.c.map["name"]
        for _, who, text in g.scenes[self.n_scene:]:
            self.c.dialogue(text)
        self.n_scene = len(g.scenes)
        for _, text in g.texts[self.n_text:]:
            for x in W.strip_colours(text).split("\0"):
                if self.c.is_quest_message(x):
                    self.log.append(f"{g.now:6.0f}    MESSAGE {campaign.plain(x)!r}")
                self.c.on_message(x)
        self.n_text = len(g.texts)
        if hasattr(self.m, "objectives_seen"):
            self.m.objectives_seen(self.m.world.snapshot())

    def run(self, sec):
        end = self.g.now + sec
        while self.g.now < end and not self.g.over:
            self.g.run(min(1.0, end - self.g.now))
            self.feed()

    def cutscene(self, most=600):
        """Waits while a cutscene plays."""
        end = self.g.now + most
        while not self.g.ui and self.g.now < end and not self.g.over:
            self.run(2)

    # ------------------------------------------------------------ the player's hands
    def mine(self):
        g, me = self.g, self.g.me()
        us = [u for u in g.units if u.owner is me and u.alive and not u.hidden and not g.is_building(u.tid)]
        us.sort(key=lambda u: (not u.tid[:1].isupper(), u.paused))
        return us

    def go(self, x, y):
        """Your heroes and some of your army, there."""
        for i, u in enumerate(self.mine()[:14]):
            u.paused = False
            u.dest = None
            a = i * 0.8
            r = 0 if i == 0 else 40 + 12 * i
            self.g.place(u, x + r * math.cos(a), y + r * math.sin(a))
            if self.g.over:
                return

    def fight(self, x, y, r):
        g, me = self.g, self.g.me()
        for u in list(g.units):
            if u.alive and not u.hidden and not u.invul and u.owner is not me and not g.allied(me, u.owner) \
                    and u.owner.n != 27 and u.owner.ctrl != "rescuable" and math.hypot(u.x - x, u.y - y) < r:
                us = self.mine()
                g.attack(u, us[0] if us else None)
                if g.over or not g.ui:
                    return

    def take(self, x, y, r=700):
        us = self.mine()
        if not us:
            return
        for it in list(self.g.items):
            if not it.removed and not it.held and it.vis and math.hypot(it.x - x, it.y - y) < r:
                self.g.place(us[0], it.x, it.y)
                self.g.pick_up(us[0], it)

    def break_gates(self, x, y, r=700):
        used = self.c.map.get("dests", []) if self.c.map else []
        for d in list(self.g.dests):
            if d.life > 0 and not d.inv and math.hypot(d.x - x, d.y - y) < r and any(
                    abs(d.x - e[1]) < 64 and abs(d.y - e[2]) < 64 for e in used):
                us = self.mine()
                self.g.break_(d, us[0] if us else None)

    def make(self, t, n=1):
        """Builds or trains a thing, as the objective asks."""
        g, me = self.g, self.g.me()
        code = int.from_bytes(t.encode("latin1"), "big")
        us = self.mine()
        x, y = (us[0].x, us[0].y) if us else self.m.main
        for i in range(n):
            u = g.CreateUnit(me, code, x + 200 + 60 * i, y - 200, 270)
            if g.is_building(t):
                g.player_event(me, "EVENT_PLAYER_UNIT_CONSTRUCT_START", unit=u)
                g.both(u, "CONSTRUCT_FINISH", unit=u)
            else:
                g.player_event(me, "EVENT_PLAYER_UNIT_TRAIN_FINISH", unit=u, made=u)

    # ------------------------------------------------------------ one objective
    def open_goals(self):
        """[(quest, objective text, [(x, y, what, build or None)])] from the mod."""
        m = self.m
        if hasattr(m, "objective_goals"):
            return [(q, text, t) for q, _, text, t in m.objective_goals()]
        out = []
        for q in self.c.objectives():
            if q.done or q.failed:
                continue
            open_ = [t for t, d in q.items.values() if not d and not campaign.STANDING.search(t)]
            text = open_[0] if open_ else q.title
            if not open_ and q.items:
                continue                          # standing conditions only
            out.append((q, text, [(x, y, w, None) for x, y, w in m.objective_targets(q)]))
        return out

    def truth(self, text):
        """The quest item (or quest) of that text in the game's own log."""
        n = campaign.norm(text)
        for q in self.g.quests:
            if q.gone:
                continue
            for it in q.items:
                if campaign.norm(it.text) == n:
                    return it
        return next((q for q in self.g.quests if campaign.norm(q.title) == n and not q.gone), None)

    def act(self, text, p):
        x, y, what, build = p
        g = self.g
        g.reason = text
        self.log.append(f"{g.now:6.0f} {text!r}: {what or 'place'} {x:.0f},{y:.0f} {build or ''}")
        n = len(g.changes)
        if build:
            self.make(build[0] or "hpea", build[1])
            self.run(3)
        else:
            self.go(x, y)
            self.run(2)
            if len(g.changes) == n and g.ui and not g.over:
                self.take(x, y)
                self.fight(x, y, 250)
                self.run(1)
            if len(g.changes) == n and g.ui and not g.over:
                self.fight(x, y, 900)
                self.break_gates(x, y)
                self.take(x, y)
                self.run(5)
                self.mend(x, y)
        for _ in range(6):                        # the script's own pauses before it tells
            if len(g.changes) == n and g.ui and not g.over:
                self.run(2)
        self.cutscene()
        g.reason = ""

    def chain(self, text):
        """The triggers with events that lead to the objective's completion, in the script."""
        if self.places is None:
            with open(os.path.join(self.cache, "maps", self.key, "war3map.j"), encoding="utf-8",
                      errors="replace") as f:
                self.sc = Script(f.read())
            self.places = Places(self.sc, self.c.map, None)
        sc, pl = self.sc, self.places
        level = []
        for k in self.keys(text):
            pat = re.compile(r"Completed\w*\(\s*" + re.escape(k) + r"\s*,\s*true")
            level += [fn for fn, b in sc.bodies.items() if pat.search(b) and not ASIDE.search(fn)]
        out, seen = [], set(level)
        for _ in range(6):
            out += [pl.trig_of[f] for f in level if pl.events.get(pl.trig_of.get(f))]
            level = [c for f in level for c, _ in pl.callers.get(f, ()) if c not in seen and not ASIDE.search(c)]
            seen.update(level)
        return list(dict.fromkeys(out))

    def its_turn(self, text):
        """What the objective's triggers wait for besides the place: the steps of the quest
        before it, marked as done (a mission's order, a chapter's progress kept from others)."""
        g = self.g
        for trig in self.chain(text)[:6]:
            t = g.ns.get("J" + trig)
            if t is not None:
                g.EnableTrigger(t)
            for c in self.places.conds.get(trig, ()):
                body = self.sc.reach(c + "()")
                for v, op, n in re.findall(r"(udg_\w+) (==|>=) (\d+|true|false)\b", body):
                    if not re.search(r"GameOver|Cancel|Skip|Cinematic|Dead", v, re.I) and "J" + v in g.ns:
                        g.ns["J" + v] = n == "true" if n in ("true", "false") else int(n)
                for v in re.findall(r"IsQuestItemCompleted\((udg_\w+)\) == true", body):
                    it = g.ns.get("J" + v)
                    if it is not None:
                        g.QuestItemSetCompleted(it, True)

    def keys(self, text):
        info = self.c.map
        keys = {op[2] for t in info["funcs"].values() for op in flat(t) if op[0] == "item" and op[3] == text}
        keys |= {k for k, q in info["quests"].items() if q["title"] == text}
        return keys | {k for q in self.c.quests.values() for k, v in q.items.items() if v[0] == text}

    def mend(self, x, y, r=700):
        """Repairs what is broken and not an enemy's."""
        g, me = self.g, self.g.me()
        for u in list(g.units):
            if u.alive and g.is_building(u.tid) and math.hypot(u.x - x, u.y - y) < r and u.life < u.maxlife \
                    and (u.owner is me or g.allied(me, u.owner) or u.owner.n == 27):
                u.life = u.maxlife
                g.life_check(u)

    def force(self, text):
        """The scanner had nothing (more) for it: the script's own trigger does it, so the
        mission goes on to what comes next."""
        g, info = self.g, self.c.map
        self.forced.add(text)
        g.reason = "FORCED " + text
        self.log.append(f"{g.now:6.0f} {text!r}: FORCED")
        keys = self.keys(text)
        for fn, ops in ((f, list(flat(t))) for f, t in info["funcs"].items()):
            if any(op[0] in ("idone", "done") and op[1] in keys for op in ops):
                f = g.ns.get("J" + fn)
                if f:
                    g.call(f, {"unit": (self.mine() or [None])[0]})
                    break
        self.run(5)
        self.cutscene()
        g.reason = ""

    def compare(self):
        """The mod's quest log against the game's."""
        was = set(self.diffs)
        truth = {campaign.norm(campaign.plain(q.title)): q for q in self.g.quests if not q.gone and q.disc and q.on}
        mod = {campaign.norm(q.title): q for q in self.c.objectives()}
        for n, q in truth.items():
            if n not in mod:
                self.diffs[f"missing quest {q.title}"] += 1
            else:
                o = mod[n]
                if o.done != q.done or o.failed != q.fail:
                    self.diffs[f"state of {q.title}: mod {'done' if o.done else 'failed' if o.failed else 'open'}, "
                               f"game {'done' if q.done else 'failed' if q.fail else 'open'}"] += 1
                have = {campaign.norm(t): d for t, d in o.items.values()}
                for it in q.items if not q.done else ():
                    t = campaign.norm(campaign.plain(it.text))
                    if t not in have:
                        self.diffs[f"missing objective {it.text}"] += 1
                    elif have[t] != it.done:
                        self.diffs[f"objective {it.text}: mod {have[t]}, game {it.done}"] += 1
                want = {campaign.norm(campaign.plain(it.text)) for it in q.items}
                for t in have if not (q.done or o.done) else ():
                    if t not in want:
                        self.diffs[f"extra objective {t}"] += 1
        for n, q in mod.items():
            if n not in truth:
                self.diffs[f"extra quest {q.title}"] += 1
        for d in self.diffs:
            if d not in was:
                self.log.append(f"{self.g.now:6.0f}       DIFFERS {d}")

    def play(self, steps=220, most=7200):
        g = self.g
        self.run(3)
        self.cutscene(900)
        self.run(3)
        us = self.mine()
        halls = [u for u in g.units if u.owner is g.me() and u.alive and u.tid in vgame.HALLS]
        first = (halls or us or [None])[0]
        if first:
            self.m.main = (first.x, first.y)
        t0 = time.time()
        for _ in range(steps):
            if g.over or g.now > most or time.time() - t0 > 40:
                break
            if not g.ui:
                self.cutscene()
                self.run(2)
            self.run(1)
            self.compare()
            todo = None
            for q, text, places in self.open_goals():
                if places:
                    self.said_places.setdefault(text, [])
                    for p in places:
                        k = [round(p[0]), round(p[1]), p[2] or (p[3] and "build " + p[3][0]) or ""]
                        if k not in self.said_places[text]:
                            self.said_places[text].append(k)
                else:
                    if text not in self.said_places:
                        self.noplace.add(text)
                fresh = [p for p in places if self.tried[(text, round(p[0]) // 64, round(p[1]) // 64)] < 2]
                if fresh and (todo is None or todo[1] is None):
                    fresh.sort(key=lambda p: self.tried[(text, round(p[0]) // 64, round(p[1]) // 64)])
                    todo = (text, fresh[0])
                elif not fresh and todo is None and text not in self.forced:
                    todo = (text, None)
            if todo is None:
                self.run(60)                      # nothing to go to: a timer, a wait
            elif todo[1] is None:
                self.force(todo[0])
            else:
                text, p = todo
                self.tried[(text, round(p[0]) // 64, round(p[1]) // 64)] += 1
                if text in self.seconds and text not in self.turned:
                    self.turned.add(text)
                    self.its_turn(text)
                self.seconds.add(text)
                self.act(text, p)
        return self.report()

    def report(self):
        g = self.g
        done = {}
        for when, what, q, it, reason in g.changes:
            if what in ("idone", "done"):
                done.setdefault(it or q, reason)
        rows = []
        for q in g.quests:
            if q.gone:
                continue
            for it in q.items or [q]:
                text = campaign.plain(it.text if it is not q else q.title).strip()
                if campaign.STANDING.search(text):
                    continue
                why = done.get(it) if it in done else done.get(q)
                st = "unseen" if not q.disc else None
                forced = why is not None and why.startswith("FORCED")
                same = why is not None and campaign.norm(why) == campaign.norm(text)
                if same:
                    st = "right in its turn" if campaign.norm(text) in {campaign.norm(t) for t in self.turned} \
                        else "right"
                elif why is not None and not forced:
                    st = "along" if text in self.said_places or text not in self.noplace else "no place"
                elif text in self.said_places:
                    st = "wrong"
                elif text in self.noplace or forced:
                    st = "no place"
                st = st or "unseen"
                rows.append([st, q.title, text, self.said_places.get(text, [])[:8], why])
        return {"name": self.name, "key": self.key, "identified": self.identified, "over": g.over,
                "time": round(g.now), "rows": rows, "errors": g.errors, "diffs": dict(self.diffs),
                "log": self.log}


def one(a):
    cache, name, key = a
    t = time.time()
    with open(os.path.join(cache, "catalog.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    try:
        r = Player(cache, name, key, catalog).play()
    except Exception:
        import traceback
        r = {"name": name, "key": key, "crash": traceback.format_exc()[-900:], "rows": [], "diffs": {}, "errors": []}
    r["secs"] = round(time.time() - t, 1)
    return r


def parse(a):
    cache, name, key = a
    d = os.path.join(cache, "maps", key)

    def rd(f):
        with open(os.path.join(d, f), "rb") as h:
            return h.read()
    return key, campaign.parse_map(rd("war3map.j").decode("utf-8", "replace"),
                                   rd("war3map.wts").decode("utf-8", "replace"), rd("war3map.w3i"))


def main():
    cache, out = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
    part = sys.argv[3] if len(sys.argv) > 3 else ""
    ms = data.missions(cache)
    t = time.time()
    with ProcessPoolExecutor(10) as ex:
        # The catalog as the mod would build it, by the code as it is now.
        cat = {k.replace("_", ":"): v for k, v in ex.map(parse, [(cache, n, k) for n, k in ms])}
        campaign.link_versions(cat)
        with open(os.path.join(cache, "catalog.json"), "w", encoding="utf-8") as f:
            json.dump(cat, f)
        res = list(ex.map(one, [(cache, n, k) for n, k in ms if part in n]))
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    tot = collections.Counter(r[0] for x in res for r in x["rows"])
    print(f"{len(res)} missions, {time.time() - t:.0f} s, objectives: {dict(tot)}")
    print("not told which map:", [x["name"] + " " + x["key"] for x in res if x.get("identified") != x["name"]])
    print("crashes:", [(x["name"], x["crash"][-300:]) for x in res if x.get("crash")][:3])
    print("quest log differs:", sum(1 for x in res if x["diffs"]), "missions; over:",
          dict(collections.Counter(str(x.get("over")).split()[0] for x in res)))
    print("slowest:", sorted(((x["secs"], x["name"]) for x in res), reverse=True)[:4])


if __name__ == "__main__":
    main()
