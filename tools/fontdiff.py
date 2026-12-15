"""fontdiff.py save|diff : all font string objects' first 0x140 bytes"""
import sys,struct,pickle
cmd=sys.argv[1]; sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid())
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/fonts.pkl'
vt=struct.pack('<Q',P.base+world.FONT_VT)
if cmd=='save':
    addrs=P.find_all(vt,8)
    snap={a:P.read(a,0x140) for a in addrs}
    pickle.dump(snap,open(F,'wb')); print(len(snap))
else:
    snap=pickle.load(open(F,'rb'))
    for a,d0 in snap.items():
        d1=P.read(a,0x140)
        tp=struct.unpack_from('<Q',d1,0x118)[0]; t=P.cstr(tp,40) if tp>0x10000 else ''
        diffs=[o for o in range(0,0x140,4) if d0[o:o+4]!=d1[o:o+4]]
        if diffs and t.strip():
            print(f'{a:x} {t[:30]!r}', ' '.join(f'+{o:x}:{d0[o:o+4].hex()}>{d1[o:o+4].hex()}' for o in diffs))
