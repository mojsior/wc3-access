import sys,struct
sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P)
vt=struct.pack('<Q',P.base+world.FONT_VT)
for a in P.find_all(vt,8):
    r=struct.unpack('<4f',P.read(a+0x88,16)); tp=P.u64(a+0x118)
    t=P.cstr(tp,80) if tp and tp>0x10000 else ''
    if t.strip() and 0.15<r[1]<0.65 and 0.2<r[0]<0.5: print(f'{a:x} b={r[0]:.3f} l={r[1]:.3f} t={r[2]:.3f} r={r[3]:.3f} {t!r}')
