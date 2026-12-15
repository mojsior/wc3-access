import sys,struct; sys.path.insert(0,'src')
import gamewin, gamemem, world as W, match
P=gamemem.Process(gamewin.game_pid()); w=W.World(P); w.full_search()
th=[t for t in w.snapshot() if t.owner==0 and t.kind!=W.KIND_ITEM]
army=[t for t in th if t.kind in (2,4,1) and t.tid not in match.WORKERS]
rest=[t for t in th if t not in army]
print('army', [t.name for t in army], 'rest', [t.name for t in rest])
A=[P.read(t.addr,0x8a0) for t in army]; R=[P.read(t.addr,0x8a0) for t in rest]
for off in range(0,0x8a0,1):
    av={a[off] for a in A}; rv={r[off] for r in R}
    if len(av)==1 and not (av & rv) and len(rv)<=2:
        print(hex(off), av, rv)
print('bits:')
for off in range(0,0x8a0):
    for b in range(8):
        m=1<<b
        aa=[bool(a[off]&m) for a in A]; rr=[bool(r[off]&m) for r in R]
        if all(aa) and not any(rr): print(' set in army only', hex(off), m)
        if not any(aa) and all(rr): print(' clear in army only', hex(off), m)
