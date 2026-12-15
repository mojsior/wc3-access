import sys, struct
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
vt=struct.pack('<Q',B+0x23216b0)
for a in P.find_all(vt,8):
    tp=P.u64(a+0x118)
    txt=P.cstr(tp,80) if tp and tp>0x10000 else ''
    r=struct.unpack('<4f',P.read(a+0x88,16))
    if txt.strip():
        print(f'{a:x} {r[0]:.3f} {r[1]:.3f} {r[2]:.3f} {r[3]:.3f} {txt!r}')
