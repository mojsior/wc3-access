import re,struct,sys
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for a in P.find_all(struct.pack('<Q',B+0x231a690),8):
    d=P.read(a,0x500)
    p=struct.unpack_from('<Q',d,0x4c8)[0]; t=P.cstr(p,60) if p and p>0x10000 else ''
    if d[0x150]&2==0: print(hex(a), hex(d[0x150]), repr(t), ['%.3f'%f for f in struct.unpack_from('<8f',d,0x60)])
