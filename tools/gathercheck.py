"""gathercheck.py : my workers, busy flag, nearest mine and tree distance"""
import sys, math
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
th=Wd.snapshot(); me=Wd.local_player(th)
mines=[t for t in th if t.is_mine]
W={b'hpea',b'opeo',b'uaco',b'ugho',b'ewsp'}
for w in th:
    if w.owner!=me or w.tid not in W: continue
    m=min(mines,key=lambda t:t.dist(w.x,w.y))
    tr=min((math.hypot(v[1]-w.x,v[2]-w.y) for v in Wd.trees.values()),default=-1)
    print(w.name, 'busy' if w.busy else 'idle', round(w.x),round(w.y),'mine',round(m.dist(w.x,w.y)),'tree',round(tr), 'seen',w.seen)
