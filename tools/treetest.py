import sys,time
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
t=time.time(); Wd.full_search(); print('full',time.time()-t, len(Wd.things), 'trees',len(Wd.trees),'seen',len(Wd.trees_seen))
t=time.time(); Wd.quick_search(); print('quick',time.time()-t, len(Wd.trees))
print(Wd.known_trees()[:5])
