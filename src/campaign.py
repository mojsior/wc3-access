"""The campaign: quests, objectives and dialogue, from the game's own map files.

Warcraft III keeps its campaign maps in its CASC archive (Data\\data) as MPQ
archives. Each map's script (war3map.j) and string table (war3map.wts) say:
  - its quests: CreateQuestBJ(type, title, description, icon) and
    CreateQuestItemBJ(quest, objective), kept in udg_ variables;
  - what each trigger does to them: QuestSetDiscoveredBJ, QuestSetCompletedBJ,
    QuestSetFailedBJ, QuestItemSetCompletedBJ, QuestItemSetDescriptionBJ, and the
    message it shows: QuestMessageBJ(force, kind, "MAIN QUEST|n Title|n - objective");
  - where it pings the minimap: PingMinimapLocForForce(force, GetRectCenter(gg_rct_X))
    with the rects from CreateRegions and preplaced units from CreateAllUnits;
  - its dialogue: SetDialogueSpeakerNameKey / SetDialogueTextKey on each sound.

The catalog of all maps is built once from the player's own install (about a
minute, at low priority) and kept in the mod's data folder; no game text is
shipped with the mod. In a match the map is told by its preplaced neutral
buildings and units; then each quest message the game shows is matched to the
trigger that showed it, and that trigger's changes are applied: the scanner's
Objectives category is the game's quest log, as far as the game has told it.
"""
import ctypes
import json
import math
import os
import re
import struct
import threading
import time
import zlib

import mpq
import paths
from log import log

CACHE_VERSION = 9
CACHE = "campaign-catalog.json"


# ------------------------------------------------------------ CASC (see tools/casc.py)
class Casc:
    def __init__(self, game):
        self.dir = os.path.join(game, "Data", "data")
        self._handles = {}

    def idx_files(self):
        newest = {}
        for name in os.listdir(self.dir):
            if name.endswith(".idx") and len(name) == 14:
                bucket, version = int(name[:2], 16), int(name[2:10], 16)
                if bucket not in newest or version > newest[bucket][0]:
                    newest[bucket] = (version, name)
        return [os.path.join(self.dir, n) for _, n in sorted(newest.values())]

    def stamp(self):
        """Changes when the game is patched."""
        return "|".join(f"{os.path.basename(p)}:{os.path.getsize(p)}" for p in self.idx_files())

    def entries(self):
        seen = set()
        for path in self.idx_files():
            with open(path, "rb") as f:
                raw = f.read()
            size, = struct.unpack_from("<I", raw, 0x20)
            pos, end = 0x28, min(len(raw), 0x28 + size)
            while pos + 18 <= end:
                key = raw[pos:pos + 9]
                hi, lo = struct.unpack_from(">BI", raw, pos + 9)
                length, = struct.unpack_from("<I", raw, pos + 14)
                pos += 18
                packed = (hi << 32) | lo
                if key in seen or length == 0:
                    continue
                seen.add(key)
                yield packed >> 30, packed & 0x3FFFFFFF, length

    def _file(self, archive):
        f = self._handles.get(archive)
        if f is None:
            f = self._handles[archive] = open(os.path.join(self.dir, f"data.{archive:03d}"), "rb")
        return f

    @staticmethod
    def _chunk(chunk):
        if chunk[:1] == b"N":
            return chunk[1:]
        if chunk[:1] == b"Z":
            return zlib.decompress(chunk[1:])
        raise ValueError("chunk mode")

    def head(self, archive, offset, length):
        """The first 8 bytes of a blob (its first chunk is read)."""
        f = self._file(archive)
        f.seek(offset + 0x1E)
        blte = f.read(min(length - 0x1E, 0x4000))
        if blte[:4] != b"BLTE":
            return b""
        hsize, = struct.unpack_from(">I", blte, 4)
        if hsize == 0:
            comp, pos = min(len(blte) - 8, 0x4000), 8
            if blte[8:9] == b"Z":
                return zlib.decompressobj().decompress(blte[9:], 8)
            return blte[9:17]
        count = int.from_bytes(blte[9:12], "big")
        if 12 + count * 24 > len(blte):
            f.seek(offset + 0x1E)
            blte = f.read(12 + count * 24 + 0x4000)
        comp, = struct.unpack_from(">I", blte, 12)
        chunk = blte[hsize:hsize + min(comp, 0x4000)]
        if chunk[:1] == b"Z":
            return zlib.decompressobj().decompress(chunk[1:], 8)
        return chunk[1:9]

    def read(self, archive, offset, length):
        f = self._file(archive)
        f.seek(offset + 0x1E)
        blte = f.read(length - 0x1E)
        hsize, = struct.unpack_from(">I", blte, 4)
        if hsize == 0:
            return self._chunk(blte[8:])
        count = int.from_bytes(blte[9:12], "big")
        out, pos = [], hsize
        for n in range(count):
            comp, = struct.unpack_from(">I", blte, 12 + n * 24)
            out.append(self._chunk(blte[pos:pos + comp]))
            pos += comp
        return b"".join(out)


def game_dir(pid):
    """Warcraft III's folder, from the running game's path."""
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(1024)
        ok = k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        k32.CloseHandle(h)
        d = os.path.dirname(buf.value) if ok else ""
        for _ in range(4):
            if d and os.path.isdir(os.path.join(d, "Data", "data")):
                return d
            d = os.path.dirname(d)
    except Exception:
        pass
    d = r"C:\Program Files (x86)\Warcraft III"
    return d if os.path.isdir(os.path.join(d, "Data", "data")) else None


# ------------------------------------------------------------ text
COLOUR = re.compile(r"\|c[0-9a-fA-F]{8}|\|r", re.I)


MARKUP = re.compile(r'\[/?"[^"\]]*"[^\]]*\]')     # Reforged facial animation: ["Happy" type=quad ...]


def plain(t):
    t = MARKUP.sub("", t)
    return COLOUR.sub("", t.replace("|n", "\n").replace("|N", "\n")).replace("\r", "")


def norm(t):
    """For matching what the game draws with what the script says."""
    return " ".join(plain(t).lower().split())


# ------------------------------------------------------------ one map's script
STR = r'"((?:[^"\\]|\\.)*)"'
NUM = r"(-?\d+(?:\.\d*)?)"
COLOR_IDS = ["RED", "BLUE", "CYAN", "PURPLE", "YELLOW", "ORANGE", "GREEN", "PINK", "LIGHT_GRAY",
             "LIGHT_BLUE", "AQUA", "BROWN"]
COLOR_WORDS = [("light blue", 9), ("dark green", 10), ("red", 0), ("blue", 1), ("teal", 2),
               ("purple", 3), ("yellow", 4), ("orange", 5), ("green", 6), ("pink", 7),
               ("gray", 8), ("grey", 8), ("brown", 11)]
# Objectives that are a standing condition, not a place to go: "Arthas must survive",
# "The timer must not reach 0:00", "Survive for 30 minutes".
STANDING = re.compile(r"\bmust (?:survive|not)\b|\bsurvive\b|\btimer\b|\bbefore time\b"
                      r"|\bmust be (?:kept|alive)\b|\bmagic attacks\b", re.I)
FUNC = re.compile(r"^function (\w+) takes [^\n]*\n(.*?)^endfunction", re.M | re.S)


def _wts(text):
    return {int(n): s for n, s in re.findall(
        r"STRING (\d+)\s*(?://[^\n]*\n\s*)?\{\r?\n(.*?)\r?\n\}", text, re.S)}


# bj_ALLIANCE_ states: (passive: won't attack you, shares vision, allied)
ALLIANCE_STATES = {
    "UNALLIED": (False, False, False), "UNALLIED_VISION": (False, True, False),
    "ALLIED": (True, False, True), "ALLIED_VISION": (True, True, True),
    "ALLIED_UNITS": (True, True, True), "ALLIED_ADVUNITS": (True, True, True),
    "NEUTRAL": (True, False, False), "NEUTRAL_VISION": (True, True, False),
}
PLAYER_CONSTS = {"PLAYER_NEUTRAL_AGGRESSIVE": 24, "PLAYER_NEUTRAL_PASSIVE": 27,
                 "bj_PLAYER_NEUTRAL_VICTIM": 25, "bj_PLAYER_NEUTRAL_EXTRA": 26}
PLAYER = r"((?:Converted)?Player\(\s*\w+\s*\))"


def _player(expr):
    """The slot of Player(n) / ConvertedPlayer(n) / Player(PLAYER_NEUTRAL_...), else None."""
    m = re.match(r"(Converted)?Player\(\s*(\w+)\s*\)", expr)
    if not m:
        return None
    v = m.group(2)
    n = int(v) if v.isdigit() else PLAYER_CONSTS.get(v)
    if n is None:
        return None
    return n - 1 if m.group(1) else n


def _alliance(line):
    """["ally", a, b, passive, vision, allied] (None: unchanged) for an alliance call."""
    m = re.search(r"SetPlayerAllianceStateBJ\(\s*" + PLAYER + r"\s*,\s*" + PLAYER + r"\s*,\s*bj_ALLIANCE_(\w+)", line)
    if m:
        st = ALLIANCE_STATES.get(m.group(3))
        a, b = _player(m.group(1)), _player(m.group(2))
        if st and a is not None and b is not None:
            return ["ally", a, b, *st]
        return None
    m = re.search(r"SetPlayerAllianceState(Ally|Vision)BJ\(\s*" + PLAYER + r"\s*,\s*" + PLAYER + r"\s*,\s*(true|false)", line)
    if m:
        a, b, on = _player(m.group(2)), _player(m.group(3)), m.group(4) == "true"
        if a is None or b is None:
            return None
        return ["ally", a, b, on, None, on] if m.group(1) == "Ally" else ["ally", a, b, None, on, None]
    m = re.search(r"SetPlayerAlliance(?:BJ)?\(\s*" + PLAYER + r"\s*,\s*(ALLIANCE_PASSIVE|ALLIANCE_SHARED_VISION)\s*,\s*(true|false)\s*,\s*" + PLAYER, line)
    if not m:
        m2 = re.search(r"SetPlayerAlliance\(\s*" + PLAYER + r"\s*,\s*" + PLAYER + r"\s*,\s*(ALLIANCE_PASSIVE|ALLIANCE_SHARED_VISION)\s*,\s*(true|false)", line)
        if not m2:
            return None
        a, b, what, on = _player(m2.group(1)), _player(m2.group(2)), m2.group(3), m2.group(4) == "true"
    else:
        a, what, on, b = _player(m.group(1)), m.group(2), m.group(3) == "true", _player(m.group(4))
    if a is None or b is None:
        return None
    return ["ally", a, b, on, None, None] if what == "ALLIANCE_PASSIVE" else ["ally", a, b, None, on, None]


def _player_vars(script):
    """The map's player variables (udg_P_Dwarves) as the player each one holds: many maps
    set their alliances and conditions through them. Only those set to one player."""
    names = set(re.findall(r"^\s*player\s+(udg_\w+)\b", script, re.M))
    held = {}
    for v, expr in re.findall(r"set\s+(udg_\w+)\s*=\s*((?:Converted)?Player\(\s*\w+\s*\))", script):
        if v in names:
            held.setdefault(v, set()).add(re.sub(r"\s+", "", expr))
    return {v: e.pop() for v, e in held.items() if len(e) == 1}


def parse_map(script, wts_text, w3i):
    """One map's catalog entry (a dict, kept as JSON)."""
    wts = _wts(wts_text)
    pvars = _player_vars(script)
    if pvars:
        # Each player variable read as the player it holds (not where it is set).
        script = re.sub(r"\b(udg_\w+)\b(?!\s*(?:\[|=[^=]))",
                        lambda m: pvars.get(m.group(1), m.group(1)), script)

    def s(x):
        x = x.replace('\\"', '"').replace("\\\\", "\\")
        m = re.fullmatch(r"TRIGSTR_(\d+)", x)
        return wts.get(int(m.group(1)), "") if m else x

    name = ""
    m = re.search(rb"TRIGSTR_(\d+)", w3i[:80] if w3i else b"")
    if m:
        name = wts.get(int(m.group(1)), "")
    info = {"name": plain(name).strip(), "quests": {}, "funcs": {}, "triggers": {},
            "messages": [], "dialogue": {}, "dialogue_fn": {}, "rects": {}, "units": {},
            "placed": [], "users": [], "starts": [], "uvars": {}, "fnplaces": {}, "qplaces": {},
            "iplaces": {}, "dplaces": {}, "colors": {}, "dests": []}
    # Destructables the script uses (a gate it checks, a cage it opens): [tid, x, y].
    for v, tid, x, y in re.findall(r"set (gg_dest_\w+)\s*=\s*\w*CreateDestructable\w*\(\s*'(\w{4})'\s*,\s*"
                                   + NUM + r"\s*,\s*" + NUM, script):
        if len(re.findall(r"\b" + v + r"\b", script)) > 2:
            info["dests"].append([tid, round(float(x)), round(float(y))])
    # Player colours, for "Destroy the green Undead base": colour -> players given it.
    for n, c in re.findall(r"SetPlayerColor\(\s*Player\((\d+)\)\s*,\s*ConvertPlayerColor\((\d+)\)", script):
        info["colors"].setdefault(c, []).append(int(n))
    for n, c in re.findall(r"SetPlayerColorBJ\(\s*Player\((\d+)\)\s*,\s*PLAYER_COLOR_(\w+)", script):
        if c in COLOR_IDS:
            info["colors"].setdefault(str(COLOR_IDS.index(c)), []).append(int(n))
    # The players' start positions (DefineStartLocation in the map's config): its bases.
    for n, x, y in re.findall(r"DefineStartLocation\(\s*(\d+)\s*,\s*" + NUM + r"\s*,\s*" + NUM, script):
        info["starts"].append([int(n), round(float(x)), round(float(y))])

    for r, a, b, c, d in re.findall(r"set (gg_rct_\w+)\s*=\s*Rect\(\s*" + NUM + r"\s*,\s*" + NUM
                                    + r"\s*,\s*" + NUM + r"\s*,\s*" + NUM, script):
        info["rects"][r] = [(float(a) + float(c)) / 2, (float(b) + float(d)) / 2]
    for u, tid, x, y in re.findall(r"set (gg_unit_\w+)\s*=\s*(?:Blz)?CreateUnit\w*\(\s*\w+\s*,\s*'(\w{4})'\s*,\s*"
                                   + NUM + r"\s*,\s*" + NUM, script):
        info["units"][u] = [tid, float(x), float(y)]
    # Global unit variables set to a preplaced unit (set udg_Grom = gg_unit_Ogrh_0030): the
    # triggers name the unit through them.
    for v, u in re.findall(r"set (udg_\w+)\s*=\s*(gg_unit_\w+)", script):
        if u in info["units"]:
            info["uvars"].setdefault(v, u)
    for fn, body in FUNC.findall(script):
        if "Neutral" in fn and fn.startswith("Create"):
            for tid, x, y in re.findall(r"CreateUnit\w*\(\s*\w+\s*,\s*'(\w{4})'\s*,\s*" + NUM + r"\s*,\s*" + NUM, body):
                info["placed"].append([tid, round(float(x)), round(float(y))])
    info["users"] = sorted({int(n) for n in re.findall(
        r"SetPlayerController\(\s*Player\((\d+)\)\s*,\s*MAP_CONTROL_USER\s*\)", script)})
    for trig, fn in re.findall(r"TriggerAddAction\(\s*(gg_trg_\w+)\s*,\s*function\s+(\w+)\s*\)", script):
        info["triggers"][trig] = fn
    sounds = {}
    for snd, t in re.findall(r"SetDialogueSpeakerNameKey\(\s*(\w+)\s*,\s*" + STR, script):
        sounds.setdefault(snd, ["", ""])[0] = plain(s(t)).strip()
    for snd, t in re.findall(r"SetDialogueTextKey\(\s*(\w+)\s*,\s*" + STR, script):
        sounds.setdefault(snd, ["", ""])[1] = plain(s(t)).strip()
    for who, text in sounds.values():
        if text:
            info["dialogue"][norm(text)] = [who, text]
    for args in re.findall(r"TransmissionFrom\w*WithNameBJ\(([^\n]*)", script):
        strs = [plain(s(x)).strip() for x in re.findall(STR, args)]
        if len(strs) >= 2 and strs[1]:
            info["dialogue"][norm(strs[1])] = [strs[0], strs[1]]

    quests = info["quests"]
    qn = 0
    for fn, body in FUNC.findall(script):
        ops = []
        cur_q = cur_i = None
        points = {}
        for line in body.splitlines():
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            m = re.search(r"CreateQuestBJ\(\s*(\w+)\s*,\s*" + STR + r"\s*,\s*" + STR, line)
            if m:
                qn += 1
                cur_q = f"{fn}#{qn}"
                quests[cur_q] = {"title": plain(s(m.group(2))).strip(),
                                 "desc": plain(s(m.group(3))).strip(),
                                 "required": "_REQ_" in m.group(1), "items": {}, "order": qn}
                if m.group(1).endswith("_DISCOVERED") and not m.group(1).endswith("UNDISCOVERED"):
                    ops.append(["disc", cur_q])
                continue
            m = re.match(r"set (\w+)\s*=\s*GetLastCreatedQuestBJ\(\)", line)
            if m and cur_q and cur_q in quests:
                quests[m.group(1)] = quests.pop(cur_q)
                for op in ops:
                    if op[1] == cur_q:
                        op[1] = m.group(1)
                cur_q = m.group(1)
                continue
            m = re.search(r"CreateQuestItemBJ\(\s*([\w()]+)\s*,\s*" + STR, line)
            if m:
                q = cur_q if m.group(1).startswith("GetLastCreatedQuest") else m.group(1)
                cur_i = f"{fn}#i{len(ops)}#{q}"
                ops.append(["item", q, cur_i, plain(s(m.group(2))).strip()])
                continue
            m = re.match(r"set (\w+)\s*=\s*GetLastCreatedQuestItemBJ\(\)", line)
            if m and cur_i:
                for op in ops:
                    if op[0] == "item" and op[2] == cur_i:
                        op[2] = m.group(1)
                cur_i = m.group(1)
                continue
            m = re.search(r"Quest(Set|ItemSet)(Discovered|Completed|Failed)BJ\(\s*(\w+)\s*,\s*(true|false)", line)
            if m:
                kind = {"Discovered": "disc", "Completed": "done", "Failed": "fail"}[m.group(2)]
                if m.group(1) == "ItemSet":
                    kind = "idone" if m.group(4) == "true" else "iundone"
                elif m.group(4) == "false":
                    kind = "un" + kind
                ops.append([kind, m.group(3)])
                continue
            m = re.search(r"QuestItemSetDescriptionBJ\(\s*(\w+)\s*,\s*" + STR, line)
            if m:
                ops.append(["itext", m.group(1), plain(s(m.group(2))).strip()])
                continue
            m = re.search(r"QuestSetDescriptionBJ\(\s*(\w+)\s*,\s*" + STR, line)
            if m:
                ops.append(["qtext", m.group(1), plain(s(m.group(2))).strip()])
                continue
            m = re.search(r"QuestSetEnabledBJ\(\s*(true|false)\s*,\s*(\w+)", line)
            if m:
                ops.append(["show" if m.group(1) == "true" else "hide", m.group(2)])
                continue
            m = re.search(r"QuestMessageBJ\(\s*[^,]+,\s*(\w+)\s*,\s*" + STR, line)
            if m:
                text = s(m.group(2))
                ops.append(["msg", m.group(1), text])
                info["messages"].append([norm(text), fn])
                continue
            m = re.match(r"set (\w+)\s*=\s*(.*)$", line)
            if m:
                p = _point(m.group(2), info, points)
                if p:
                    points[m.group(1)] = p
                continue
            m = re.search(r"PingMinimap\w*\(\s*[^,]+,\s*(.*)$", line)
            if m:
                arg = m.group(1)
                xy = re.match(NUM + r"\s*,\s*" + NUM, arg)
                p = [float(xy.group(1)), float(xy.group(2))] if xy else _point(arg, info, points)
                if p:
                    ops.append(["ping", p[0], p[1], _unit_ref(arg, info) or ""])
                continue
            a = _alliance(line) if "Alliance" in line else None
            if a:
                ops.append(a)
                continue
            if "FogMaskEnable" in line or "FogEnable" in line:
                m = re.search(r"(FogMaskEnable|FogEnable)(On|Off)\(|(FogMaskEnable|FogEnable)\(\s*(true|false)", line)
                if m:
                    which = m.group(1) or m.group(3)
                    on = m.group(2) == "On" if m.group(2) else m.group(4) == "true"
                    ops.append(["fog", "mask" if which == "FogMaskEnable" else "fog", on])
                continue
            for snd in re.findall(r"gg_snd_\w+", line) if ("Transmission" in line or "PlayDialogue" in line) else ():
                said = sounds.get(snd)
                if said and said[1]:
                    info["dialogue_fn"][norm(said[1])] = fn
            m = re.search(r"(?:Conditional)?TriggerExecute\w*\(\s*(gg_trg_\w+)\s*\)", line)
            if m:
                ops.append(["exec", m.group(1)])
                continue
            m = re.match(r"call (Trig_\w+)\(\s*\)", line)
            if m:
                ops.append(["call", m.group(1)])
        if ops:
            info["funcs"][fn] = ops
    _places(script, info)
    return info


def _unit_ref(expr, info):
    """The preplaced unit an expression names (gg_unit_..., or a udg_ variable set to one)."""
    for tok in re.findall(r"\b(gg_unit_\w+|udg_\w+)\b", expr):
        u = info["uvars"].get(tok, tok)
        if u in info["units"]:
            return u
    return None


def _refs(text, info):
    """Places a piece of script names: [x, y, unit] for preplaced units (straight or through
    a udg_ variable), [x, y, ""] for the map's areas (gg_rct_) and [0, 0, "type:xxxx"] for a
    kind of unit it checks for (GetUnitTypeId(...) == 'etol': every Tree of Life)."""
    out = [[0, 0, "type:" + tid] for tid in
           re.findall(r"GetUnitTypeId\(\w+\(\)\)\s*==\s*'(\w{4})'", text)]
    # A player whose units it counts or whose deaths it waits for: that player's buildings.
    out += [[0, 0, "player:" + n] for n in
            re.findall(r"GetUnitsOfPlayer\w*\(\s*Player\((\d+)\)", text)
            + re.findall(r"Player\((\d+)\)\s*,\s*EVENT_PLAYER_UNIT_DEATH", text)]
    for tok in re.findall(r"\b(gg_unit_\w+|gg_rct_\w+|udg_\w+)\b", text):
        if tok.startswith("gg_rct_"):
            c = info["rects"].get(tok)
            if c:
                out.append([round(c[0]), round(c[1]), ""])
            continue
        u = info["uvars"].get(tok, tok)
        if u in info["units"]:
            _, x, y = info["units"][u]
            out.append([round(x), round(y), u])
    return out


def _places(script, info):
    """Where each quest is: the places its triggers point at (pings, the units and areas in
    their events and conditions), and those of the triggers that run them (a story trigger
    pings the towers, then runs the quest trigger that names them)."""
    bodies = dict(FUNC.findall(script))
    events, conds = {}, {}
    for trig, rest in re.findall(r"call TriggerRegister\w+\(\s*(gg_trg_\w+)\s*,([^\n]*)", script):
        events.setdefault(trig, []).extend(_refs(rest, info))
    for trig, fn in re.findall(r"TriggerAddCondition\(\s*(gg_trg_\w+)\s*,\s*Condition\(\s*function\s+(\w+)", script):
        conds.setdefault(trig, []).extend(_refs(bodies.get(fn, ""), info))
    trig_of = {fn: trig for trig, fn in info["triggers"].items()}

    def own(fn):
        out = [[round(op[1]), round(op[2]), op[3] if len(op) > 3 else ""]
               for op in info["funcs"].get(fn, []) if op[0] == "ping"]
        trig = trig_of.get(fn)
        if trig:
            out += events.get(trig, []) + conds.get(trig, [])
        return out
    callers = {}
    for fn, body in bodies.items():
        for trig in re.findall(r"(?:TriggerExecute\w*|QueuedTriggerAddBJ|TriggerEvaluate)\(\s*(gg_trg_\w+)", body):
            if trig in info["triggers"]:
                callers.setdefault(info["triggers"][trig], []).append(fn)
        for f in re.findall(r"call (Trig_\w+)\(\s*\)", body):
            callers.setdefault(f, []).append(fn)

    def uniq(ps):
        seen, out = set(), []
        for p in ps:
            k = (p[0] // 64, p[1] // 64, p[2])
            if k not in seen:
                seen.add(k)
                out.append(p)
        return out
    def done_at(fn):
        """Where what runs fn happens: the areas entered and units met or killed in the
        events of fn's trigger or of the triggers that run it (up to four steps up), else
        the units their conditions name, else what they ping."""
        found = {"ev": [], "cond": [], "ping": []}
        level, seen = [fn], {fn}
        for _ in range(5):
            for f in level:
                trig = trig_of.get(f)
                if trig:
                    found["ev"] += [p for p in events.get(trig, []) if not p[2].startswith("player:")]
                    found["cond"] += conds.get(trig, [])
                found["ping"] += [[round(op[1]), round(op[2]), op[3] if len(op) > 3 else ""]
                                  for op in info["funcs"].get(f, []) if op[0] == "ping"]
            if found["ev"]:
                break
            level = [c for f in level for c in callers.get(f, []) if c not in seen]
            seen.update(level)
            if not level:
                break
        return uniq(found["ev"] or found["cond"] or found["ping"])

    item_of = {}
    for fn, ops in info["funcs"].items():
        for op in ops:
            if op[0] == "item":
                item_of[op[2]] = op[1]
    for fn, ops in info["funcs"].items():
        quests = set()
        for op in ops:
            if op[0] in ("disc", "done", "fail", "undisc", "undone", "unfail", "show"):
                quests.add(op[1])
            elif op[0] in ("idone", "iundone", "itext"):
                if op[1] in item_of:
                    quests.add(item_of[op[1]])
            elif op[0] == "item":
                quests.add(op[1])
        for op in ops:
            if op[0] == "idone" or op[0] == "done":
                key = "iplaces" if op[0] == "idone" else "dplaces"
                if op[1] not in info[key]:
                    got = done_at(fn)
                    if got:
                        info[key][op[1]] = got
        if not quests:
            continue
        # Its own places and its callers'; when none, their callers' (up to three steps).
        here, level, seen = own(fn), [fn], {fn}
        for _ in range(3):
            level = [c for f in level for c in callers.get(f, []) if c not in seen]
            seen.update(level)
            got = [p for c in level for p in own(c)]
            here += got
            if here or not level:
                break
        here = uniq(here)
        if here:
            info["fnplaces"][fn] = here
            for q in quests:
                if q in info["quests"]:
                    info["qplaces"][q] = uniq(info["qplaces"].get(q, []) + here)


def _point(expr, info, points):
    """[x, y] of a point expression, when the script fixes it."""
    expr = expr.strip()
    m = re.match(r"GetRectCenter\(\s*(gg_rct_\w+)\s*\)", expr)
    if m:
        return info["rects"].get(m.group(1))
    m = re.match(r"GetUnitLoc\(\s*(gg_unit_\w+|udg_\w+)\s*\)", expr)
    if m:
        u = info["uvars"].get(m.group(1), m.group(1))
        if u in info["units"]:
            return info["units"][u][1:]
    m = re.match(r"Location\(\s*" + NUM + r"\s*,\s*" + NUM, expr)
    if m:
        return [float(m.group(1)), float(m.group(2))]
    m = re.match(r"(\w+)\b", expr)
    if m and m.group(1) in points:
        return points[m.group(1)]
    return None


# ------------------------------------------------------------ the catalog
def build_catalog(game):
    """{map key: map info} of every map with quests in the install (about a minute)."""
    c = Casc(game)
    maps = {}
    n = 0
    for archive, offset, length in c.entries():
        n += 1
        if n % 500 == 0:
            time.sleep(0.01)          # leave the disk and the other threads room
        try:
            if c.head(archive, offset, length)[:4] != b"MPQ\x1a":
                continue
            a = mpq.MPQ(c.read(archive, offset, length))
            script = a.read("war3map.j")
            if not script or b"CreateQuest" not in script:
                continue
            info = parse_map(script.decode("utf-8", "replace"),
                             (a.read("war3map.wts") or b"").decode("utf-8", "replace"),
                             a.read("war3map.w3i"))
            maps[f"{archive}:{offset}"] = info
        except Exception:
            continue
    return maps


DEST_CACHE = "dest-names.json"


def _dest_name(key):
    """A readable name from the game's string key: WESTRING_DEST_GATE_HORIZONTAL -> Gate."""
    k = re.sub(r"^WESTRING_(?:DEST|DOOD)_", "", key)
    words = [w for w in k.split("_") if w and not w.isdigit()
             and w not in ("HORIZONTAL", "VERTICAL", "DIAGONAL", "SUMMER", "FALL", "WINTER")]
    return " ".join(w.capitalize() for w in words)


def load_dest_names(pid):
    """{type id: name} of the game's destructables (gates, rocks, walls, bridges), from its
    destructable skin data in the install; cached."""
    game = game_dir(pid)
    if not game:
        return {}
    c = Casc(game)
    stamp = c.stamp()
    path = paths.data(DEST_CACHE)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("stamp") == stamp and cached.get("names"):
            return cached["names"]
    except (OSError, ValueError):
        pass
    names = {}
    for archive, offset, length in c.entries():
        try:
            h = c.head(archive, offset, length)
            if h[:4] != b"\xef\xbb\xbf[":
                continue
            d = c.read(archive, offset, length).decode("utf-8", "replace")
        except Exception:
            continue
        if "skinType=destructable" not in d[:400]:
            continue
        for tid, body in re.findall(r"^\[(\w{4})\]\s*$(.*?)(?=^\[|\Z)", d, re.M | re.S):
            m = re.search(r"^Name=(\S+)", body, re.M)
            if m:
                names[tid] = _dest_name(m.group(1))
        break
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"stamp": stamp, "names": names}, f)
    except OSError:
        pass
    log(f"CAMPAIGN {len(names)} destructable names")
    return names


TIMES_CACHE = "build-times.json"


def _slk(text):
    """An SLK table: [{column: value}] by its first row's names."""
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
    return [{head.get(x, x): v for x, v in row.items()} for _, row in sorted(cells.items())]


def load_build_times(pid):
    """What each button takes: {"tips": {button title, lower case: [type id, level]},
    "unit": {type id: seconds}, "upg": {type id: [seconds, more each level]}}, from the
    game's data (unit balance, upgrade data, the button strings); cached."""
    game = game_dir(pid)
    if not game:
        return {}
    c = Casc(game)
    stamp = c.stamp()
    path = paths.data(TIMES_CACHE)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("stamp") == stamp and cached.get("tips"):
            return cached
    except (OSError, ValueError):
        pass
    tips, unit, upg = {}, {}, {}
    best_u = best_g = 0
    for archive, offset, length in c.entries():
        try:
            h = c.head(archive, offset, length)
        except Exception:
            continue
        if h[:4] == b"ID;P":
            try:
                d = c.read(archive, offset, length).decode("latin1")
            except Exception:
                continue
            top = d[:3000]
            if '"bldtm"' in top and len(d) > best_u:
                best_u = len(d)
                unit = {}
                for r in _slk(d):
                    try:
                        unit[r["unitBalanceID"]] = float(r.get("bldtm", 0))
                    except (KeyError, ValueError):
                        pass
            elif '"timebase"' in top and len(d) > best_g:
                best_g = len(d)
                upg = {}
                for r in _slk(d):
                    try:
                        upg[r["upgradeid"]] = [float(r.get("timebase", 0)), float(r.get("timemod", 0) or 0)]
                    except (KeyError, ValueError):
                        pass
        elif h[:1] == b"[" or h[:3] == b"\xef\xbb\xbf":
            try:
                d = c.read(archive, offset, length).decode("utf-8", "replace")
            except Exception:
                continue
            if "Tip=" not in d:
                continue
            for tid, body in re.findall(r"^\[(\w{4})\]\s*$(.*?)(?=^\[|\Z)", d, re.M | re.S):
                m = re.search(r"^Tip=(.+)$", body, re.M)
                if m:
                    for lvl, tip in enumerate(re.split(r",(?=\S)", m.group(1).strip().strip('"')), 1):
                        tip = re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\(\|c[0-9a-fA-F]{8}.\|r\)", "",
                                     tip.strip().strip('"')).strip().lower()
                        if tip:
                            tips.setdefault(tip, [tid, lvl])
    out = {"stamp": stamp, "tips": tips, "unit": unit, "upg": upg}
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f)
    except OSError:
        pass
    log(f"CAMPAIGN build times: {len(tips)} buttons, {len(unit)} units, {len(upg)} upgrades")
    return out


def build_time(times, title):
    """Seconds the button's work takes (Train Footman: 20), or 0 when not known."""
    t = re.sub(r"\s*-?\s*\[Level \d+\]\.?", "", title).strip().lower()
    hit = (times or {}).get("tips", {}).get(t)
    if not hit:
        return 0
    tid, lvl = hit
    if tid in times.get("unit", {}):
        return times["unit"][tid]
    if tid in times.get("upg", {}):
        base, more = times["upg"][tid]
        return base + more * (lvl - 1)
    return 0


def load_catalog(pid):
    """The catalog from the cache, or built now (and cached)."""
    game = game_dir(pid)
    if not game:
        log("CAMPAIGN game folder not found")
        return {}
    stamp = Casc(game).stamp()
    path = paths.data(CACHE)
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("version") == CACHE_VERSION and cached.get("stamp") == stamp:
            return cached["maps"]
    except (OSError, ValueError):
        pass
    t0 = time.time()
    maps = build_catalog(game)
    log(f"CAMPAIGN catalog: {len(maps)} maps with quests, {time.time() - t0:.0f} s")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": CACHE_VERSION, "stamp": stamp, "maps": maps}, f)
    except OSError as e:
        log(f"CAMPAIGN cache not written: {e!r}")
    return maps


# ------------------------------------------------------------ in a match
HEADERS = ("main quest", "optional quest", "mission failed", "secret found")


class Quest:
    __slots__ = ("key", "title", "desc", "required", "items", "known", "done", "failed",
                 "hidden", "x", "y", "order", "news", "places")

    def __init__(self, key, title, desc="", required=True, order=0):
        self.key, self.title, self.desc, self.required = key, title, desc, required
        self.items = {}               # item key -> [text, done]
        self.known = self.done = self.failed = self.hidden = False
        self.x = self.y = None        # where the game last pinged for it
        self.order, self.news = order, 0.0
        self.places = []              # [x, y, ref] the trigger that last changed it points at


class Campaign:
    """The current map's quests as the game has told them."""

    def __init__(self, pid):
        self.pid = pid
        self.catalog = None
        self._loading = False
        self.map = None               # the catalog entry of the map being played
        self.map_key = None
        self.quests = {}              # key -> Quest
        self.pending = []             # quest messages seen before the map was known
        self._touched, self._pings = [], []
        self.alliance = {}            # (a, b) -> [passive, vision, allied]: how a treats b
        self.mask_off = False         # the map turned off the black mask
        self._dialogue_run = set()
        self.dest_names = {}          # destructable type id -> name (Gate, Rock Chunks)
        self.build_times = {}         # what each button takes (load_build_times)
        self.book = None              # every command card button, from the game's data (buttons.Book)
        self.loaded = threading.Event()   # the catalog is there (or failed)
        self.lock = threading.RLock()

    # ---------------------------------------------------------------- setup
    def start_loading(self):
        if self.catalog is not None or self._loading:
            return
        self._loading = True

        def work():
            try:
                k32 = ctypes.windll.kernel32
                k32.SetThreadPriority(k32.GetCurrentThread(), -2)
            except Exception:
                pass
            try:
                # The command card buttons first: the Enter menus name them from it (a
                # second or two the first time, then from the cache).
                import buttons
                game = game_dir(self.pid)
                obj = buttons.load(game, Casc) if game else {}
                if len(obj) > 200:
                    self.book = buttons.Book(obj)
                else:
                    # A patch that moved or changed the data files: the menus read the
                    # game's tooltips from memory instead, as before.
                    log(f"BUTTONS only {len(obj)} things found in the game's data: menus read from memory")
            except Exception as e:
                log(f"BUTTONS failed, menus read from memory: {e!r}")
            try:
                cat = load_catalog(self.pid)
            except Exception as e:
                log(f"CAMPAIGN catalog failed: {e!r}")
                cat = {}
            try:
                self.dest_names = load_dest_names(self.pid)
            except Exception as e:
                log(f"CAMPAIGN destructable names failed: {e!r}")
            try:
                self.build_times = load_build_times(self.pid)
            except Exception as e:
                log(f"CAMPAIGN build times failed: {e!r}")
            self.catalog = cat
            self._loading = False
            self.loaded.set()
        threading.Thread(target=work, name="campaign", daemon=True).start()

    def reset(self):
        with self.lock:
            self.map = self.map_key = None
            self.quests = {}
            self.pending = []
            self.alliance = {}
            self.mask_off = False
            self._dialogue_run = set()

    @property
    def active(self):
        """In a campaign mission (or a map with quests): the Objectives category is shown."""
        return self.map is not None or bool(self.quests)

    def identify(self, things, neutral=(24, 25, 26, 27), prefer=None):
        """Tells the map by its preplaced neutral buildings and units. True when known."""
        if self.map is not None:
            return True
        if not self.catalog:
            return False
        here = {}
        for t in things:
            if t.owner in neutral:
                here.setdefault(t.tid.decode("latin1", "replace"), []).append((t.x, t.y))
        if sum(len(v) for v in here.values()) < 2:
            return False
        scores = {}
        for key, info in self.catalog.items():
            placed = info.get("placed") or []
            if len(placed) < 2:
                continue
            score = 0
            for tid, x, y in placed:
                spots = here.get(tid)
                if spots and any(abs(x - hx) < 48 and abs(y - hy) < 48 for hx, hy in spots):
                    score += 1
            if score:
                scores[key] = score
        if not scores:
            return False
        if prefer in scores:
            best = prefer                 # the map saved for this game, if it still fits
        else:
            best = max(scores, key=scores.get)
        name = self.catalog[best]["name"]
        other = max((v for k, v in scores.items() if self.catalog[k]["name"] != name), default=0)
        n = len(self.catalog[best]["placed"])
        # Critters wander and die over a long game; buildings stay. A clear lead is enough.
        need = 3 if prefer == best else max(3, int(0.25 * n))
        best_score = scores[best]
        if best_score < need or best_score < 1.5 * other:
            return False
        with self.lock:
            self.map_key, self.map = best, self.catalog[best]
            log(f"CAMPAIGN map {self.map['name'] or best}: {best_score} of "
                f"{len(self.map['placed'])} placed things match")
            # Quests made at map start (some begin discovered), then the messages seen
            # before the map was known, now matched to their triggers.
            self._start_map()
            self.quests = {k: q for k, q in self.quests.items() if not k.startswith("msg:")}
            pending, self.pending = self.pending, []
            for q in pending:
                self.on_message(q)
        return True

    def user_slot(self):
        """The player's slot when the map has one user slot."""
        if self.map and len(self.map.get("users") or []) == 1:
            return self.map["users"][0]
        return None

    # ---------------------------------------------------------------- what the game says
    def dialogue(self, text):
        """(speaker, line) when the text is one of the map's dialogue lines."""
        if not self.map:
            return None
        n = norm(text)
        d = self.map["dialogue"].get(n)
        if d:
            fn = self.map.get("dialogue_fn", {}).get(n)
            if fn and fn not in self._dialogue_run:
                # The trigger that plays this line has run: its alliance and fog changes
                # (allies turning on you, a new ally) hold now.
                self._dialogue_run.add(fn)
                with self.lock:
                    self._run(fn, set(), only=("ally", "fog"))
        return tuple(d) if d else None

    def is_quest_message(self, text):
        return norm(text).startswith(HEADERS)

    def _other_version(self, n):
        """Another version of this map (the game has two of most campaign maps, with some
        texts changed: "Rescue Hellscream" or "Rescue Grommash") whose script shows this
        message: switched to it, keeping what is known. True when switched."""
        name = self.map.get("name")
        for k, info in (self.catalog or {}).items():
            if k == self.map_key or info.get("name") != name:
                continue
            if any(m == n for m, _ in info["messages"]):
                log(f"CAMPAIGN map {name}: the game's texts are those of version {k}")
                self.map_key, self.map = k, info
                for key, q in self.quests.items():
                    qi = info["quests"].get(key)
                    if qi:
                        q.title, q.desc = qi["title"], qi["desc"] or q.desc
                return True
        return False

    def recover(self, texts):
        """Quest messages still held by the game's message lines (faded, oldest first), read
        when the mod starts in the middle of a mission: only those of this map."""
        with self.lock:
            if self.map is None:
                return 0
            n_ok = 0
            for text in texts:
                n = norm(text)
                if not n.startswith(HEADERS):
                    continue
                fn = next((f for m, f in self.map["messages"] if m == n), None)
                if fn is None and self._other_version(n):
                    fn = next((f for m, f in self.map["messages"] if m == n), None)
                if fn is not None:
                    self._apply(fn)
                    n_ok += 1
            return n_ok

    # ---------------------------------------------------------------- kept over a restart
    def saved(self):
        return {k: {"t": q.title, "d": q.desc, "r": q.required, "o": q.order, "k": q.known,
                    "c": q.done, "f": q.failed, "h": q.hidden, "i": q.items, "p": q.places,
                    "x": q.x, "y": q.y}
                for k, q in self.quests.items()}

    def restore(self, st):
        with self.lock:
            for k, v in st.items():
                q = self.quests.get(k) or Quest(k, v["t"], v["d"], v["r"], v["o"])
                q.known, q.done, q.failed, q.hidden = v["k"], v["c"], v["f"], v["h"]
                q.items = {ik: list(iv) for ik, iv in v["i"].items()}
                q.places, q.x, q.y = v["p"], v["x"], v["y"]
                self.quests[k] = q

    def on_message(self, text):
        """A message the game showed; quest messages update the quests."""
        n = norm(text)
        if not n.startswith(HEADERS) and not n.startswith("-"):
            return
        with self.lock:
            if self.map is None and self.catalog:
                # Too few preplaced things to tell the map: the message tells it, when only
                # one map (in its two versions) shows this text.
                keys = [k for k, info in self.catalog.items() if any(m == n for m, _ in info["messages"])]
                if keys and len({self.catalog[k]["name"] for k in keys}) == 1:
                    self.map_key, self.map = keys[0], self.catalog[keys[0]]
                    log(f"CAMPAIGN map {self.map['name'] or keys[0]}: told by a quest message")
                    self._start_map()
                    self.quests = {k: q for k, q in self.quests.items() if not k.startswith("msg:")}
                    pending, self.pending = self.pending, []
                    for q in pending:
                        self.on_message(q)
            if self.map is None:
                self.pending.append(text)
                self._generic(text)
                return
            fn = next((f for m, f in self.map["messages"] if m == n), None)
            if fn is None and len(n) > 20:
                fn = next((f for m, f in self.map["messages"] if m.startswith(n) or n.startswith(m)), None)
            if fn is None and self._other_version(n):
                fn = next((f for m, f in self.map["messages"] if m == n), None)
            if fn is None:
                self._generic(text)
                return
            self._apply(fn)

    def _quest(self, key):
        q = self.quests.get(key)
        if q is None and self.map:
            info = self.map["quests"].get(key)
            if info is None:
                return None
            q = self.quests[key] = Quest(key, info["title"], info["desc"], info["required"], info["order"])
        return q

    def _start_map(self):
        """The map's teams (InitCustomTeams, from its setup) and its map-start triggers."""
        self.alliance = {}
        self._apply("InitCustomTeams")
        self._apply("RunInitializationTriggers")

    def relation(self, p, me):
        """How player p stands to you: "ally", "neutral" (won't attack, not allied) or
        "enemy", by the map's alliances as far as the mod has followed them."""
        st = self.alliance.get((p, me))
        if not st or not st[0]:
            return "enemy"
        return "ally" if st[2] else "neutral"

    def shares_vision(self, p, me):
        st = self.alliance.get((p, me))
        return bool(st and st[1])

    def _apply(self, fn):
        """Runs a trigger's quest changes (and the triggers it runs); the places it pinged go
        to the quests it changed."""
        self._touched, self._pings = [], []
        self._run(fn, set())
        if self._pings:
            x, y = self._pings[-1][:2]
            for q in self._touched:
                q.x, q.y = x, y
        # The places of this step: what it pings, the units and areas its triggers name.
        places = [[p[0], p[1], p[2] if len(p) > 2 else ""] for p in self._pings] \
            + list(self.map.get("fnplaces", {}).get(fn, []))
        if places:
            for q in set(self._touched):
                q.places = places

    def _run(self, fn, seen, depth=0, only=None):
        if fn in seen or depth > 6:
            return
        seen.add(fn)
        touched = self._touched
        for op in self.map["funcs"].get(fn, []):
            kind = op[0]
            if kind == "exec":
                f = self.map["triggers"].get(op[1])
                if f:
                    self._run(f, seen, depth + 1, only)
            elif kind == "call":
                self._run(op[1], seen, depth + 1, only)
            elif only is not None and kind not in only:
                continue
            elif kind == "item":
                q = self._quest(op[1])
                if q is not None:
                    q.items.setdefault(op[2], [op[3], False])
            elif kind in ("idone", "iundone", "itext"):
                for q in self.quests.values():
                    if op[1] in q.items:
                        if kind == "itext":
                            q.items[op[1]][0] = op[2]
                        else:
                            q.items[op[1]][1] = kind == "idone"
                        touched.append(q)
                        break
            elif kind == "ping":
                self._pings.append((op[1], op[2], op[3] if len(op) > 3 else ""))
            elif kind == "ally":
                st = self.alliance.setdefault((op[1], op[2]), [False, False, False])
                for i, v in enumerate(op[3:6]):
                    if v is not None:
                        st[i] = v
            elif kind == "fog":
                if op[1] == "mask":
                    self.mask_off = not op[2]
            elif kind == "msg":
                head = norm(op[2])
                if "quest failed" in head:      # some maps mark a failed quest "completed"
                    for q in touched:
                        q.failed, q.done = True, False
            else:
                q = self._quest(op[1])
                if q is None:
                    continue
                q.news = time.time()
                touched.append(q)
                if kind == "disc":
                    q.known = True
                elif kind == "undisc":
                    q.known = False
                elif kind == "done":
                    q.done, q.known = True, True
                elif kind == "undone":
                    q.done = False
                elif kind == "fail":
                    q.failed, q.known = True, True
                elif kind == "unfail":
                    q.failed = False
                elif kind == "qtext":
                    q.desc = op[2]
                elif kind == "hide":
                    q.hidden = True
                elif kind == "show":
                    q.hidden = False

    def _generic(self, text):
        """A quest message on a map not in the catalog: title and objectives from its lines."""
        lines = [l.strip() for l in plain(text).split("\n") if l.strip()]
        if len(lines) < 2:
            return
        head = lines[0].lower()
        if not head.startswith(("main quest", "optional quest")):
            return
        title = lines[1]
        key = "msg:" + title.lower()
        q = self.quests.get(key) or next(
            (q for q in self.quests.values() if q.title.lower() == title.lower()), None)
        if q is None:
            q = self.quests[key] = Quest(key, title, "", head.startswith("main"), len(self.quests))
        q.known = True
        q.news = time.time()
        if "completed" in head:
            q.done = True
        if "failed" in head:
            q.failed = True
        for l in lines[2:]:
            if l.startswith("-"):
                t = l.lstrip("- ").strip()
                done = t.lower().endswith("(completed)")
                t = re.sub(r"\s*\(completed\)$", "", t, flags=re.I)
                # The quest's own objective of that text when the map's script made it.
                key = next((k for k, v in q.items.items() if v[0].lower() == t.lower()), t.lower())
                q.items.setdefault(key, [t, False])[1] = done or q.items[key][1]

    # ---------------------------------------------------------------- for the scanner
    def place_lists(self, q):
        """Where a quest is, best first, as the map's script tells: where its first open
        objective is completed (an area to enter, units to reach or kill), where the quest
        itself is completed, the places of the step the game showed last (its pings), every
        place its triggers name. Each a list of [x, y, ref]: ref is a preplaced unit
        (gg_unit_...), "type:xxxx" (every unit of a kind), "player:n" (that player's
        buildings) or "" (a fixed place)."""
        m = self.map or {}
        out = []
        open_ = [(k, t) for k, (t, d) in q.items.items() if not d]
        goal = next(((k, t) for k, t in open_ if not STANDING.search(t)), None)
        if goal:
            # The objective to work on: its own places only (none for "Construct a Barracks":
            # nothing of an enemy's to point at), not the pings of earlier steps.
            got = m.get("iplaces", {}).get(goal[0])
            return [got] if got else [], goal[1]
        if open_:
            return [], ""                 # only standing conditions left ("must survive")
        got = m.get("dplaces", {}).get(q.key)
        if got:
            out.append(got)
        if q.places:
            out.append(q.places)
        got = m.get("qplaces", {}).get(q.key)
        if got:
            out.append(got)
        return out, q.title

    def color_players(self, text):
        """Players the objective names by colour ("the green Undead base")."""
        t = text.lower()
        for word, c in COLOR_WORDS:
            if re.search(r"\b" + word + r"\b", t):
                return (self.map or {}).get("colors", {}).get(str(c)) or [c]
        return []

    def unit_kind(self, ref):
        """(tid, x, y) of a preplaced unit, as the map placed it."""
        u = self.map.get("units", {}).get(ref) if self.map else None
        return tuple(u) if u else None

    def objectives(self):
        """Known quests: open main quests, open optional ones, then finished ones."""
        with self.lock:
            qs = [q for q in self.quests.values() if q.known and not q.hidden]
        qs.sort(key=lambda q: (q.done or q.failed, not q.required, q.order))
        return qs

    @staticmethod
    def state(q):
        return "failed" if q.failed else "completed" if q.done else ""

    def line(self, q):
        """Short: "Main quest, Dying Wish: Deliver Mogrin's Report to Thrall"."""
        kind = "Main quest" if q.required else "Optional quest"
        st = self.state(q)
        items = list(q.items.values())
        open_ = [t for t, done in items if not done]
        text = f"{kind}, {q.title}"
        if st:
            return f"{text}, {st}"
        if open_:
            text += ": " + open_[0]
            if len(items) > 1:
                text += f", {len(items) - len(open_)} of {len(items)} done"
        return text

    def details(self, q):
        """All of it: kind, state, each objective done or not, and the description."""
        parts = [self.line(q)]
        for t, done in q.items.values():
            parts.append(f"{t}, {'done' if done else 'not done'}")
        if q.desc:
            parts.append(q.desc)
        return ". ".join(parts)
