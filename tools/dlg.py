import sys,time
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
Wd.full_search()
t=time.time(); d=Wd.dialog_now(); print(time.time()-t)
for a,r,s in d: print(['%.3f'%x for x in r], repr(s))
