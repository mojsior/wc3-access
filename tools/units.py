import sys, struct
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
extra=[int(a,16) for a in args]
for a in objs(0x230da08):
    t = tid(P.u32(a+0x50)) or '?'
    if t[0] in 'ABYL?': continue
    d=P.read(a,0x950)
    x,y=struct.unpack_from('<ff',d,0x888)
    own=struct.unpack_from('<I',d,0x1a4)[0]
    print(f'{a:x} {t} own={own:2} x={x:7.0f} y={y:7.0f} 850={struct.unpack_from("<I",d,0x850)[0]:x} 828={struct.unpack_from("<I",d,0x828)[0]:x} '+' '.join(f'{e:x}={struct.unpack_from("<I",d,e)[0]:x}' for e in extra))
