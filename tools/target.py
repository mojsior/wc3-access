"""target.py : for each of my workers, qwords in its object that point into known trees / mines / units"""
import sys,struct
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
objs={t.addr:('unit',t.name) for t in Wd.things}
objs.update({a:('tree',v[1],v[2]) for a,v in Wd.trees.items()})
me=0
W={b'hpea',b'opeo',b'uaco',b'ugho',b'ewsp'}
for t in Wd.things:
    if t.owner!=me or t.tid not in W: continue
    d=P.read(t.addr,0x950)
    hits=[]
    for o in range(0,0x950-8,8):
        v=struct.unpack_from('<Q',d,o)[0]
        for base_off in (0,):
            if v in objs and v!=t.addr: hits.append((hex(o),objs[v]))
    # also handles: dwords that look like small ids at a few offsets
    print(t.name, hex(t.addr), round(t.x), round(t.y), hits[:6])
