"""Campaign maps and unit data out of the player's own install, for the simulator (kept in a
cache folder of the developer's, never in the repository)."""
import json
import os
import re
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "src")
sys.path.insert(0, SRC)
GAME = r"C:\Program Files (x86)\Warcraft III"
MISSION = re.compile(r"^(Prologue|Human|Undead|Orc|NightElf)\w*\d\w*$")
FILES = ("war3map.j", "war3map.wts", "war3map.w3i", "war3map.w3u")


def _scan(args):
    ents, out = args
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    import campaign
    import mpq
    c = campaign.Casc(GAME)
    units, names = {}, {}
    for a, o, l in ents:
        try:
            h = c.head(a, o, l)
        except Exception:
            continue
        if h[:4] == b"MPQ\x1a":
            m = mpq.MPQ(c.read(a, o, l))
            j = m.read("war3map.j")
            if not j:
                continue
            d = os.path.join(out, "maps", f"{a}_{o}")
            os.makedirs(d, exist_ok=True)
            for f in FILES:
                b = m.read(f)
                if b is not None:
                    open(os.path.join(d, f), "wb").write(b)
        elif h[:4] == b"ID;P":
            d = c.read(a, o, l).decode("latin1")
            if '"isbldg"' in d[:6000] or '"movetp"' in d[:6000]:
                import buttons
                for tid, r in buttons._slk_rows(d).items():
                    u = units.setdefault(tid, {})
                    for k in ("isbldg", "movetp", "realHP", "HP"):
                        if k in r:
                            u[k] = r[k]
        elif h[:1] == b"[" or h[:3] == b"\xef\xbb\xbf" or h[:2] == b"//":
            raw = c.read(a, o, l)
            for f, mark in (("common.j", b"native CreateQuest "), ("Blizzard.j", b"function CreateQuestBJ takes")):
                if mark in raw and b"function InitCustomTriggers" not in raw:
                    open(os.path.join(out, f), "wb").write(raw)
            d = raw.decode("utf-8", "replace")
            if "\nName=" in d:
                for tid, body in re.findall(r"^\[(\w{4})\]\s*$(.*?)(?=^\[|\Z)", d, re.M | re.S):
                    n = re.search(r"^Name=(.+)$", body, re.M)
                    if n and not n.group(1).startswith("WESTRING"):
                        names.setdefault(tid, n.group(1).strip().strip('"'))
    return units, names


def extract(out):
    import campaign
    os.makedirs(out, exist_ok=True)
    t = time.time()
    ents = sorted(campaign.Casc(GAME).entries())
    parts = [(ents[i:i + 300], out) for i in range(0, len(ents), 300)]
    units, names = {}, {}
    with ProcessPoolExecutor(10) as ex:
        for u, n in ex.map(_scan, parts):
            for k, v in u.items():
                units.setdefault(k, {}).update(v)
            for k, v in n.items():
                names.setdefault(k, v)
    json.dump({"units": units, "names": names}, open(os.path.join(out, "units.json"), "w"))
    print(f"extracted in {time.time() - t:.0f} s: {len(units)} units, {len(names)} names")


def custom_units(w3u, wts):
    """{tid: (base tid, {mod id: value})} of a map's war3map.w3u."""
    out = {}
    if not w3u:
        return out
    ver, pos = struct.unpack_from("<I", w3u, 0)[0], 4
    try:
        for _ in range(2):
            n, = struct.unpack_from("<I", w3u, pos)
            pos += 4
            for _ in range(n):
                base, new = w3u[pos:pos + 4].decode("latin1"), w3u[pos + 4:pos + 8]
                pos += 8
                sets = 1
                if ver >= 3:
                    sets, = struct.unpack_from("<I", w3u, pos)
                    pos += 4
                mods = {}
                for _ in range(sets):
                    if ver >= 3:
                        pos += 4
                    k, = struct.unpack_from("<I", w3u, pos)
                    pos += 4
                    for _ in range(k):
                        mid, ty = w3u[pos:pos + 4].decode("latin1"), struct.unpack_from("<I", w3u, pos + 4)[0]
                        pos += 8
                        if ty == 3:
                            e = w3u.index(b"\0", pos)
                            v = w3u[pos:e].decode("utf-8", "replace")
                            pos = e + 1
                            m = re.match(r"TRIGSTR_(\d+)", v)
                            if m:
                                v = wts.get(int(m.group(1)), "")
                        else:
                            v, = struct.unpack_from("<i" if ty == 0 else "<f", w3u, pos)
                            pos += 4
                        pos += 4
                        mods[mid] = v
                tid = new.decode("latin1") if new != b"\0\0\0\0" else base
                out[tid] = (base, mods)
    except (struct.error, ValueError, IndexError):
        pass
    return out


def missions(out):
    """[(name, key)] of the campaign missions in the cache."""
    import campaign
    res = []
    for k in os.listdir(os.path.join(out, "maps")):
        d = os.path.join(out, "maps", k)
        wts = campaign._wts(open(os.path.join(d, "war3map.wts"), "rb").read().decode("utf-8", "replace")) \
            if os.path.exists(os.path.join(d, "war3map.wts")) else {}
        w3i = open(os.path.join(d, "war3map.w3i"), "rb").read()[:80]
        m = re.search(rb"TRIGSTR_(\d+)", w3i)
        n = wts.get(int(m.group(1)), "").strip() if m else ""
        if MISSION.match(n) and b"CreateQuestBJ" in open(os.path.join(d, "war3map.j"), "rb").read():
            res.append((n, k))
    return sorted(res)


if __name__ == "__main__":
    extract(sys.argv[1])
    print(len(missions(sys.argv[1])), "missions")
