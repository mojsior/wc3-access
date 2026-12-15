import sys,struct
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
vt=struct.pack('<Q',P.base+world.FONT_VT)
Wd.font_regions=set()
regs=P.regions(); hits=P.find_all(vt,8,regs)
for h in hits:
    for b,sz in regs:
        if b<=h<b+sz: Wd.font_regions.add((b,sz)); break
for a,r,t in sorted(Wd.texts_now(), key=lambda e:(e[1][0],e[1][1])): print(f'{r[0]:.3f} {r[1]:.3f} {r[2]:.3f} {r[3]:.3f} {t[:50]!r} parent_vt={hex((P.u64(P.u64(a+0xd8) or 0) or 0)-P.base)}')
