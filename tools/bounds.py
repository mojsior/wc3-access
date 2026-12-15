import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
import numpy as np
seen=0
for base,size in P.regions(private_only=False):
    d=P.read(base,size); n=len(d)//4
    a=np.frombuffer(d[:n*4],dtype=np.float32)
    m=(a[:-3]<-6000)&(a[:-3]>-9000)&(a[1:-2]<-6000)&(a[1:-2]>-9000)&(a[2:-1]>6000)&(a[2:-1]<9000)&(a[3:]>6000)&(a[3:]<9000)
    for i in np.nonzero(m)[0][:50]:
        ad=base+int(i)*4
        print(f'{ad:x}', ('rva %x'%(ad-B)) if B<=ad<B+P.size else '', struct.unpack('<4f',P.read(ad,16)))
        seen+=1
print(seen)
