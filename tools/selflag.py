"""selflag.py name : offsets where exactly one of my units of this name differs from all the others"""
import sys, collections
name=sys.argv[1]; sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); W=world.World(P); W.full_search()
us=[t for t in W.snapshot() if t.name==name and t.owner==0]
ds=[P.read(t.addr,0x950) for t in us]
for o in range(0,0x950,4):
    v=[d[o:o+4] for d in ds]; c=collections.Counter(v)
    if len(c)==2 and 1 in c.values():
        odd=[i for i,x in enumerate(v) if c[x]==1][0]
        print(hex(o), hex(us[odd].addr), v[odd].hex(), 'others', [x.hex() for x in c if c[x]>1][0])
