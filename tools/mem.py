"""Dev tool (read-only): python tools/mem.py <command> ...
  objs <vtable_rva>              objects with this vtable: addr, type id, x, y
  dump <addr> [n]                hex/float/pointer view
  find32 <hex> / findq <hex>     where a dword / qword is
  ptrs <addr> [range]            who points at addr (or into addr..addr+range)
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import gamemem
import gamewin

P = gamemem.Process(gamewin.game_pid())
B = P.base


def tid(v):
    s = struct.pack(">I", v)
    return s.decode("latin1") if all(48 <= c <= 122 for c in s) else None


def objs(vt_rva, regs=None):
    vt = struct.pack("<Q", B + vt_rva)
    out = []
    for a in P.find_all(vt, 8, regs):
        out.append(a)
    return out


def dump(a, n=0x100):
    d = P.read(a, n)
    for i in range(0, len(d), 16):
        parts = []
        for j in range(i, min(i + 16, len(d)), 4):
            v = struct.unpack_from("<I", d, j)[0]
            f = struct.unpack_from("<f", d, j)[0]
            t = tid(v)
            s = f"{v:08x}"
            if t:
                s += f"'{t}'"
            elif 0.01 < abs(f) < 1e6:
                s += f"({f:.2f})"
            parts.append(s)
        q = [struct.unpack_from("<Q", d, j)[0] for j in range(i, min(i + 16, len(d)) - 7, 8)]
        qs = " ".join(f"[rva {x - B:x}]" for x in q if B <= x < B + P.size)
        print(f"+{i:03x}: " + " ".join(parts) + ("  " + qs if qs else ""))


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "objs":
        for a in objs(int(sys.argv[2], 16)):
            v = P.u32(a + 0x50)
            print(f"{a:x} {tid(v) or v}")
    elif c == "dump":
        dump(int(sys.argv[2], 16), int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x100)
    elif c == "find32":
        for a in P.find_all(struct.pack("<I", int(sys.argv[2], 16)), 4)[:200]:
            print(f"{a:x}")
    elif c == "findq":
        for a in P.find_all(struct.pack("<Q", int(sys.argv[2], 16)), 8)[:200]:
            print(f"{a:x}")
    elif c == "ptrs":
        a = int(sys.argv[2], 16)
        rng = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0
        for base, size in P.regions():
            d = P.read(base, size)
            for i in range(0, len(d) - 7, 8):
                pass
        print("use ptrs.py")
