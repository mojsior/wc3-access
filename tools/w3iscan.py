"""w3iscan.py [filter] : every map archive in the install with its war3map.w3i camera bounds,
margins and playable size, next to the whole map's edges (as world.map_rect gives them).
Used to learn what part of a map the minimap shows."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("LOCALAPPDATA", os.environ.get("TEMP", "."))
import campaign
import mpq


def cstr(d, i):
    j = d.index(b"\0", i)
    return d[i:j].decode("utf-8", "replace"), j + 1


def w3i(d):
    """(version, name, camera bounds 8 floats, margins l r b t, playable w h)."""
    ver = struct.unpack_from("<i", d, 0)[0]
    i = 12 if ver < 28 else 28            # version, saves, editor (+ 4 game version ints)
    name, i = cstr(d, i)
    _, i = cstr(d, i)                     # author
    _, i = cstr(d, i)                     # description
    _, i = cstr(d, i)                     # suggested players
    cam = struct.unpack_from("<8f", d, i)
    i += 32
    marg = struct.unpack_from("<4i", d, i)
    i += 16
    pw, ph = struct.unpack_from("<2i", d, i)
    return ver, name, cam, marg, (pw, ph)


def w3e(d):
    """The whole map from the terrain file: (left, bottom, right, top)."""
    i = 9                                  # "W3E!", version, tileset
    i += 4                                 # custom tilesets flag
    n = struct.unpack_from("<i", d, i)[0]; i += 4 + 4 * n
    n = struct.unpack_from("<i", d, i)[0]; i += 4 + 4 * n
    w, h = struct.unpack_from("<2i", d, i); i += 8
    x, y = struct.unpack_from("<2f", d, i)
    return (x, y, x + 128 * (w - 1), y + 128 * (h - 1))


def main():
    flt = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    c = campaign.Casc(campaign.game_dir(None) if False else r"C:\Program Files (x86)\Warcraft III")
    seen = set()
    for archive, offset, length in c.entries():
        try:
            if c.head(archive, offset, length)[:4] != b"MPQ\x1a":
                continue
            a = mpq.MPQ(c.read(archive, offset, length))
            d = a.read("war3map.w3i")
            if not d:
                continue
            ver, name, cam, marg, play = w3i(d)
            e = a.read("war3map.w3e") or b""
            full = w3e(e) if e[:4] == b"W3E!" else None
            wts = (a.read("war3map.wts") or b"").decode("utf-8", "replace")
            if name.startswith("TRIGSTR_"):
                n = name[8:].lstrip("0") or "0"
                k = wts.find(f"STRING {n}\r\n") if f"STRING {n}\r\n" in wts else wts.find(f"STRING {n}\n")
                if k >= 0:
                    name = wts[wts.index("{", k) + 1:wts.index("}", k)].strip()
            if flt and flt not in name.lower():
                continue
            w = play[0] + marg[0] + marg[1]
            h = play[1] + marg[2] + marg[3]
            key = (name, cam, marg, play)
            if key in seen:
                continue
            seen.add(key)
            print(f"{name[:40]:40} v{ver} tiles {w}x{h} play {play[0]}x{play[1]} margins {marg} "
                  f"cam x {cam[0]:.0f}..{cam[2]:.0f} y {cam[1]:.0f}..{cam[3]:.0f} full {full}")
        except Exception as e:
            continue


main()
