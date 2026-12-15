import sys,struct
sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid())
vt=struct.pack('<Q',P.base+world.FONT_VT)
rows=[]
for a in P.find_all(vt,8):
    tp=P.u64(a+0x118); t=P.cstr(tp,50) if tp and tp>0x10000 else ''
    if not t.strip(): continue
    r=struct.unpack('<4f',P.read(a+0x88,16))
    par=P.u64(a+0xd8) or 0
    pv=P.read(par+0x100,2).hex() if par>0x10000 else '--'
    pvt=hex((P.u64(par) or 0)-P.base) if par>0x10000 else '--'
    rows.append((r[0],r[1],t,hex(par),pvt,pv))
for b,l,t,par,pvt,pv in sorted(rows):
    print(f'b={b:.3f} l={l:.3f} {pv} {pvt:>9} {par} {t[:40]!r}')
