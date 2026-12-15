"""deadcmp.py LIVE DEAD... : offsets where LIVE differs from every DEAD and the DEAD agree"""
import sys,struct
a=[int(x,16) for x in sys.argv[1:]]; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
live=P.read(a[0],0x950); dead=[P.read(x,0x950) for x in a[1:]]
for o in range(0,0x950,4):
    l=live[o:o+4]; ds=[d[o:o+4] for d in dead]
    if all(d==ds[0] for d in ds) and ds[0]!=l:
        print(f'+{o:x} live={l.hex()} dead={ds[0].hex()}')
