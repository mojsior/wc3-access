"""projtest.py x y [z]: where the mod would click for a world point now, and the camera"""
import sys, types
args=[float(a) for a in sys.argv[1:]]; sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world,match
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
d=types.SimpleNamespace(world=Wd)
for n in ('_screen','project','ground_z'):
    setattr(d,n,types.MethodType(getattr(match.Match,n),d))
cam=Wd.camera(); print('camera target',[round(v) for v in cam[0]],'eye',[round(v) for v in cam[1]])
x,y=args[0],args[1]
z=args[2] if len(args)>2 else d.ground_z(x,y)
print('z',round(z),'screen',[round(v) for v in d.project(x,y,z+40)])
