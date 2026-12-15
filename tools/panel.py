import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
sys.path.insert(0,'src')
import world
vt=struct.pack('<Q',B+0x23216b0)
for a in P.find_all(vt,8):
    r=struct.unpack('<4f',P.read(a+0x88,16))
    tp=P.u64(a+0x118); t=P.cstr(tp,60) if tp and tp>0x10000 else ''
    if not t.strip() or r==(0,0,0,0): continue
    d=P.read(a,0x130)
    words=' '.join(f'{struct.unpack_from("<I",d,o)[0]:x}' for o in (0x8,0x20,0x24,0x28,0x2c,0x30,0x38,0x48,0x4c,0x78,0x7c,0x80,0x84,0x98,0x9c,0xa0,0xa8,0xb0,0xb8,0xbc,0xc0,0x100,0x104,0x110,0x114,0x120,0x124))
    print(f'{a:x} {r[0]:.3f} {r[1]:.3f} {t[:28]!r:30} {words}')
