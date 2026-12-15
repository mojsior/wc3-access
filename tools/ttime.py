import sys,struct,time
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
vt=struct.pack('<Q',P.base+world.FONT_VT)
regs=P.regions(); hits=P.find_all(vt,8,regs)
for h in hits:
    for b,sz in regs:
        if b<=h<b+sz: Wd.font_regions.add((b,sz)); break
print(len(Wd.font_regions), sum(s for b,s in Wd.font_regions)/1e6,'MB')
for i in range(3):
    t=time.time(); x=Wd.texts_now(); print(len(x), time.time()-t)
import mouse
t=time.time(); mouse.move(2800,1700); print('move',time.time()-t)
