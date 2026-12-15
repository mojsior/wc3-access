"""A small MPQ (v1) reader for Warcraft III maps: files by name, zlib / bzip2 sectors.

    from mpq import MPQ
    m = MPQ(data)                      # the archive's bytes (from offset 0 or after HM3W)
    m.read("war3map.j")                # bytes, or None when the archive has no such file
"""
import bz2
import struct
import zlib


def _crypt_table():
    table = [0] * 0x500
    seed = 0x00100001
    for i in range(0x100):
        for j in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            hi = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            table[i + j * 0x100] = hi | (seed & 0xFFFF)
    return table


CRYPT = _crypt_table()


def hash_string(name, kind):
    seed1, seed2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in name.upper().replace("/", "\\"):
        v = ord(ch)
        seed1 = CRYPT[(kind << 8) + v] ^ ((seed1 + seed2) & 0xFFFFFFFF)
        seed2 = (v + seed1 + seed2 + (seed2 << 5) + 3) & 0xFFFFFFFF
    return seed1


def decrypt(data, key):
    out = bytearray()
    seed = 0xEEEEEEEE
    n = len(data) // 4
    words = struct.unpack(f"<{n}I", data[:n * 4])
    for w in words:
        seed = (seed + CRYPT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = w ^ ((key + seed) & 0xFFFFFFFF)
        key = ((((~key) << 0x15) + 0x11111111) | (key >> 0x0B)) & 0xFFFFFFFF
        seed = (v + seed + (seed << 5) + 3) & 0xFFFFFFFF
        out += struct.pack("<I", v)
    return bytes(out) + data[n * 4:]


class MPQ:
    def __init__(self, data):
        start = data.find(b"MPQ\x1a")
        if start < 0:
            raise ValueError("no MPQ header")
        self.d = data[start:]
        (_, hsize, _, _, shift, hpos, bpos, hcount, bcount) = struct.unpack_from("<4sIIHHIIII", self.d, 0)
        self.sector = 512 << shift
        ht = decrypt(self.d[hpos:hpos + hcount * 16], hash_string("(hash table)", 3))
        bt = decrypt(self.d[bpos:bpos + bcount * 16], hash_string("(block table)", 3))
        self.hashes = [struct.unpack_from("<IIHHI", ht, i * 16) for i in range(hcount)]
        self.blocks = [struct.unpack_from("<IIII", bt, i * 16) for i in range(bcount)]

    def _find(self, name):
        n = len(self.hashes)
        if not n:
            return None
        i = hash_string(name, 0) % n
        a, b = hash_string(name, 1), hash_string(name, 2)
        for _ in range(n):
            h1, h2, _, _, block = self.hashes[i]
            if block == 0xFFFFFFFF:
                return None
            if h1 == a and h2 == b and block < len(self.blocks):
                return self.blocks[block]
            i = (i + 1) % n
        return None

    @staticmethod
    def _unpack(chunk, size):
        if len(chunk) >= size:
            return chunk[:size]
        mask, body = chunk[0], chunk[1:]
        if mask & 0x10:
            body = bz2.decompress(body)
        if mask & 0x02:
            body = zlib.decompress(body)
        if mask & ~0x12:
            raise ValueError(f"compression {mask:#x} not supported")
        return body

    def read(self, name):
        blk = self._find(name)
        if blk is None:
            return None
        pos, csize, size, flags = blk
        if not flags & 0x80000000:
            return None
        raw = self.d[pos:pos + csize]
        key = None
        if flags & 0x10000:
            key = hash_string(name.replace("/", "\\").split("\\")[-1], 3)
            if flags & 0x20000:
                key = ((key + pos) ^ size) & 0xFFFFFFFF
        if flags & 0x100:
            raise ValueError("imploded files not supported")
        if not flags & 0x200:
            return decrypt(raw, key) if key is not None else raw[:size]
        if flags & 0x1000000:                  # one unit, not sectors
            body = decrypt(raw, key) if key is not None else raw
            return self._unpack(body, size)
        count = (size + self.sector - 1) // self.sector
        table = raw[:(count + 1) * 4]
        if key is not None:
            table = decrypt(table, (key - 1) & 0xFFFFFFFF)
        offs = struct.unpack(f"<{count + 1}I", table)
        out = []
        for i in range(count):
            chunk = raw[offs[i]:offs[i + 1]]
            if key is not None:
                chunk = decrypt(chunk, (key + i) & 0xFFFFFFFF)
            want = min(self.sector, size - i * self.sector)
            out.append(self._unpack(chunk, want))
        return b"".join(out)
