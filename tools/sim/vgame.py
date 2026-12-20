"""A virtual Warcraft III: a campaign map's own script, run with the game's own Blizzard.j, on
a world of units, areas, items, timers and quests kept here. No graphics, no pathfinding (units
walk straight), no fighting of their own: what dies is what the tester kills.

    g = Game(cache, key); g.start(); g.run(30)
"""
import heapq
import json
import math
import os
import pickle
import random

import data
import jass

ERRORS = None


class JassError(Exception):
    pass


ERRORS = (JassError, TypeError, AttributeError, KeyError, RecursionError, ValueError, IndexError)


class Obj:
    def __init__(self, kind, **k):
        self.kind = kind
        self.__dict__.update(k)

    def __repr__(self):
        return f"<{self.kind}>"


class Arr(dict):
    def __init__(self, default):
        self.default = default

    def __missing__(self, k):
        return self.default


def _div(a, b):
    if isinstance(a, int) and isinstance(b, int):
        if b == 0:
            raise JassError("division by zero")
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b >= 0) else -q
    return a / b if b else 0.0


def _add(a, b):
    if a is None or b is None:
        return (a or "") + (b or "")
    return a + b


def tid(n):
    return n.to_bytes(4, "big").decode("latin1") if n else ""


class Unit:
    kind = "unit"
    ids = 0x100000

    def __init__(self, g, owner, t, x, y):
        Unit.ids += 0x1000
        self.addr = Unit.ids
        self.t, self.tid, self.owner, self.x, self.y = t, tid(t), owner, float(x), float(y)
        self.home = (self.x, self.y)
        self.hidden = self.paused = self.invul = self.removed = False
        self.maxlife = self.life = g.life_of(self.tid)
        self.dest = None
        self.inside, self.near = set(), set()
        self.items = [None] * 6
        self.level, self.user, self.order = 1, 0, 0
        self.types, self.abil = set(), {}
        self.face, self.name, self.dead_at = 0.0, None, None

    @property
    def alive(self):
        return not self.removed and self.life > 0.405

    def __repr__(self):
        return f"<{self.tid} p{self.owner.n} {self.x:.0f},{self.y:.0f}{'' if self.alive else ' dead'}>"


LIB = {}


def load_lib(cache):
    """common.j and Blizzard.j, translated once for all maps."""
    if cache in LIB:
        return LIB[cache]
    p = os.path.join(cache, f"lib-{os.path.getmtime(jass.__file__):.0f}.pickle")
    try:
        with open(p, "rb") as f:
            lib = pickle.load(f)
    except (OSError, EOFError):
        def rd(n):
            with open(os.path.join(cache, n), encoding="utf-8", errors="replace") as f:
                return f.read()
        lib = jass.translate([rd("common.j"), rd("Blizzard.j")])
        with open(f"{p}.{os.getpid()}", "wb") as f:
            pickle.dump(lib, f)
        try:
            os.replace(f"{p}.{os.getpid()}", p)
        except OSError:
            pass
    with open(os.path.join(cache, "units.json"), encoding="utf-8") as f:
        LIB[cache] = lib + (compile(lib[0], "Blizzard", "exec"), json.load(f))
    return LIB[cache]


def _resp(*names):
    """An event response native: what the running thread's event says."""
    def f(self):
        for n in names:
            v = self.cur.get(n)
            if v is not None:
                return v
        return None
    return f


HALLS = ("htow", "hkee", "hcas", "ogre", "ostr", "ofrt", "unpl", "unp1", "unp2", "etol", "etoa", "etoe")
CONTROL = {"MAP_CONTROL_USER": "user", "MAP_CONTROL_COMPUTER": "computer", "MAP_CONTROL_RESCUABLE": "rescuable",
           "MAP_CONTROL_NEUTRAL": "neutral", "MAP_CONTROL_CREEP": "creep"}


class Game:
    def __init__(self, cache, key, seed=1, gamecache=None):
        import campaign
        self.key = key
        d = os.path.join(cache, "maps", key)

        def rd(n):
            p = os.path.join(d, n)
            if not os.path.exists(p):
                return b""
            with open(p, "rb") as f:
                return f.read()
        self.script = rd("war3map.j").decode("utf-8", "replace")
        self.wts_text = rd("war3map.wts").decode("utf-8", "replace")
        self.w3i = rd("war3map.w3i")
        self.wts = campaign._wts(self.wts_text)
        lib = load_lib(cache)
        self.udata, self.unames = lib[5]["units"], lib[5]["names"]
        self.custom = data.custom_units(rd("war3map.w3u"), self.wts)
        self.rnd = random.Random(seed)
        self.now, self.seq, self.heap = 0.0, 0, []
        self.units, self.dests, self.items = [], [], []
        self.players = [Obj("player", n=n, color=n, ally=set(), team=0, ctrl=None, tech={}, state={})
                        for n in range(28)]
        self.unit_trigs = {}           # unit or widget -> [(event, trigger, filter)]
        self.player_trigs = {}         # (player n, event) -> [(trigger, filter)]
        self.region_trigs = []         # (region, trigger, filter, enter?)
        self.range_trigs = []          # (unit, range, trigger, filter)
        self.timer_trigs, self.var_trigs, self.state_trigs, self.tod_trigs = {}, [], [], []
        self.life_trigs = []
        self.quests, self.texts, self.scenes, self.pings, self.errors = [], [], [], [], []
        self.over, self.next_map = None, None
        self.cached, self.orders = gamecache if gamecache is not None else {}, {}
        self.cur = {}                  # the running thread's event (unit, killer, ...)
        self.enum = {}
        self.ops, self.tod, self.camera, self.ui = 0, 12.0, (0.0, 0.0), True
        self.tod_stop = False
        self.reason = ""               # what the tester is doing (kept with each quest change)
        self.changes = []              # (time, what, quest, item, reason)
        self.conv = {}
        ns = self.ns = {"Arr": Arr, "_div": _div, "_add": _add, "_tick": self._tick}
        for n, (args, ret) in lib[1].items():
            ns["J" + n] = getattr(self, n, None) or self._stub(n, ret)
        exec(lib[4], ns)
        src, _, self.gtypes, self.sleepy = jass.translate([self.script], lib[:4])
        exec(compile(src, key, "exec"), ns)

    # ------------------------------------------------------------------ plumbing
    def _stub(self, name, ret):
        if name.startswith("Convert"):
            return lambda i: (name, i)
        if ret == "nothing":
            return lambda *a: None
        v = {"integer": 0, "real": 0.0, "boolean": False, "string": ""}.get(ret, "h")
        if v != "h":
            return lambda *a: v
        if name.startswith(("Create", "Blz", "Add", "New", "Dialog", "Init")):
            return lambda *a: Obj(ret)
        return lambda *a: None

    def _tick(self):
        self.ops += 1
        if self.ops > 200000:
            raise JassError("too many steps without a wait")

    def s(self, x):
        """A text as the game shows it (TRIGSTR_ looked up)."""
        if x and x.startswith("TRIGSTR_"):
            try:
                return self.wts.get(int(x[8:]), x)
            except ValueError:
                return x
        return x or ""

    def g(self, name):
        return self.ns.get("J" + name)

    def life_of(self, t):
        c = self.custom.get(t)
        u = self.udata.get(c[0] if c else t, {})
        try:
            return float((c and c[1].get("uhpm")) or u.get("realHP") or u.get("HP") or 100) or 100.0
        except ValueError:
            return 100.0

    def base_type(self, t):
        return self.custom[t][0] if t in self.custom else t

    def is_building(self, t):
        c = self.custom.get(t)
        if c and "ubdg" in c[1]:
            return bool(c[1]["ubdg"])
        return self.udata.get(self.base_type(t), {}).get("isbldg") == "1"

    def is_air(self, t):
        return self.udata.get(self.base_type(t), {}).get("movetp") == "fly"

    def name_of(self, u):
        t = u.tid
        c = self.custom.get(t)
        return (c and c[1].get("unam")) or self.unames.get(t) or self.unames.get(self.base_type(t)) or t

    def hero_name(self, u):
        c = self.custom.get(u.tid)
        return u.name or (c and (c[1].get("upro") or "").split(",")[0]) or ""

    def at(self, delay, fn):
        self.seq += 1
        heapq.heappush(self.heap, (self.now + max(delay, 0.0), self.seq, fn))

    def call(self, fn, ctx=None, *args):
        """Runs a JASS function as a thread of its own."""
        keep, keep_ops = self.cur, self.ops
        self.cur, self.ops = ctx if ctx is not None else keep, 0
        try:
            r = fn(*args)
            if hasattr(r, "send"):
                self._step(r, self.cur)
                return None
            return r
        except ERRORS as e:
            self._fail(getattr(fn, "__name__", "?"), e)
        finally:
            self.cur, self.ops = keep, keep_ops

    def _fail(self, name, e):
        tb, where = e.__traceback__, ""
        while tb:
            where, tb = tb.tb_frame.f_code.co_name, tb.tb_next
        t = f"{name}/{where}: {type(e).__name__} {e}"
        if t not in self.errors:
            self.errors.append(t)

    def _step(self, gen, ctx):
        keep, keep_ops = self.cur, self.ops
        self.cur, self.ops = ctx, 0
        try:
            wait = next(gen)
            self.at(max(wait or 0.0, 0.05), lambda: self._step(gen, ctx))
        except StopIteration:
            pass
        except ERRORS as e:
            self._fail(gen.__name__, e)
        finally:
            self.cur, self.ops = keep, keep_ops

    def fire(self, trig, **ctx):
        if trig is None or not trig.on or trig.dead:
            return
        ctx["trig"] = trig
        if self.cond(trig, ctx):
            self.act(trig, ctx)

    def cond(self, trig, ctx):
        for c in trig.conds:
            if c is not None and not self.call(c.fn, ctx):
                return False
        return True

    def act(self, trig, ctx):
        for a in list(trig.acts):
            self.call(a, ctx)

    def test(self, filt, unit):
        if filt is None:
            return True
        keep = dict(self.enum)
        self.enum["filter"] = unit
        try:
            return bool(self.call(filt.fn))
        finally:
            self.enum = keep

    def start(self):
        for f in ("config", "main"):
            self.call(self.ns["J" + f], {})
        self.at(0.25, self._move)

    def run(self, seconds):
        end = self.now + seconds
        while self.heap and self.heap[0][0] <= end and not self.over:
            t, _, fn = heapq.heappop(self.heap)
            self.now = max(self.now, t)
            fn()
        self.now = max(self.now, end)

    # ------------------------------------------------------------------ movement
    def _move(self):
        step = 0.25
        for u in list(self.units):
            if u.dest is None or not u.alive or u.paused:
                continue
            fixed = isinstance(u.dest, tuple)
            tx, ty = u.dest if fixed else (u.dest.x, u.dest.y)
            d = math.hypot(tx - u.x, ty - u.y)
            go = 300 * step
            if d <= go + (0 if fixed else 60):
                if fixed:
                    u.dest = None
                    self.place(u, tx, ty)
                continue
            self.place(u, u.x + (tx - u.x) * go / d, u.y + (ty - u.y) * go / d)
        if not self.tod_stop:
            old, self.tod = self.tod, (self.tod + step * 24 / 480) % 24
            for trig, op, lim in list(self.tod_trigs):
                if self._cmp(op, self.tod, lim) and not self._cmp(op, old, lim):
                    self.fire(trig)
        for v in list(self.var_trigs):
            trig, name, op, lim, was = v
            val = self.ns.get("J" + name, 0.0)
            if val != was:
                v[4] = val
                if isinstance(val, (int, float)) and self._cmp(op, val, lim):
                    self.fire(trig)
        self.units = [u for u in self.units if not u.removed and not (
            u.dead_at is not None and self.now - u.dead_at > 90 and not u.tid[:1].isupper())]
        self.at(step, self._move)

    @staticmethod
    def _cmp(op, a, b):
        n = op[1] if op else 2
        return (a < b, a <= b, a == b, a >= b, a > b, a != b)[n]

    def place(self, u, x, y):
        u.x, u.y = float(x), float(y)
        self.entered(u)

    def entered(self, u):
        """The areas u is in now: fires those it entered or left, and who it came near."""
        if not u.alive:
            return
        now = set()
        for i, (reg, _, _, _) in enumerate(self.region_trigs):
            if any(r.x0 <= u.x <= r.x1 and r.y0 <= u.y <= r.y1 for r in reg.rects):
                now.add(i)
        was, u.inside = u.inside, now
        for i in sorted(now ^ was):
            reg, trig, filt, enter = self.region_trigs[i]
            if enter == (i in now) and self.test(filt, u):
                self.fire(trig, unit=u, region=reg)
        for i, (w, rng, trig, filt) in enumerate(list(self.range_trigs)):
            for o in (self.units if w is u else (u,)):
                if o is not w and o.alive:
                    self._range(i, o, w, rng, trig, filt)
        if u.owner.ctrl == "user":
            for o in list(self.units):
                if o.owner.ctrl == "rescuable" and o.alive and not o.hidden \
                        and math.hypot(o.x - u.x, o.y - u.y) < 350:
                    self.player_event(o.owner, "EVENT_PLAYER_UNIT_RESCUED", unit=o, rescuer=u)

    def _range(self, i, u, w, rng, trig, filt):
        if w.alive and math.hypot(u.x - w.x, u.y - w.y) <= rng:
            if i not in u.near:
                u.near.add(i)
                if self.test(filt, u):
                    self.fire(trig, unit=u)
        else:
            u.near.discard(i)

    # ------------------------------------------------------------------ events
    def player_event(self, p, name, **ctx):
        for trig, filt in list(self.player_trigs.get((p.n, self.g(name)), ())):
            if filt is None or self.test(filt, ctx.get("unit")):
                self.fire(trig, **ctx)

    def unit_event(self, u, name, **ctx):
        ev = self.g(name)
        for e, trig, filt in list(self.unit_trigs.get(u, ())):
            if e == ev and (filt is None or self.test(filt, ctx.get("unit"))):
                self.fire(trig, **ctx)

    def both(self, u, what, **ctx):
        self.unit_event(u, "EVENT_UNIT_" + what, **ctx)
        self.player_event(u.owner, "EVENT_PLAYER_UNIT_" + what, **ctx)

    def attack(self, u, by):
        """Fights u to the death, as far as the map lets it die. True when it died."""
        self.both(u, "ATTACKED", unit=u, attacker=by)
        self.unit_event(u, "EVENT_UNIT_ACQUIRED_TARGET", unit=u, target=by)
        if not u.alive or u.invul:
            return not u.alive
        self.unit_event(u, "EVENT_UNIT_DAMAGED", unit=u, damage=u.life, source=by)
        # Down in steps, so the triggers that wait for low health run.
        for part in (0.6, 0.25, 0.05):
            if not u.alive or u.invul:
                return not u.alive
            u.life = min(u.life, max(1.0, u.maxlife * part))
            self.life_check(u)
        if u.alive and not u.invul:
            self.die(u, by)
        return not u.alive

    def life_check(self, u):
        for lt in list(self.life_trigs):
            if lt[0] is u:
                now = self._cmp(lt[1], u.life, lt[2])
                if now and not lt[4]:
                    lt[4] = True
                    self.fire(lt[3], unit=u)
                elif not now:
                    lt[4] = False

    def die(self, u, by=None):
        if not u.alive:
            return
        u.life, u.dead_at, u.dest = 0.0, self.now, None
        self.both(u, "DEATH", unit=u, dying=u, killer=by)
        self.widget_death(u, unit=u, dying=u, killer=by)

    def widget_death(self, w, **ctx):
        for e, trig, filt in list(self.unit_trigs.get(w, ())):
            if e == "death":
                self.fire(trig, widget=w, **ctx)

    def break_(self, w, by=None):
        """Destroys a destructable."""
        if w.life > 0:
            w.life = 0.0
            self.widget_death(w, dest=w, killer=by)

    def pick_up(self, u, it):
        if it.held is u or it.removed:
            return
        if None not in u.items:
            u.items[5].held = None
            u.items[5] = None
        u.items[u.items.index(None)] = it
        it.held = u
        self.both(u, "PICKUP_ITEM", unit=u, item=it)
        if tid(it.t) in ("gold", "lmbr", "manh", "texp", "tkno", "tdex", "tint", "tstr") and it in u.items:
            u.items[u.items.index(it)] = None          # used up as it is taken
            it.removed = True

    # ------------------------------------------------------------------ natives: players
    def Player(self, n):
        return self.players[n] if isinstance(n, int) and 0 <= n < 28 else None

    def me(self):
        return next((p for p in self.players if p.ctrl == "user"), self.players[0])

    def GetLocalPlayer(self):
        return self.me()

    def GetBJMaxPlayers(self):
        return 24

    def GetBJMaxPlayerSlots(self):
        return 28

    def GetPlayerNeutralAggressive(self):
        return 24

    def GetBJPlayerNeutralVictim(self):
        return 25

    def GetBJPlayerNeutralExtra(self):
        return 26

    def GetPlayerNeutralPassive(self):
        return 27

    def GetPlayerId(self, p):
        return p.n if p else 0

    def _const(self, v, prefix):
        k = (prefix, v)
        if k not in self.conv:
            self.conv[k] = next((n[1:] for n, x in self.ns.items()
                                 if n.startswith("J" + prefix) and x == v), "")
        return self.conv[k]

    def SetPlayerController(self, p, c):
        p.ctrl = CONTROL.get(self._const(c, "MAP_CONTROL_"), "computer")

    def GetPlayerController(self, p):
        return self.g(next((k for k, v in CONTROL.items() if v == p.ctrl), "MAP_CONTROL_NEUTRAL"))

    def GetPlayerSlotState(self, p):
        return self.g("PLAYER_SLOT_STATE_PLAYING" if p.ctrl or p.n >= 24 else "PLAYER_SLOT_STATE_EMPTY")

    def SetPlayerColor(self, p, c):
        p.color = c

    def GetPlayerColor(self, p):
        return p.color if isinstance(p.color, tuple) else ("ConvertPlayerColor", p.color)

    def SetPlayerTeam(self, p, n):
        p.team = n

    def GetPlayerTeam(self, p):
        return p.team

    def SetPlayerState(self, p, st, v):
        p.state[st] = v
        for trig, q, s, op, lim in list(self.state_trigs):
            if q is p and s == st and self._cmp(op, v, lim):
                self.fire(trig)

    def GetPlayerState(self, p, st):
        return p.state.get(st, 0)

    def SetPlayerAlliance(self, a, b, what, on):
        (a.ally.add if on else a.ally.discard)((b.n, what))

    def GetPlayerAlliance(self, a, b, what):
        return (b.n, what) in a.ally

    def allied(self, a, b):
        return a is b or (b.n, self.g("ALLIANCE_PASSIVE")) in a.ally

    def IsPlayerAlly(self, a, b):
        return self.allied(a, b)

    def IsPlayerEnemy(self, a, b):
        return not self.allied(a, b)

    def IsUnitAlly(self, u, p):
        return bool(u) and self.allied(u.owner, p)

    def IsUnitEnemy(self, u, p):
        return bool(u) and not self.allied(u.owner, p)

    def SetPlayerTechMaxAllowed(self, p, t, n):
        p.tech[("max", t)] = n

    def SetPlayerTechResearched(self, p, t, n):
        p.tech[t] = n

    def GetPlayerTechResearched(self, p, t, sp):
        return p.tech.get(t, 0) > 0

    def GetPlayerTechCount(self, p, t, sp):
        return p.tech.get(t, 0) or sum(1 for u in self.units if u.owner is p and u.t == t and u.alive)

    def GetPlayerStructureCount(self, p, inc):
        return sum(1 for u in self.units if u.owner is p and u.alive and self.is_building(u.tid))

    def GetPlayerUnitCount(self, p, inc):
        return sum(1 for u in self.units if u.owner is p and u.alive and not self.is_building(u.tid))

    def GetPlayerStartLocation(self, p):
        return p.n

    def DefineStartLocation(self, n, x, y):
        self.conv[("start", n)] = (x, y)

    def GetStartLocationX(self, n):
        return float(self.conv.get(("start", n), (0, 0))[0])

    def GetStartLocationY(self, n):
        return float(self.conv.get(("start", n), (0, 0))[1])

    def GetStartLocationLoc(self, n):
        return self.Location(*self.conv.get(("start", n), (0, 0)))

    def RemovePlayer(self, p, result):
        if p is self.me():
            self.over = {"PLAYER_GAME_RESULT_VICTORY": "victory", "PLAYER_GAME_RESULT_DEFEAT": "defeat"}.get(
                self._const(result, "PLAYER_GAME_RESULT_"), "ended")

    def EndGame(self, *a):
        self.over = self.over or "ended"

    def ChangeLevel(self, name, *a):
        self.next_map = name
        self.over = f"next {name}"

    # forces
    def CreateForce(self):
        return Obj("force", m=[])

    def ForceAddPlayer(self, f, p):
        if p not in f.m:
            f.m.append(p)

    def ForceRemovePlayer(self, f, p):
        if p in f.m:
            f.m.remove(p)

    def ForceClear(self, f):
        f.m.clear()

    def IsPlayerInForce(self, p, f):
        return f is not None and p in f.m

    def _players(self, f, filt, test=lambda p: True):
        keep = dict(self.enum)
        for p in self.players[:24]:
            if p.ctrl and test(p):
                self.enum["fplayer"] = p
                if filt is None or self.call(filt.fn):
                    self.ForceAddPlayer(f, p)
        self.enum = keep

    def ForceEnumPlayers(self, f, filt):
        self._players(f, filt)

    def ForceEnumAllies(self, f, p, filt):
        self._players(f, filt, lambda q: self.allied(p, q))

    def ForceEnumEnemies(self, f, p, filt):
        self._players(f, filt, lambda q: not self.allied(p, q))

    def ForForce(self, f, fn):
        keep = dict(self.enum)
        for p in list(f.m) if f else ():
            self.enum["player"] = p
            self.call(fn)
        self.enum = keep

    def GetEnumPlayer(self):
        return self.enum.get("player")

    def GetFilterPlayer(self):
        return self.enum.get("fplayer")

    # ------------------------------------------------------------------ natives: places
    def Rect(self, a, b, c, d):
        return Obj("rect", x0=min(a, c), y0=min(b, d), x1=max(a, c), y1=max(b, d))

    def RectFromLoc(self, a, b):
        return self.Rect(a.x, a.y, b.x, b.y)

    def SetRect(self, r, a, b, c, d):
        r.x0, r.y0, r.x1, r.y1 = a, b, c, d

    def MoveRectTo(self, r, x, y):
        w, h = (r.x1 - r.x0) / 2, (r.y1 - r.y0) / 2
        r.x0, r.x1, r.y0, r.y1 = x - w, x + w, y - h, y + h

    def MoveRectToLoc(self, r, p):
        self.MoveRectTo(r, p.x, p.y)

    def GetRectCenterX(self, r):
        return (r.x0 + r.x1) / 2

    def GetRectCenterY(self, r):
        return (r.y0 + r.y1) / 2

    def GetRectMinX(self, r):
        return r.x0

    def GetRectMinY(self, r):
        return r.y0

    def GetRectMaxX(self, r):
        return r.x1

    def GetRectMaxY(self, r):
        return r.y1

    def GetWorldBounds(self):
        return self.Rect(-30000.0, -30000.0, 30000.0, 30000.0)

    def CreateRegion(self):
        return Obj("region", rects=[])

    def RegionAddRect(self, r, rect):
        if rect:
            r.rects.append(rect)

    def IsUnitInRegion(self, r, u):
        return bool(u) and any(q.x0 <= u.x <= q.x1 and q.y0 <= u.y <= q.y1 for q in r.rects)

    def IsPointInRegion(self, r, x, y):
        return any(q.x0 <= x <= q.x1 and q.y0 <= y <= q.y1 for q in r.rects)

    def Location(self, x, y):
        return Obj("loc", x=float(x), y=float(y))

    def GetLocationX(self, p):
        return p.x if p else 0.0

    def GetLocationY(self, p):
        return p.y if p else 0.0

    def GetCameraTargetPositionX(self):
        return self.camera[0]

    def GetCameraTargetPositionY(self):
        return self.camera[1]

    def GetCameraTargetPositionLoc(self):
        return self.Location(*self.camera)

    GetCameraEyePositionLoc = GetCameraTargetPositionLoc

    def CameraSetupGetDestPositionLoc(self, c):
        return self.Location(0, 0)

    # ------------------------------------------------------------------ natives: units
    def CreateUnit(self, p, t, x, y, face):
        if p is None or not t:
            return None
        u = Unit(self, p, t, x, y)
        self.units.append(u)
        self.entered(u)
        return u

    def BlzCreateUnitWithSkin(self, p, t, x, y, face, skin):
        return self.CreateUnit(p, t, x, y, face)

    def CreateUnitAtLoc(self, p, t, loc, face):
        return self.CreateUnit(p, t, loc.x, loc.y, face) if loc else None

    def CreateCorpse(self, *a):
        return None

    def CreateBlightedGoldmine(self, p, x, y, f):
        return self.CreateUnit(p, jass.rawcode("ugol"), x, y, f)

    def KillUnit(self, u):
        if u:
            self.die(u)

    def RemoveUnit(self, u):
        if u:
            u.removed = True

    def ShowUnit(self, u, on):
        if u:
            u.hidden = not on

    def IsUnitHidden(self, u):
        return bool(u) and u.hidden

    def PauseUnit(self, u, on):
        if u:
            u.paused = on

    def IsUnitPaused(self, u):
        return bool(u) and u.paused

    def SetUnitInvulnerable(self, u, on):
        if u:
            u.invul = on

    def BlzIsUnitInvulnerable(self, u):
        return bool(u) and u.invul

    def GetUnitX(self, u):
        return u.x if u else 0.0

    def GetUnitY(self, u):
        return u.y if u else 0.0

    def GetUnitLoc(self, u):
        return self.Location(u.x, u.y) if u else self.Location(0, 0)

    def SetUnitX(self, u, x):
        if u:
            self.place(u, x, u.y)

    def SetUnitY(self, u, y):
        if u:
            self.place(u, u.x, y)

    def SetUnitPosition(self, u, x, y):
        if u:
            u.dest = None
            self.place(u, x, y)

    def SetUnitPositionLoc(self, u, p):
        if u and p:
            self.SetUnitPosition(u, p.x, p.y)

    def GetUnitTypeId(self, u):
        return u.t if u and not u.removed else 0

    def GetOwningPlayer(self, u):
        return u.owner if u else None

    def SetUnitOwner(self, u, p, color):
        if u and p and u.owner is not p:
            old, u.owner = u.owner, p
            self.unit_event(u, "EVENT_UNIT_CHANGE_OWNER", unit=u, prev=old)
            self.player_event(p, "EVENT_PLAYER_UNIT_CHANGE_OWNER", unit=u, prev=old)

    def GetWidgetLife(self, w):
        return w.life if w else 0.0

    def SetWidgetLife(self, w, v):
        if isinstance(w, Unit):
            self.SetUnitState(w, self.g("UNIT_STATE_LIFE"), v)
        elif w:
            w.life = v

    def GetWidgetX(self, w):
        return w.x if w else 0.0

    def GetWidgetY(self, w):
        return w.y if w else 0.0

    def GetUnitState(self, u, st):
        if not u or u.removed:
            return 0.0
        return {"UNIT_STATE_LIFE": u.life, "UNIT_STATE_MAX_LIFE": u.maxlife}.get(
            self._const(st, "UNIT_STATE_"), 100.0)

    def SetUnitState(self, u, st, v):
        if u and u.alive and self._const(st, "UNIT_STATE_") == "UNIT_STATE_LIFE":
            if v <= 0.405:
                self.die(u)
            else:
                u.life = min(float(v), u.maxlife)
                self.life_check(u)

    def IsUnitType(self, u, ty):
        if not u:
            return False
        n, t = self._const(ty, "UNIT_TYPE_"), u.tid
        if n == "UNIT_TYPE_DEAD":
            return not u.alive
        if n == "UNIT_TYPE_HERO":
            return t[:1].isupper()
        if n == "UNIT_TYPE_STRUCTURE":
            return self.is_building(t)
        if n == "UNIT_TYPE_FLYING":
            return self.is_air(t)
        if n == "UNIT_TYPE_GROUND":
            return not self.is_air(t)
        if n == "UNIT_TYPE_TOWNHALL":
            return self.base_type(t) in HALLS
        if n == "UNIT_TYPE_PEON":
            return self.base_type(t) in ("hpea", "opeo", "uaco", "ewsp", "ugho")
        return ty in u.types

    def IsUnitIdType(self, t, ty):
        n = self._const(ty, "UNIT_TYPE_")
        return {"UNIT_TYPE_HERO": tid(t)[:1].isupper(), "UNIT_TYPE_STRUCTURE": self.is_building(tid(t))}.get(n, False)

    def UnitAddType(self, u, ty):
        if u:
            u.types.add(ty)
        return True

    def UnitRemoveType(self, u, ty):
        if u:
            u.types.discard(ty)
        return True

    def IsUnitOwnedByPlayer(self, u, p):
        return bool(u) and u.owner is p

    def IsUnitVisible(self, u, p):
        return bool(u)

    def IsUnit(self, a, b):
        return a is b

    def IsUnitInRangeLoc(self, u, p, d):
        return bool(u) and math.hypot(u.x - p.x, u.y - p.y) <= d

    def IsUnitInRange(self, u, o, d):
        return bool(u) and bool(o) and math.hypot(u.x - o.x, u.y - o.y) <= d

    def IsUnitInRangeXY(self, u, x, y, d):
        return bool(u) and math.hypot(u.x - x, u.y - y) <= d

    def GetUnitName(self, u):
        return self.name_of(u) if u else ""

    def GetHeroProperName(self, u):
        return self.hero_name(u) if u else ""

    def GetObjectName(self, t):
        return self.unames.get(tid(t), tid(t))

    def BlzSetUnitName(self, u, n):
        if u:
            u.name = self.s(n)

    def SetUnitFacing(self, u, f):
        if u:
            u.face = f

    def SetUnitFacingTimed(self, u, f, d):
        self.SetUnitFacing(u, f)

    def GetUnitFacing(self, u):
        return float(u.face) if u else 0.0

    def SetUnitUserData(self, u, n):
        if u:
            u.user = n

    def GetUnitUserData(self, u):
        return u.user if u else 0

    def GetHeroLevel(self, u):
        return u.level if u else 0

    GetUnitLevel = GetHeroLevel

    def SetHeroLevel(self, u, n, show):
        while u and u.level < n:
            u.level += 1
            self.player_event(u.owner, "EVENT_PLAYER_HERO_LEVEL", unit=u)

    def GetUnitMoveSpeed(self, u):
        return 270.0

    GetUnitDefaultMoveSpeed = GetUnitMoveSpeed

    def UnitAddAbility(self, u, a):
        if u:
            u.abil[a] = 1
        return True

    def UnitRemoveAbility(self, u, a):
        return bool(u) and u.abil.pop(a, None) is not None

    def GetUnitAbilityLevel(self, u, a):
        return u.abil.get(a, 0) if u else 0

    def SetUnitAbilityLevel(self, u, a, n):
        if u:
            u.abil[a] = n
        return n

    def ReviveHeroLoc(self, u, p, fx):
        return self.ReviveHero(u, p.x, p.y, fx) if p else False

    def ReviveHero(self, u, x, y, fx):
        if not u or u.alive or u.removed:
            return False
        u.life, u.dead_at = u.maxlife, None
        if u not in self.units:
            self.units.append(u)
        self.place(u, x, y)
        return True

    # orders
    def OrderId(self, s):
        return self.orders.setdefault(s, 0xD0000 + len(self.orders) + 1) if s else 0

    def OrderId2String(self, n):
        return next((k for k, v in self.orders.items() if v == n), "")

    UnitId = OrderId
    UnitId2String = OrderId2String
    GO = {"move", "attack", "smart", "patrol", "attackground", "AImove", "unload", "unloadall"}

    def GetUnitCurrentOrder(self, u):
        if u and u.dest is None and u.order and self.OrderId2String(u.order) in self.GO:
            u.order = 0
        return u.order if u else 0

    def _order(self, u, o, dest):
        if not u or not u.alive:
            return False
        u.order = self.OrderId(o) if isinstance(o, str) else o
        o = o if isinstance(o, str) else self.OrderId2String(o)
        if o in self.GO and dest is not None and not self.is_building(u.tid):
            u.dest = dest
        elif o in ("stop", "holdposition"):
            u.dest = None
        return True

    def IssueImmediateOrder(self, u, o):
        return self._order(u, o, None)

    def IssuePointOrder(self, u, o, x, y):
        return self._order(u, o, (float(x), float(y)))

    def IssuePointOrderLoc(self, u, o, p):
        return self._order(u, o, (p.x, p.y)) if p else False

    def IssueTargetOrder(self, u, o, w):
        return self._order(u, o, w)

    IssueImmediateOrderById = IssueImmediateOrder
    IssuePointOrderById = IssuePointOrder
    IssueTargetOrderById = IssueTargetOrder

    def GroupImmediateOrder(self, g, o):
        return all([self._order(u, o, None) for u in list(g.m)]) if g else False

    def GroupPointOrder(self, g, o, x, y):
        return all([self._order(u, o, (float(x), float(y))) for u in list(g.m)]) if g else False

    def GroupPointOrderLoc(self, g, o, p):
        return all([self._order(u, o, (p.x, p.y)) for u in list(g.m)]) if p and g else False

    def GroupTargetOrder(self, g, o, w):
        return all([self._order(u, o, w) for u in list(g.m)]) if g else False

    # groups
    def CreateGroup(self):
        return Obj("group", m=[])

    def GroupAddUnit(self, g, u):
        if g is not None and u and u not in g.m:
            g.m.append(u)
            return True
        return False

    def GroupRemoveUnit(self, g, u):
        if g is not None and u in g.m:
            g.m.remove(u)
            return True
        return False

    def GroupClear(self, g):
        if g is not None:
            g.m.clear()

    def IsUnitInGroup(self, u, g):
        return g is not None and u in g.m and not u.removed

    def FirstOfGroup(self, g):
        if g is None:
            return None
        g.m[:] = [u for u in g.m if not u.removed]
        return g.m[0] if g.m else None

    def ForGroup(self, g, fn):
        if g is None:
            return
        keep = dict(self.enum)
        for u in list(g.m):
            if not u.removed:
                self.enum["unit"] = u
                self.call(fn)
        self.enum = keep

    def GetEnumUnit(self):
        return self.enum.get("unit")

    def GetFilterUnit(self):
        return self.enum.get("filter")

    def _group(self, g, filt, test):
        if g is None:
            return
        g.m.clear()
        for u in list(self.units):
            if not u.removed and test(u) and self.test(filt, u):
                g.m.append(u)

    def GroupEnumUnitsInRect(self, g, r, filt):
        if r:
            self._group(g, filt, lambda u: r.x0 <= u.x <= r.x1 and r.y0 <= u.y <= r.y1)

    def GroupEnumUnitsOfPlayer(self, g, p, filt):
        self._group(g, filt, lambda u: u.owner is p)

    def GroupEnumUnitsOfType(self, g, name, filt):
        self._group(g, filt, lambda u: True)

    def GroupEnumUnitsInRange(self, g, x, y, d, filt):
        self._group(g, filt, lambda u: math.hypot(u.x - x, u.y - y) <= d)

    def GroupEnumUnitsInRangeOfLoc(self, g, p, d, filt):
        self.GroupEnumUnitsInRange(g, p.x, p.y, d, filt)

    def GroupEnumUnitsSelected(self, g, p, filt):
        g.m.clear()

    # ------------------------------------------------------------------ natives: items, destructables
    def CreateItem(self, t, x, y):
        it = Obj("item", t=t, x=float(x), y=float(y), life=75.0, held=None, removed=False, vis=True)
        self.items.append(it)
        return it

    def BlzCreateItemWithSkin(self, t, x, y, skin):
        return self.CreateItem(t, x, y)

    def ChooseRandomItemEx(self, *a):
        return jass.rawcode("hslv")

    def RemoveItem(self, it):
        if it:
            it.removed = True
            if it.held:
                it.held.items = [None if x is it else x for x in it.held.items]

    def GetItemTypeId(self, it):
        return it.t if it else 0

    def GetItemX(self, it):
        return (it.held or it).x if it else 0.0

    def GetItemY(self, it):
        return (it.held or it).y if it else 0.0

    def SetItemPosition(self, it, x, y):
        if it:
            if it.held:
                it.held.items = [None if i is it else i for i in it.held.items]
                it.held = None
            it.x, it.y = float(x), float(y)

    def SetItemVisible(self, it, on):
        if it:
            it.vis = on

    def IsItemVisible(self, it):
        return bool(it) and it.vis

    def IsItemOwned(self, it):
        return bool(it) and it.held is not None

    def UnitAddItem(self, u, it):
        if u and it:
            self.pick_up(u, it)
            return True
        return False

    def UnitAddItemToSlotById(self, u, t, slot):
        if u:
            self.pick_up(u, self.CreateItem(t, u.x, u.y))
        return bool(u)

    def UnitRemoveItem(self, u, it):
        if u and it and it in u.items:
            u.items[u.items.index(it)] = None
            it.held, it.x, it.y = None, u.x, u.y
            self.both(u, "DROP_ITEM", unit=u, item=it)

    def UnitRemoveItemFromSlot(self, u, i):
        it = self.UnitItemInSlot(u, i)
        self.UnitRemoveItem(u, it)
        return it

    def UnitHasItem(self, u, it):
        return bool(u) and it is not None and it in u.items

    def UnitItemInSlot(self, u, i):
        return u.items[i] if u and 0 <= i < 6 else None

    def UnitInventorySize(self, u):
        return 6 if u and u.tid[:1].isupper() else 0

    def EnumItemsInRect(self, r, filt, fn):
        keep = dict(self.enum)
        for it in list(self.items):
            if not it.removed and not it.held and r.x0 <= it.x <= r.x1 and r.y0 <= it.y <= r.y1:
                self.enum["item"] = it
                self.call(fn)
        self.enum = keep

    def GetEnumItem(self):
        return self.enum.get("item")

    def CreateDestructable(self, t, x, y, *a):
        d = Obj("dest", t=t, x=float(x), y=float(y), life=100.0, maxlife=100.0, inv=False, removed=False)
        self.dests.append(d)
        return d

    BlzCreateDestructableWithSkin = BlzCreateDestructableWithSkinPitchRoll = CreateDestructable
    BlzCreateDestructableWithSkinPitchRollColor = CreateDestructable
    BlzCreateDestructableZWithSkinPitchRoll = BlzCreateDestructableZWithSkinPitchRollColor = CreateDestructable

    def CreateDeadDestructable(self, t, x, y, *a):
        d = self.CreateDestructable(t, x, y)
        d.life = 0.0
        return d

    BlzCreateDeadDestructableWithSkinPitchRoll = BlzCreateDeadDestructableWithSkinPitchRollColor = \
        BlzCreateDeadDestructableZWithSkinPitchRoll = CreateDeadDestructable

    def KillDestructable(self, d):
        if d:
            self.break_(d)

    def RemoveDestructable(self, d):
        if d:
            d.removed, d.life = True, 0.0

    def DestructableRestoreLife(self, d, v, birth):
        if d:
            d.life = v

    def GetDestructableLife(self, d):
        return d.life if d else 0.0

    def SetDestructableLife(self, d, v):
        if d and v <= 0:
            self.break_(d)
        elif d:
            d.life = v

    def GetDestructableMaxLife(self, d):
        return d.maxlife if d else 0.0

    def SetDestructableInvulnerable(self, d, on):
        if d:
            d.inv = on

    def GetDestructableTypeId(self, d):
        return d.t if d else 0

    def GetDestructableX(self, d):
        return d.x if d else 0.0

    def GetDestructableY(self, d):
        return d.y if d else 0.0

    def EnumDestructablesInRect(self, r, filt, fn):
        keep = dict(self.enum)
        for d in list(self.dests):
            if not d.removed and r.x0 <= d.x <= r.x1 and r.y0 <= d.y <= r.y1:
                self.enum["dest"] = d
                if filt is None or self.call(filt.fn):
                    self.call(fn)
        self.enum = keep

    def GetEnumDestructable(self):
        return self.enum.get("dest")

    GetFilterDestructable = GetEnumDestructable

    # ------------------------------------------------------------------ natives: triggers
    def CreateTrigger(self):
        return Obj("trigger", on=True, dead=False, conds=[], acts=[])

    def DestroyTrigger(self, t):
        if t:
            t.dead = True

    def EnableTrigger(self, t):
        if t:
            t.on = True

    def DisableTrigger(self, t):
        if t:
            t.on = False

    def IsTriggerEnabled(self, t):
        return bool(t) and t.on

    def TriggerAddAction(self, t, fn):
        t.acts.append(fn)

    def TriggerAddCondition(self, t, c):
        t.conds.append(c)

    def Condition(self, fn):
        return Obj("cond", fn=fn)

    Filter = Condition

    def _b(self, c):
        return c is None or bool(self.call(c.fn))

    def And(self, a, b):
        return Obj("cond", fn=lambda: self._b(a) and self._b(b))

    def Or(self, a, b):
        return Obj("cond", fn=lambda: self._b(a) or self._b(b))

    def Not(self, a):
        return Obj("cond", fn=lambda: not self._b(a))

    def TriggerEvaluate(self, t):
        return bool(t) and self.cond(t, dict(self.cur, trig=t))

    def TriggerExecute(self, t):
        if t and not t.dead:
            self.act(t, dict(self.cur, trig=t))

    def TriggerExecuteWait(self, t):
        for a in list(t.acts):
            r = a()
            if hasattr(r, "send"):
                yield from r

    def TriggerSleepAction(self, sec):
        yield max(sec, 0.1)

    def TriggerWaitForSound(self, snd, off):
        yield max(0.1, self.GetSoundDuration(snd) / 1000 - off)

    def ExecuteFunc(self, name):
        f = self.ns.get("J" + name)
        if f:
            self.call(f)

    def GetTriggeringTrigger(self):
        return self.cur.get("trig")

    def TriggerRegisterUnitEvent(self, t, u, ev):
        if u:
            self.unit_trigs.setdefault(u, []).append((ev, t, None))

    def TriggerRegisterFilterUnitEvent(self, t, u, ev, filt):
        if u:
            self.unit_trigs.setdefault(u, []).append((ev, t, filt))

    def TriggerRegisterDeathEvent(self, t, w):
        if w:
            self.unit_trigs.setdefault(w, []).append(("death", t, None))

    def TriggerRegisterPlayerUnitEvent(self, t, p, ev, filt):
        self.player_trigs.setdefault((p.n, ev), []).append((t, filt))

    def TriggerRegisterPlayerEvent(self, t, p, ev):
        self.player_trigs.setdefault((p.n, ev), []).append((t, None))

    def TriggerRegisterPlayerStateEvent(self, t, p, st, op, lim):
        self.state_trigs.append((t, p, st, op, lim))

    def _region(self, t, r, filt, enter):
        self.region_trigs.append((r, t, filt, enter))
        for u in self.units:
            if any(q.x0 <= u.x <= q.x1 and q.y0 <= u.y <= q.y1 for q in r.rects):
                u.inside.add(len(self.region_trigs) - 1)

    def TriggerRegisterEnterRegion(self, t, r, filt):
        self._region(t, r, filt, True)

    def TriggerRegisterLeaveRegion(self, t, r, filt):
        self._region(t, r, filt, False)

    def TriggerRegisterUnitInRange(self, t, u, d, filt):
        if u:
            self.range_trigs.append((u, d, t, filt))

    def TriggerRegisterTimerEvent(self, t, sec, periodic):
        def go():
            if t.dead:
                return
            self.fire(t)
            if periodic:
                self.at(max(sec, 0.02), go)
        self.at(sec, go)

    def TriggerRegisterTimerExpireEvent(self, t, timer):
        self.timer_trigs.setdefault(timer, []).append(t)

    def TriggerRegisterGameStateEvent(self, t, st, op, lim):
        self.tod_trigs.append((t, op, lim))

    def TriggerRegisterVariableEvent(self, t, name, op, lim):
        self.var_trigs.append([t, name, op, lim, self.ns.get("J" + name)])

    def TriggerRegisterUnitStateEvent(self, t, u, st, op, lim):
        if u and self._const(st, "UNIT_STATE_") == "UNIT_STATE_LIFE":
            self.life_trigs.append([u, op, lim, t, False])

    GetTriggerUnit = GetEnteringUnit = GetLeavingUnit = GetChangingUnit = GetConstructingStructure = _resp("unit")
    GetConstructedStructure = GetCancelledStructure = GetManipulatingUnit = GetOrderedUnit = _resp("unit")
    GetLevelingUnit = GetLearningUnit = GetRevivingUnit = GetResearchingUnit = GetLoadedUnit = _resp("unit")
    GetTrainedUnit = GetSoldUnit = GetSummonedUnit = _resp("made", "unit")
    GetBuyingUnit = GetSummoningUnit = _resp("buyer", "unit")
    GetSellingUnit = GetTransportUnit = _resp("seller")
    GetDyingUnit = _resp("dying")
    GetKillingUnit = _resp("killer")
    GetAttacker = _resp("attacker")
    GetRescuer = _resp("rescuer")
    GetEventDamageSource = _resp("source")
    GetManipulatedItem = GetSoldItem = _resp("item")
    GetTriggerDestructable = _resp("dest")
    GetTriggerWidget = _resp("widget", "unit")
    GetChangingUnitPrevOwner = _resp("prev")
    GetOrderTargetUnit = GetEventTargetUnit = GetSpellTargetUnit = _resp("target")
    GetExpiredTimer = _resp("timer")

    def GetTriggerPlayer(self):
        u = self.cur.get("unit")
        return self.cur.get("player") or (u.owner if u else self.me())

    def GetEventDamage(self):
        return float(self.cur.get("damage", 0.0))

    def GetSpellAbilityId(self):
        return self.cur.get("spell", 0)

    def GetTrainedUnitType(self):
        u = self.cur.get("made")
        return u.t if u else 0

    def GetIssuedOrderId(self):
        return self.cur.get("order", 0)

    # ------------------------------------------------------------------ natives: timers
    def CreateTimer(self):
        return Obj("timer", end=None, left=0.0, gen=0, every=0.0, fn=None, per=False)

    def TimerStart(self, t, sec, periodic, fn):
        if t is None:
            return
        t.gen += 1
        t.end, t.every, t.fn, t.per = self.now + sec, sec, fn, periodic
        self._timer(t, t.gen, sec)

    def _timer(self, t, gen, sec):
        def go():
            if t.gen != gen:
                return
            t.end = None
            if t.per:
                t.end = self.now + t.every
                self._timer(t, gen, max(t.every, 0.02))
            if t.fn:
                self.call(t.fn, {"timer": t})
            for trig in list(self.timer_trigs.get(t, ())):
                self.fire(trig, timer=t)
        self.at(sec, go)

    def PauseTimer(self, t):
        if t and t.end is not None:
            t.left, t.end = max(t.end - self.now, 0.0), None
            t.gen += 1

    def ResumeTimer(self, t):
        if t and t.end is None and t.left > 0:
            t.gen += 1
            t.end = self.now + t.left
            self._timer(t, t.gen, t.left)

    def DestroyTimer(self, t):
        if t:
            t.gen += 1
            t.end = None

    def TimerGetRemaining(self, t):
        return max(0.0, t.end - self.now) if t and t.end is not None else (t.left if t else 0.0)

    def TimerGetTimeout(self, t):
        return float(t.every)

    def TimerGetElapsed(self, t):
        return max(0.0, t.every - self.TimerGetRemaining(t))

    # ------------------------------------------------------------------ natives: quests and texts
    def CreateQuest(self):
        q = Obj("quest", title="", desc="", req=True, disc=False, done=False, fail=False, on=True, items=[], gone=False)
        self.quests.append(q)
        return q

    def DestroyQuest(self, q):
        if q:
            q.gone = True

    def _flag(self, q, attr, on, names, it=None):
        o = it or q
        if o and getattr(o, attr) != on:
            setattr(o, attr, on)
            self.changes.append((self.now, names[0] if on else names[1], q, it, self.reason))

    def QuestSetTitle(self, q, t):
        q.title = self.s(t)

    def QuestSetDescription(self, q, t):
        q.desc = self.s(t)

    def QuestSetRequired(self, q, on):
        q.req = on

    def QuestSetEnabled(self, q, on):
        if q:
            q.on = on

    def QuestSetDiscovered(self, q, on):
        self._flag(q, "disc", on, ("disc", "undisc"))

    def QuestSetCompleted(self, q, on):
        self._flag(q, "done", on, ("done", "undone"))

    def QuestSetFailed(self, q, on):
        self._flag(q, "fail", on, ("fail", "unfail"))

    def IsQuestDiscovered(self, q):
        return bool(q) and q.disc

    def IsQuestCompleted(self, q):
        return bool(q) and q.done

    def IsQuestFailed(self, q):
        return bool(q) and q.fail

    def IsQuestRequired(self, q):
        return bool(q) and q.req

    def IsQuestEnabled(self, q):
        return bool(q) and q.on

    def QuestCreateItem(self, q):
        if not q:
            return None
        it = Obj("questitem", q=q, text="", done=False)
        q.items.append(it)
        return it

    def QuestItemSetDescription(self, it, t):
        if it:
            it.text = self.s(t)

    def QuestItemSetCompleted(self, it, on):
        if it:
            self._flag(it.q, "done", on, ("idone", "iundone"), it)

    def IsQuestItemCompleted(self, it):
        return bool(it) and it.done

    def DisplayTimedTextToPlayer(self, p, x, y, sec, text):
        t = self.s(text)
        if t.strip():
            self.texts.append((self.now, t))

    def DisplayTextToPlayer(self, p, x, y, text):
        self.DisplayTimedTextToPlayer(p, x, y, 10, text)

    def SetCinematicScene(self, unit, color, who, text, sec, voice):
        if text:
            self.scenes.append((self.now, self.s(who), self.s(text)))

    def GetLocalizedString(self, t):
        return self.s(t)

    def PingMinimap(self, x, y, sec):
        self.pings.append((self.now, x, y))

    def PingMinimapEx(self, x, y, *a):
        self.pings.append((self.now, x, y))

    def ShowInterface(self, on, fade):
        self.ui = on

    # ------------------------------------------------------------------ natives: sounds
    def CreateSound(self, *a):
        return Obj("sound", ms=2000, who="", text="")

    CreateSoundFromLabel = CreateMIDISound = CreateSound

    def SetSoundDuration(self, s, ms):
        if s:
            s.ms = ms

    def GetSoundDuration(self, s):
        return s.ms if s else 0

    def SetDialogueSpeakerNameKey(self, s, t):
        if s:
            s.who = t
        return True

    def SetDialogueTextKey(self, s, t):
        if s:
            s.text = t
        return True

    def GetDialogueSpeakerNameKey(self, s):
        return s.who if s else ""

    def GetDialogueTextKey(self, s):
        return s.text if s else ""

    # ------------------------------------------------------------------ natives: the rest
    def I2S(self, n):
        return str(int(n or 0))

    def R2S(self, n):
        return f"{n or 0:.3f}"

    def I2R(self, n):
        return float(n or 0)

    def R2I(self, n):
        return int(n or 0)

    def MathRound(self, n):
        return int(math.floor((n or 0) + 0.5))

    def Sin(self, a):
        return math.sin(a)

    def Cos(self, a):
        return math.cos(a)

    def Atan2(self, a, b):
        return math.atan2(a, b)

    def SquareRoot(self, a):
        return math.sqrt(max(a, 0.0))

    def Pow(self, a, b):
        return math.pow(a, b)

    def GetRandomInt(self, a, b):
        return self.rnd.randint(min(a, b), max(a, b))

    def GetRandomReal(self, a, b):
        return self.rnd.uniform(a, b)

    def GetFloatGameState(self, st):
        return self.tod

    def SetFloatGameState(self, st, v):
        self.tod = float(v)

    def SuspendTimeOfDay(self, on):
        self.tod_stop = on

    def GetGameDifficulty(self):
        return self.g("MAP_DIFFICULTY_NORMAL")

    GetDefaultDifficulty = GetGameDifficulty

    def GetGameSpeed(self):
        return self.g("MAP_SPEED_FASTEST")

    def _store(self, c, m, k, v):
        self.cached[(m, k, type(v).__name__)] = v

    StoreInteger = StoreReal = StoreBoolean = _store

    def StoreString(self, c, m, k, v):
        self._store(c, m, k, v or "")
        return True

    def StoreUnit(self, c, m, k, u):
        if u:
            self.cached[(m, k, "unit")] = (u.t, u.level, [i.t if i else 0 for i in u.items], u.name)
        return True

    def GetStoredInteger(self, c, m, k):
        return self.cached.get((m, k, "int"), 0)

    def GetStoredReal(self, c, m, k):
        return self.cached.get((m, k, "float"), 0.0)

    def GetStoredBoolean(self, c, m, k):
        return self.cached.get((m, k, "bool"), False)

    def GetStoredString(self, c, m, k):
        return self.cached.get((m, k, "str"), "")

    def HaveStoredInteger(self, c, m, k):
        return (m, k, "int") in self.cached

    def HaveStoredReal(self, c, m, k):
        return (m, k, "float") in self.cached

    def HaveStoredBoolean(self, c, m, k):
        return (m, k, "bool") in self.cached

    def HaveStoredString(self, c, m, k):
        return (m, k, "str") in self.cached

    def HaveStoredUnit(self, c, m, k):
        return (m, k, "unit") in self.cached

    def RestoreUnit(self, c, m, k, p, x, y, face):
        v = self.cached.get((m, k, "unit"))
        if not v:
            return None
        u = self.CreateUnit(p, v[0], x, y, face)
        u.level, u.name = v[1], v[3]
        for t in v[2]:
            if t:
                self.UnitAddItemToSlotById(u, t, 0)
        return u
