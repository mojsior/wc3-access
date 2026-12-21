"""Every command card button, from Warcraft III's own data in the install: where it sits on
the card, its hotkey, its name, its description and what it costs. With it the Enter menus
name each button the moment they open (online too), without waiting for the game's tooltips.

What a unit has comes from the same files: a worker's build list (Builds=), a building's
units, research and next tier (Trains=, Researches=, Upgrade=), a shop's goods (Sellitems=,
Sellunits=, Makeitems=), a unit's abilities (abilList, heroAbilList) and the commands every
unit shares (CmdMove, CmdStop, ...). The install keeps several versions of each file (melee
and custom, old and new): their lists are joined, and a button is matched by its cell and the
hotkey letter the game draws on it, so the version the game uses is always among them.

Built once from the install (a few seconds), then cached until the game is patched.
"""
import json
import re

import paths
from log import log

CACHE = "buttons.json"
VERSION = 2

LISTS = {"builds": "builds", "trains": "trains", "researches": "researches", "upgrade": "upgrade",
         "sellitems": "sell", "sellunits": "sell", "makeitems": "sell"}
# Tooltip fields, by the card that shows them: the button itself, a hero's learn card, the
# button after a toggle (Return Resources, Stand Down).
VARIANTS = (("", "buttonpos", "hotkey", "tip", "ubertip"),
            ("r", "researchbuttonpos", "researchhotkey", "researchtip", "researchubertip"),
            ("u", "unbuttonpos", "unhotkey", "untip", "unubertip"))
SECTION = re.compile(r"^\[(\w+)\]\s*$(.*?)(?=^\[|\Z)", re.M | re.S)
COLOUR = re.compile(r"\|c[0-9a-fA-F]{8}|\|r", re.I)
FIELD = re.compile(r"<(\w{4}),(\w+)(,%)?>")


def _values(v):
    """A field's values, one per level: quoted ones may hold commas; unquoted ones are split
    only where no space follows the comma (a description's "Raiders, Kodo Beasts" stays)."""
    v = v.strip()
    if v.startswith('"'):
        return [m.group(1) if m.group(1) is not None else m.group(2).strip()
                for m in re.finditer(r'"([^"]*)"|([^,"]+)', v) if (m.group(1) or (m.group(2) or "").strip())]
    return [x.strip() for x in re.split(r",(?=\S)", v) if x.strip()]


def _pos(v):
    try:
        x, y = (int(float(p)) for p in v.split(",")[:2])
    except ValueError:
        return None
    return [x, y] if 0 <= x < 4 and 0 <= y < 3 else None


def _hotkey(v):
    v = (_values(v) or [""])[0].strip()
    if v in ("512", "27"):
        return "ESC"
    return v[:1].upper() if v and not v.isdigit() else ""


def plain(t):
    """A tooltip text as said: no colours, |n as a new line."""
    return COLOUR.sub("", t).replace("|N", "|n")


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) else round(f, 2)


def _slk_rows(text):
    """An SLK table as {first column's value: {column: value}}."""
    cells, y = {}, 0
    for line in text.splitlines():
        if not line.startswith("C;"):
            continue
        x, k = None, None
        for part in line.split(";")[1:]:
            if part[:1] == "X":
                x = int(part[1:])
            elif part[:1] == "Y":
                y = int(part[1:])
            elif part[:1] == "K":
                k = part[1:].strip('"')
        if x is not None and k is not None:
            cells.setdefault(y, {})[x] = k
    head = cells.pop(1, {})
    out = {}
    for _, row in sorted(cells.items()):
        if 1 in row:
            out[row[1]] = {head.get(x, x): v for x, v in row.items()}
    return out


def build(casc):
    """The button data from the install (see the module's note)."""
    inis, slks = [], []
    for archive, offset, length in casc.entries():
        try:
            h = casc.head(archive, offset, length)
        except Exception:
            continue
        kind = "slk" if h[:4] == b"ID;P" else "ini" if (h[:1] == b"[" or h[:3] == b"\xef\xbb\xbf"
                                                        or h[:2] == b"//") else ""
        if not kind:
            continue
        try:
            raw = casc.read(archive, offset, length)
        except Exception:
            continue
        if kind == "slk":
            d = raw.decode("latin1")
            if any(f'"{c}"' in d[:6000] for c in ("goldcost", "goldbase", "abilList", "DataA1", "Cost1")):
                slks.append(d)
        else:
            d = raw.decode("utf-8", "replace")
            low = d.lower()
            if any(k in low for k in ("buttonpos=", "tip=", "builds=", "trains=", "hotkey=")):
                inis.append(d)
    # Smaller files first: where versions differ, the biggest (the full current one) wins.
    rows = {}
    for d in sorted(slks, key=len):
        for k, row in _slk_rows(d).items():
            rows.setdefault(k, {}).update(row)
    obj = {}
    for d in sorted(inis, key=len):
        for oid, body in SECTION.findall(d):
            f, alt = {}, {}
            for line in body.splitlines():
                k, sep, v = line.partition("=")
                if not sep or k.lstrip().startswith("//"):
                    continue
                k = k.strip().lower()
                if ":" in k:
                    # A version's own value (Buttonpos:melee,V1): its place and hotkey count
                    # as well; its texts only where the plain field is missing.
                    alt.setdefault(k.split(":")[0], []).append(v.strip())
                else:
                    f[k] = v.strip()
            for k, vs in alt.items():
                f.setdefault(k, vs[-1])
            if not f:
                continue
            o = obj.get(oid)
            for pre, kpos, khk, ktip, kub in VARIANTS:
                ps = [p for p in (_pos(v) for v in [f.get(kpos, "")] + alt.get(kpos, [])) if p]
                hks = [h for h in (_hotkey(v) for v in [f.get(khk, "")] + alt.get(khk, [])) if h]
                if ps or hks or ktip in f:
                    o = o or obj.setdefault(oid, {})
                for p in ps:
                    if p not in o.setdefault(pre + "pos", []):
                        o[pre + "pos"].append(p)
                for hk in hks:
                    if hk not in o.setdefault(pre + "hks", []):
                        o[pre + "hks"].append(hk)
                if ktip in f:
                    rec = {"hk": _hotkey(f.get(khk, "")), "tip": [plain(t) for t in _values(f[ktip])]}
                    if kub in f:
                        rec["ub"] = [plain(t) for t in _values(f[kub])]
                    if len(rec["tip"]) == 1 and len(rec.get("ub", [])) > 1:
                        # Levels written "Research A, Research Improved A": split like the
                        # descriptions are.
                        parts = re.split(r",\s+(?=[A-Z])", rec["tip"][0])
                        if len(parts) == len(rec["ub"]):
                            rec["tip"] = parts
                    strs = o.setdefault(pre + "str", [])
                    if rec not in strs:
                        strs.append(rec)
            for k, name in LISTS.items():
                if k in f:
                    o = o or obj.setdefault(oid, {})
                    lst = o.setdefault(name, [])
                    for v in _values(f[k]):
                        if re.fullmatch(r"\w{4}", v) and v not in lst:
                            lst.append(v)
            if "name" in f:
                o = o or obj.setdefault(oid, {})
                o["name"] = plain(_values(f["name"])[0] if f["name"].startswith('"') else f["name"])
    # What each unit can do, and what each thing costs.
    for oid, row in rows.items():
        for col, name in (("abilList", "abils"), ("heroAbilList", "heroabils")):
            v = row.get(col, "")
            if v and v != "_":
                o = obj.setdefault(oid, {})
                lst = o.setdefault(name, [])
                for a in v.split(","):
                    a = a.strip()
                    if re.fullmatch(r"\w{4}", a) and a not in lst:
                        lst.append(a)
        cost = None
        if "goldcost" in row:          # units, buildings, items
            cost = [_num(row.get("goldcost")) or 0, _num(row.get("lumbercost")) or 0,
                    _num(row.get("fused")) or 0]
        elif "goldbase" in row:        # upgrades: base, more each level
            cost = [_num(row.get("goldbase")) or 0, _num(row.get("lumberbase")) or 0, 0,
                    _num(row.get("goldmod")) or 0, _num(row.get("lumbermod")) or 0]
        elif "Cost1" in row:           # abilities: mana
            cost = [_num(row.get("Cost1")) or 0]
        if cost is not None and oid in obj:
            obj[oid]["cost"] = cost
        # A unit's level (UnitBalance): a creep camp's level is its creeps' levels added up.
        if "goldcost" in row and "level" in row:
            lvl = _num(row.get("level"))
            if isinstance(lvl, (int, float)) and lvl > 0:
                obj.setdefault(oid, {})["lvl"] = int(lvl)

    def field(m):
        """<AHbz,DataA1> in a description: that value from the game's tables."""
        row = rows.get(m.group(1)) or {}
        v = _num(row.get(m.group(2)))
        if v is None:
            return ""
        if m.group(3):
            v = _num(v * 100)
        return str(v)

    for o in obj.values():
        for pre in ("", "r", "u"):
            for rec in o.get(pre + "str", []):
                rec["tip"] = [FIELD.sub(field, t) for t in rec["tip"]]
                if "ub" in rec:
                    rec["ub"] = [FIELD.sub(field, t) for t in rec["ub"]]
    # Only what can be a button or holds a list of them.
    keep = {k: v for k, v in obj.items()
            if any(x in v for x in ("pos", "rpos", "upos", "str", "builds", "trains", "researches",
                                    "upgrade", "sell", "abils", "heroabils", "lvl"))}
    return keep


def load(game, casc_class):
    """The button data, from the cache or built now (and cached)."""
    c = casc_class(game)
    stamp = c.stamp()
    path = paths.data(CACHE)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("version") == VERSION and cached.get("stamp") == stamp and cached.get("obj"):
            return cached["obj"]
    except (OSError, ValueError):
        pass
    import time
    t0 = time.time()
    obj = build(c)
    log(f"BUTTONS {len(obj)} things from the game's data, {time.time() - t0:.1f} s")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "stamp": stamp, "obj": obj}, f)
    except OSError as e:
        log(f"BUTTONS cache not written: {e!r}")
    return obj


# ------------------------------------------------------------ naming a card's buttons
LEVEL = re.compile(r"\s*-?\s*\[Level (?:\d+|%d)\]\.?")


class Book:
    """Looks up the buttons a unit type has (obj: what load() returns)."""

    def __init__(self, obj):
        self.obj = obj or {}
        self.by_name = {}
        for oid, o in self.obj.items():
            if "name" in o and len(oid) == 4:
                self.by_name.setdefault(o["name"], []).append(oid)
        self.commands = [k for k in self.obj if k.startswith("Cmd")]

    def level(self, tid):
        """A unit type's level (tid as in memory, b"ngnb"), or 0 when the data has none."""
        o = self.obj.get(tid.decode("latin1") if isinstance(tid, bytes) else tid) or {}
        return o.get("lvl", 0)

    def tid_for(self, name):
        """The type id of a unit by its name, when only one type has it."""
        ids = self.by_name.get(name) or []
        return ids[0] if len(ids) == 1 else None

    def candidates(self, tid, card):
        """[(object id, variant)] that can be on this unit's card, most likely first.
        card: "build" (the build list), "learn" (a hero's skills to learn), "" (the main card
        or another sub-card)."""
        o = self.obj.get(tid) or {}
        cancel = [("CmdCancel", ""), ("CmdCancelBuild", ""), ("CmdCancelTrain", "")]
        if card == "build":
            return [(b, "") for b in o.get("builds", [])] + cancel
        if card == "learn":
            return [(a, "r") for a in o.get("heroabils", [])] + cancel
        out = []
        for k in ("trains", "researches", "upgrade"):
            out += [(x, "") for x in o.get(k, [])]
        # A shop's goods have no place of their own (the game fills the card in order):
        # matched by hotkey letter alone.
        out += [(x, "s") for x in o.get("sell", [])]
        for a in o.get("abils", []) + o.get("heroabils", []):
            out += [(a, ""), (a, "u")]
        out += [(c, "") for c in self.commands] + [("Anei", "")]   # Select User (shops)
        if o.get("builds"):
            out += [(c, "") for c in self.commands if c.startswith("CmdBuild")]
        return out

    def entry(self, cand, cell, letter, level=0):
        """(cell, title, hotkey, lines) for this candidate on that cell with that letter, or
        None when it does not sit there."""
        oid, pre = cand
        o = self.obj.get(oid)
        if pre == "s":
            pre = ""
            if not o:
                return None
        elif not o or list(cell) not in o.get(pre + "pos", []):
            return None
        strs = o.get(pre + "str") or o.get("str") or []
        if not strs:
            return None
        rec = next((s for s in strs if s["hk"] == letter), None)
        if rec is None:
            if letter not in o.get(pre + "hks", []):
                return None
            rec = strs[-1]           # its hotkey is in another file than its name
        return self._make(oid, o, pre, rec, cell, letter, level)

    def _make(self, oid, o, pre, rec, cell, letter, level=0):
        tips = rec["tip"] or [""]
        title = tips[min(level, len(tips) - 1)]
        title = LEVEL.sub("", title).strip() if pre == "r" or len(tips) > 1 and oid[:1] == "A" else title.strip()
        lines = []
        cost = o.get("cost")
        if cost and pre != "r":
            if len(cost) == 1:
                if cost[0]:
                    lines.append(str(cost[0]))
            else:
                g, l, food = cost[0], cost[1], cost[2]
                if len(cost) == 5:
                    g, l = g + cost[3] * level, l + cost[4] * level
                lines += [str(n) for n in (g, l, food) if n]
        ubs = rec.get("ub") or []
        if ubs:
            ub = ubs[min(level, len(ubs) - 1)]
            # Each line said as a sentence: the menu puts ". " between them.
            lines += [x.strip().rstrip(".") for x in ub.split("|n") if x.strip().rstrip(".")]
        return (tuple(cell), title, letter if letter != "ESC" else "Esc", lines)

    def titles(self, oid):
        """Every name this button can have (each level, learn, toggled), as compared."""
        o = self.obj.get(oid) or {}
        return {LEVEL.sub("", t).strip().lower() for k in ("str", "rstr", "ustr")
                for r in o.get(k, []) for t in r["tip"]}

    def name_card(self, tid, card, letters, oids=None):
        """{cell: entry} for the lettered cells this unit's data explains: matched by cell
        and hotkey letter; a cell only one of the unit's buttons can sit on is taken by cell
        alone (other hotkey layouts). oids (a dict) gets the object id behind each cell."""
        cands = self.candidates(tid, card)
        out = {}
        for cell, letter in letters.items():
            e = None
            for cand in cands:
                e = self.entry(cand, cell, letter)
                if e:
                    if oids is not None:
                        oids[tuple(cell)] = cand[0]
                    break
            if e is None:
                # By its letter alone, when only one of the unit's own buttons has it: the
                # game moves a button whose place is taken to a free cell (Demolisher).
                mine = []
                for oid, pre in cands:
                    o = self.obj.get(oid) or {}
                    p = "" if pre == "s" else pre
                    if oid[:3] == "Cmd" or oid == "Anei" or not (o.get(p + "str") or o.get("str")):
                        continue
                    if letter in o.get(p + "hks", []) or any(r["hk"] == letter for r in o.get(p + "str", [])):
                        if oid not in [m[0] for m in mine]:
                            mine.append((oid, p))
                if len(mine) == 1:
                    oid, p = mine[0]
                    o = self.obj[oid]
                    strs = o.get(p + "str") or o.get("str")
                    rec = next((r for r in strs if r["hk"] == letter), strs[-1])
                    e = self._make(oid, o, p, rec, cell, letter)
                    if oids is not None:
                        oids[tuple(cell)] = oid
            if e is None:
                # Only a button whose hotkey the data does not know (else the letter would
                # have matched): another hotkey layout, or a map's own button.
                on = [c for c in cands if list(cell) in (self.obj.get(c[0]) or {}).get(c[1] + "pos", [])
                      and c[0][:3] != "Cmd" and not (self.obj.get(c[0]) or {}).get(c[1] + "hks")]
                if len(on) == 1:
                    oid, pre = on[0]
                    o = self.obj[oid]
                    strs = o.get(pre + "str") or o.get("str") or []
                    if strs:
                        e = self._make(oid, o, pre, strs[-1], cell, letter)
                        if oids is not None:
                            oids[tuple(cell)] = oid
            if e:
                out[tuple(cell)] = e
        return out

    RACE_BUILD = {"h": "CmdBuildHuman", "o": "CmdBuildOrc", "e": "CmdBuildNightElf",
                  "u": "CmdBuildUndead", "n": "CmdBuildNaga"}

    def likely_card(self, tid, building):
        """{cell: entry} of the buttons this unit's main card most likely shows, from the
        data alone: for when the card's hotkey letters are not found yet (the first menu of
        a match). The orders (Move, Stop, Attack...; Set Rally Point for a building that
        trains), what it trains, researches and upgrades to, and its abilities. A guess:
        something researched already still shows until the tooltips are read."""
        o = self.obj.get(tid) or {}
        out = {}

        def put(oid, pre=""):
            x = self.obj.get(oid) or {}
            pos = x.get(pre + "pos") or []
            strs = x.get(pre + "str") or []
            if len(pos) != 1 or not strs:
                return
            cell = tuple(pos[0])
            if cell in out:
                return                    # first come: orders, then units, then abilities
            rec = strs[-1]
            hk = rec["hk"] or (x.get(pre + "hks") or [""])[-1]
            if not hk:
                return                    # a passive's icon (shown once researched): no order
            out[cell] = self._make(oid, x, pre, rec, cell, hk)

        if building:
            if o.get("trains"):
                put("CmdRally")
        else:
            for c in ("CmdMove", "CmdStop", "CmdHoldPos", "CmdAttack", "CmdPatrol"):
                put(c)
            if o.get("builds"):
                put(self.RACE_BUILD.get(tid[:1], "CmdBuild"))
        for k in ("trains", "researches", "upgrade"):
            for x in o.get(k, []):
                put(x)
        for a in o.get("abils", []):
            put(a)
        return out

    def whole_card(self, tid, card):
        """Every button this unit's card holds by its data, for a card the game always shows
        whole (a build list, a building's units, research and next tier): {cell: entry}.
        Cells two of them share are left out (which one shows depends on the version)."""
        o = self.obj.get(tid) or {}
        if card == "build":
            own = [(b, "") for b in o.get("builds", [])]
        elif card == "":
            own = [(x, "") for k in ("trains", "researches", "upgrade") for x in o.get(k, [])]
        else:
            return {}
        cells = {}
        for oid, pre in own:
            o = self.obj.get(oid) or {}
            if len(o.get(pre + "pos", [])) != 1:
                continue                  # its place differs by version: only its letter tells
            for p in o.get(pre + "pos", []):
                cells.setdefault(tuple(p), set()).add(oid)
        out = {}
        for cell, ids in cells.items():
            if len(ids) != 1:
                continue
            oid = next(iter(ids))
            pre = next(p for i, p in own if i == oid)
            o = self.obj[oid]
            strs = o.get(pre + "str") or o.get("str") or []
            if strs:
                rec = strs[-1]
                hk = rec["hk"] or (o.get(pre + "hks") or [""])[-1]
                out[cell] = self._make(oid, o, pre, rec, cell, hk)
        return out
