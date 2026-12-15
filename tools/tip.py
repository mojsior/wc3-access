import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for a in (0x1af753b3d50, 0x1af78288250):
    tp=P.u64(a+0x118); print(hex(a), P.cstr(tp,60) if tp else None, P.read(a+0x98,8).hex(), struct.unpack('<4f',P.read(a+0x88,16)))
