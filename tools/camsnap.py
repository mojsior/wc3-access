"""Snapshot float pairs (x,y) inside the map; then filter by later snapshots.
  camsnap.py new x0 x1 y0 y1        keep pairs with x in [x0,x1], y in [y0,y1]
  camsnap.py keep x0 x1 y0 y1       of the saved ones, keep those now in the box
"""
import sys, struct, pickle, numpy as np
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/cam.pkl'
cmd=args[0]; x0,x1,y0,y1=map(float,args[1:5])
if cmd=='new':
    hits=[]
    for base,size in P.regions():
        d=P.read(base,size)
        n=len(d)//4
        a=np.frombuffer(d[:n*4],dtype=np.float32)
        okx=(a[:-1]>=x0)&(a[:-1]<=x1)&(a[1:]>=y0)&(a[1:]<=y1)
        for i in np.nonzero(okx)[0]:
            hits.append(base+int(i)*4)
    pickle.dump(hits,open(F,'wb')); print(len(hits))
else:
    hits=pickle.load(open(F,'rb')); keep=[]
    for h in hits:
        b=P.read(h,8)
        if len(b)<8: continue
        x,y=struct.unpack('<ff',b)
        if x0<=x<=x1 and y0<=y<=y1: keep.append(h)
    pickle.dump(keep,open(F,'wb')); print(len(keep))
    for h in keep[:40]: print(f'{h:x}', struct.unpack('<ff',P.read(h,8)))
