"""rangesnap.py save|diff ADDR... : snapshot 0x600 bytes from ADDR-0x300 for each"""
import sys,pickle
cmd=sys.argv[1]; addrs=[int(a,16) for a in sys.argv[2:]]; sys.argv=['x']
sys.path.insert(0,'src')
import gamemem,gamewin
P=gamemem.Process(gamewin.game_pid())
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/rng.pkl'
snap={a:P.read(a-0x300,0x600) for a in addrs}
if cmd=='save': pickle.dump(snap,open(F,'wb')); print('saved')
else:
    old=pickle.load(open(F,'rb'))
    for a in addrs:
        d0,d1=old[a],snap[a]
        print(hex(a), ' '.join(f'{o-0x300:+x}:{d0[o:o+4].hex()}>{d1[o:o+4].hex()}' for o in range(0,0x600,4) if d0[o:o+4]!=d1[o:o+4]))
