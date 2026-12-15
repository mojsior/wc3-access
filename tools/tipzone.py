import sys,struct,time
sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin,world,cardmenu
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
t=time.time(); Wd.full_search(); print('full',time.time()-t)
t=time.time(); tx=Wd.texts_now(); print('texts_now',time.time()-t,len(tx))
for a,r,s in tx:
    if cardmenu.tooltip_zone(r): print(f'{a:x} b={r[0]:.3f} l={r[1]:.3f} t={r[2]:.3f} r={r[3]:.3f} {s[:60]!r} +98={P.read(a+0x98,8).hex()}')
