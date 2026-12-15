import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
hits=P.find_all(b'tlTL',4,limit=200000)
objs=[h-0x50 for h in hits if P.u64(h-0x50)==B+0x230da08]
print(len(objs))
for a in objs[:12]:
    d=P.read(a,0x210)
    p160=struct.unpack_from('<Q',d,0x160)[0]; q=P.read(p160,0x30)
    p40=struct.unpack_from('<Q',d,0x40)[0]; s=P.read(p40,0x200)
    fl=[(o,f) for o in range(0,0x200,4) for f in [struct.unpack_from('<f',s,o)[0]] if 300<abs(f)<9000]
    print(hex(a), d[0x4c:0x50].hex(), 'p160',hex(p160), struct.unpack_from('<2f',q,0x1c), 'sprite floats', [(hex(o),round(f)) for o,f in fl[:8]])
