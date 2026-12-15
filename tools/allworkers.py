"""allworkers.py : every player's gatherers: busy flag, distance to the nearest mine / tree, hidden flag"""
import sys, math, struct
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
th=Wd.snapshot()
mines=[t for t in th if t.is_mine]
covers=[t for t in th if t.tid in (b'egol',b'ugol')]
G={b'hpea',b'opeo',b'uaco',b'ugho',b'ewsp'}
for w in th:
    if w.tid not in G: continue
    m=min(mines,key=lambda t:t.dist(w.x,w.y))
    tr=min((math.hypot(v[1]-w.x,v[2]-w.y) for v in Wd.trees.values()),default=-1)
    d=P.read(w.addr,0x30)
    print(w.owner, w.name, 'busy' if w.busy else 'idle', round(w.x),round(w.y),'mine',round(m.dist(w.x,w.y)),'tree',round(tr),'flags',hex(struct.unpack_from('<I',P.read(w.addr+0x1a8,4))[0]))
print('all', sorted({(t.owner,t.name) for t in th if t.owner<24}))
