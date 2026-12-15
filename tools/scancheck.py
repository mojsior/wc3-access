"""scancheck.py : every scanner category from the live game: order by distance from the main, fog flags"""
import sys
sys.argv=['x']; sys.path.insert(0,'src')
import gamewin, match, world as W
m=match.Match(gamewin.game_pid(), None)
m.world.full_search()
th=m.world.snapshot(); m.me=m.world.local_player(th)
halls=[t for t in th if t.owner==m.me and t.tid in match.TOWN_HALLS]
m.main=(halls[0].x,halls[0].y)
for _ in range(2): m._news() if m.known is not None else None; m.known={}
for ci,cat in enumerate(match.CATEGORIES):
    m.cat=ci; m.sub=0
    subs=m.refresh()
    for si,sub in enumerate(subs):
        m.sub=si; m.refresh()
        d=[e[1].dist(*m.main) for e in m.items]
        ok=all(a<=b+1e-6 for a,b in zip(d,d[1:]))
        bad=[e[1].name for e in m.items if e[1].owner not in (m.me, W.NEUTRAL_PASSIVE) and e[1].kind!=W.KIND_TREE and not e[1].is_mine and not e[1].seen and e[1].kind!=W.KIND_BUILDING]
        print(f"{cat}/{sub}: {len(m.items)} {'sorted' if ok else 'NOT SORTED'}{' UNSEEN '+str(bad) if bad else ''}")
        for i,e in enumerate(m.items[:4]): print('   ', m.label(e,i), int(d[i]))
