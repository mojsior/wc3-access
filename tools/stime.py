import sys,time
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
t=time.time(); Wd.full_search(); print('full',time.time()-t, len(Wd.things), len(Wd.font_regions), Wd.camera_addr)
t=time.time(); Wd.quick_search(); print('quick',time.time()-t, len(Wd.things))
