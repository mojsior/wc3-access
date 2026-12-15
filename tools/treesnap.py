"""treesnap.py save|diff : all tree objects, to find what changes when one is cut down"""
import sys,struct,pickle,collections
cmd=sys.argv[1]; sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/trees.pkl'
snap={a:P.read(a,0x210) for a in Wd.trees}
if cmd=='save': pickle.dump(snap,open(F,'wb')); print(len(snap))
else:
    old=pickle.load(open(F,'rb')); c=collections.Counter(); ex={}
    for a,d1 in snap.items():
        d0=old.get(a)
        if d0 is None: c['new']+=1; continue
        offs=tuple(o for o in range(0,0x210,4) if d0[o:o+4]!=d1[o:o+4] and o not in (0x4c,))
        if offs: c[offs]+=1; ex.setdefault(offs,(a,[(hex(o),d0[o:o+4].hex(),d1[o:o+4].hex()) for o in offs]))
    print('gone',len(set(old)-set(snap)))
    for k,n in c.most_common(10): print(n, ex.get(k))
