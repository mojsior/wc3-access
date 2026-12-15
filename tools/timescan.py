import sys,struct,time
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
t=time.time(); regs=P.regions(); t1=time.time()
tot=sum(s for b,s in regs)
hits=objs(0x230da08,regs); t2=time.time()
from collections import Counter
c=Counter()
for h in hits:
    for b,s in regs:
        if b<=h<b+s: c[(b,s)]+=1;break
print(f'regions {len(regs)} {tot/1e6:.0f}MB in {t1-t:.2f}s, scan {t2-t1:.2f}s, hits {len(hits)}')
for (b,s),n in c.most_common(10): print(f'{b:x} {s/1e6:.1f}MB {n}')
