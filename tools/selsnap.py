"""selsnap.py save | diff : unit objects before / after a selection change"""
import sys,struct,pickle
cmd=sys.argv[1]; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/sel.pkl'
if cmd=='save':
    snap={}
    for a in objs(0x230da08):
        t=tid(P.u32(a+0x50))
        if t and t[0].islower(): snap[a]=(t,P.read(a,0x950))
    pickle.dump(snap,open(F,'wb')); print(len(snap))
else:
    snap=pickle.load(open(F,'rb'))
    from collections import Counter
    c=Counter(); ex={}
    for a,(t,d0) in snap.items():
        d1=P.read(a,0x950)
        for o in range(0,0x950,4):
            if d0[o:o+4]!=d1[o:o+4]:
                c[o]+=1; ex.setdefault(o,[]).append((t,d0[o:o+4].hex(),d1[o:o+4].hex()))
    for o,n in sorted(c.items()):
        if n<=3: print(f'+{o:03x} n={n}', ex[o][:3])
