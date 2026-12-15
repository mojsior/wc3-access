"""parentsnap.py save|diff FONTADDR : walk the parent chain (+0x110 is parent of a font) and snapshot each"""
import sys,struct,pickle
cmd,fa=sys.argv[1],int(sys.argv[2],16); sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin
P=gamemem.Process(gamewin.game_pid())
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/par.pkl'
chain=[fa]; a=fa
for _ in range(6):
    p=P.u64(a+0x110)
    if not p or p<0x10000: break
    chain.append(p); a=p
snap={a:P.read(a,0x400) for a in chain}
if cmd=='save':
    pickle.dump(snap,open(F,'wb')); print([hex(c) for c in chain], [hex((P.u64(c) or 0)-P.base) for c in chain])
else:
    old=pickle.load(open(F,'rb'))
    for a,d1 in snap.items():
        d0=old.get(a)
        if not d0: print('new',hex(a)); continue
        print(hex(a), hex((P.u64(a) or 0)-P.base), ' '.join(f'+{o:x}:{d0[o:o+4].hex()}>{d1[o:o+4].hex()}' for o in range(0,0x400,4) if d0[o:o+4]!=d1[o:o+4]))
