import sys,struct
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
Wd.full_search()
cam=Wd.camera()
print('camera',cam and [round(v) for v in cam[1][:2]])
seen=[(round(v[1]),round(v[2])) for a,v in Wd.trees.items() if a in Wd.trees_seen]
print('trees seen',len(seen), seen[:30])
print('units seen', [(t.name,round(t.x),round(t.y)) for t in Wd.things if t.seen and t.owner!=0][:20])
