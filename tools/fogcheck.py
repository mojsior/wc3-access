"""fogcheck.py : known() on real enemy objects out of sight: last seen name and place, never the live ones"""
import sys
sys.argv=['x']; sys.path.insert(0,'src')
import gamewin, match, world as W
m=match.Match(gamewin.game_pid(), None)
m.world.full_search()
th=m.world.snapshot(); m.me=m.world.local_player(th)
foes=[t for t in th if t.owner<24 and t.owner!=m.me]
b=next(t for t in foes if t.kind==W.KIND_BUILDING and not t.seen)
u=next(t for t in foes if t.kind!=W.KIND_BUILDING and not t.seen)
print('live building:', b.name, round(b.x), round(b.y), 'seen', b.seen)
# as if seen earlier as a smaller hall, somewhere it no longer is
m.last_seen[b.addr]=W.Thing(b.addr,b.tid,'Old Hall',b.owner,b.kind,b.x,b.y,b.z,True)
k=m.fog_view(b); print(' known ->', k.name, round(k.x), round(k.y), 'seen', k.seen)
print('live unit:', u.name, round(u.x), round(u.y), 'seen', u.seen)
m.last_seen[u.addr]=W.Thing(u.addr,u.tid,u.name,u.owner,u.kind,u.x+1000,u.y,u.z,True)
k=m.fog_view(u); print(' known ->', k.name, round(k.x), round(k.y), 'seen', k.seen)
# never seen at all: stays as the pick was (no live read)
v=next(t for t in foes if t.kind!=W.KIND_BUILDING and not t.seen and t.addr!=u.addr)
fake=W.Thing(v.addr,v.tid,v.name,v.owner,v.kind,0.0,0.0,0.0,True)
k=m.fog_view(fake); print('never stored, pick at 0,0 ->', round(k.x), round(k.y), 'seen', k.seen, '(live at', round(v.x), round(v.y), ')')
mine=[t for t in th if t.owner==m.me][0]; k=m.fog_view(mine); print('mine:', k.name, 'seen', k.seen)
