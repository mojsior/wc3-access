import sys, struct, pickle
sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/cam.pkl'
hits=pickle.load(open(F,'rb'))
from collections import Counter
regs=P.regions()
def reg(h):
    for b,s in regs:
        if b<=h<b+s: return b
c=Counter(reg(h) for h in hits)
for r,n in sorted(c.items(), key=lambda kv: kv[1])[:30]:
    hs=[h for h in hits if reg(h)==r][:4]
    print(f'region {r:x} n={n}', [ (f'{h:x}',)+struct.unpack('<ff',P.read(h,8)) for h in hs])
