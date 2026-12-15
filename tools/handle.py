import sys,struct
pairs=[(int(a,16),int(b,16)) for a,b in (x.split(',') for x in sys.argv[1:])]; sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
objs=[(t.addr,t.name,round(t.x),round(t.y)) for t in Wd.things]+[(a,'tree',round(v[1]),round(v[2])) for a,v in Wd.trees.items()]
for a0,b0 in pairs:
    pat=struct.pack('<II',a0,b0)
    hits=P.find_all(pat,4,limit=50)
    print(hex(a0),hex(b0),len(hits))
    for h in hits:
        own=[(h-o[0],o) for o in objs if 0<=h-o[0]<0x950]
        print('  ',hex(h), own[:1])
