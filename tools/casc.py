"""Read Warcraft III Reforged's local CASC archive (Data\\data) without CascLib.

Only the game's files on disk are read; the game process is never touched.
File names are not resolved: every stored blob is classified by its first bytes,
and the campaign maps and map scripts are found by what is inside them.

    python tools/casc.py scan     # classify every blob -> data/casc/index.json
    python tools/casc.py dump     # write map archives, scripts and string tables to data/casc/
    python tools/casc.py grep TEXT

Storage format (CASC local, idx v7), as in StarCraft II Access:
  data/BBVVVVVVVV.idx: bucket BB, version V (newest wins). After a 0x20 byte
  header and an 8 byte block header come 18 byte entries: 9 bytes of encoding
  key, 5 bytes big-endian (archive number << 30 | offset), 4 bytes size.
  data/data.NNN at offset: 0x1E byte header, then a BLTE blob.
  BLTE: 'BLTE', u32 BE header size; 0 means one chunk, else 0x0F, u24 chunk
  count and per chunk u32 BE compressed size, u32 BE size, 16 byte MD5.
  Each chunk starts with a mode byte: N raw, Z zlib (E encrypted: skipped).
"""
import json
import os
import re
import struct
import sys
import zlib

GAME = r"C:\Program Files (x86)\Warcraft III"
DATA = os.path.join(GAME, "Data", "data")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "casc")


def idx_files():
    newest = {}
    for name in os.listdir(DATA):
        if name.endswith(".idx") and len(name) == 14:
            bucket, version = int(name[:2], 16), int(name[2:10], 16)
            if bucket not in newest or version > newest[bucket][0]:
                newest[bucket] = (version, name)
    return [os.path.join(DATA, n) for _, n in sorted(newest.values())]


def entries():
    """(ekey hex, archive, offset, size) for every stored blob."""
    seen = set()
    for path in idx_files():
        with open(path, "rb") as f:
            raw = f.read()
        size, = struct.unpack_from("<I", raw, 0x20)
        pos = 0x28
        end = min(len(raw), pos + size)
        while pos + 18 <= end:
            key = raw[pos:pos + 9]
            hi, lo = struct.unpack_from(">BI", raw, pos + 9)
            length, = struct.unpack_from("<I", raw, pos + 14)
            pos += 18
            packed = (hi << 32) | lo
            archive, offset = packed >> 30, packed & 0x3FFFFFFF
            if key in seen or length == 0:
                continue
            seen.add(key)
            yield key.hex(), archive, offset, length


_handles = {}


def _data(archive):
    f = _handles.get(archive)
    if f is None:
        f = _handles[archive] = open(os.path.join(DATA, f"data.{archive:03d}"), "rb")
    return f


def _chunk(chunk):
    mode = chunk[:1]
    if mode == b"N":
        return chunk[1:]
    if mode == b"Z":
        return zlib.decompress(chunk[1:])
    raise ValueError(f"chunk mode {mode!r}")


def read_blob(archive, offset, length, first_chunk_only=False):
    """The blob's bytes; with first_chunk_only, only its first chunk (reads little)."""
    f = _data(archive)
    f.seek(offset + 0x1E)
    if not first_chunk_only:
        blte = f.read(length - 0x1E)
    else:
        blte = f.read(min(length - 0x1E, 0x10000))
    if blte[:4] != b"BLTE":
        raise ValueError("not BLTE")
    header_size, = struct.unpack_from(">I", blte, 4)
    if header_size == 0:
        chunks = [len(blte) - 8 if not first_chunk_only else length - 0x1E - 8]
        pos = 8
    else:
        count = int.from_bytes(blte[9:12], "big")
        if first_chunk_only and len(blte) < 12 + count * 24:
            f.seek(offset + 0x1E)
            blte = f.read(min(length - 0x1E, 12 + count * 24 + 0x10000))
        chunks = [struct.unpack_from(">I", blte, 12 + n * 24)[0] for n in range(count)]
        pos = header_size
    if first_chunk_only:
        need = pos + chunks[0]
        if need > len(blte):
            f.seek(offset + 0x1E)
            blte = f.read(need)
        return _chunk(blte[pos:pos + chunks[0]])
    out = []
    for comp in chunks:
        out.append(_chunk(blte[pos:pos + comp]))
        pos += comp
    return b"".join(out)


def guess(head):
    """What kind of file a blob is, from its first bytes."""
    h = head.lstrip(b"\xef\xbb\xbf")[:65536]
    if h[:4] == b"HM3W":
        return "map"                 # a map archive (.w3m / .w3x): HM3W header, then an MPQ
    if h[:4] in (b"MPQ\x1a", b"MPQ\x1b"):
        return "mpq"
    if b"function main takes nothing returns nothing" in h or b"function InitCustomTriggers" in h \
            or b"CreateQuest" in h:
        return "jass"
    if b"function main()" in h or b"function InitCustomTriggers()" in h:
        return "lua"
    if re.match(rb"\s*STRING \d+", h):
        return "wts"                 # a map's string table (war3map.wts)
    return "other"


def scan():
    os.makedirs(OUT, exist_ok=True)
    found = []
    errors = 0
    for n, (key, archive, offset, length) in enumerate(entries()):
        try:
            kind = guess(read_blob(archive, offset, length, first_chunk_only=True))
        except Exception:
            kind = "error"
            errors += 1
        if kind != "other":
            found.append({"key": key, "a": archive, "o": offset, "n": length, "kind": kind})
        if n % 50000 == 0:
            print(n, flush=True)
    with open(os.path.join(OUT, "index.json"), "w") as f:
        json.dump(found, f)
    counts = {}
    for e in found:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    print(f"{n + 1} blobs, {errors} errors, kept {len(found)}: {counts}")


def dump():
    with open(os.path.join(OUT, "index.json")) as f:
        found = json.load(f)
    for e in found:
        sub = os.path.join(OUT, e["kind"])
        os.makedirs(sub, exist_ok=True)
        try:
            data = read_blob(e["a"], e["o"], e["n"])
        except Exception as ex:
            print("skip", e["key"], ex)
            continue
        ext = {"map": ".w3x", "mpq": ".mpq", "jass": ".j", "lua": ".lua", "wts": ".wts"}.get(e["kind"], ".bin")
        with open(os.path.join(sub, e["key"] + ext), "wb") as f:
            f.write(data)
    print(f"wrote {len(found)} files to {OUT}")


def grep(text):
    needle = text.encode("utf-8").lower()
    for sub in sorted(os.listdir(OUT)):
        folder = os.path.join(OUT, sub)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), "rb") as f:
                if needle in f.read().lower():
                    print(os.path.join(sub, name))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scan"
    if cmd == "scan":
        scan()
    elif cmd == "dump":
        dump()
    elif cmd == "grep":
        grep(" ".join(sys.argv[2:]))
