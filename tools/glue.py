"""glue.py : objects of class 231a690; find fields that separate the shown F10 menu texts from hidden ones"""
import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
SHOWN={'Save Game','Load Game','Options','Help','Tips','End Game','Return to Game','Game Menu'}
objs=[]
for a in P.find_all(struct.pack('<Q',B+0x231a690),8):
    p=P.u64(a+0x4c8); t=P.cstr(p,60) if p and p>0x10000 else ''
    import re; c=re.sub(r'\|[cC][0-9a-fA-F]{8}|\|[rR]','',t)
    objs.append((a,c,P.read(a,0x500)))
vis=[o for o in objs if o[1] in SHOWN]; hid=[o for o in objs if o[1] and o[1] not in SHOWN]
print(len(objs),'objs',len(vis),'shown:',[o[1] for o in vis])
for off in range(0,0x500,4):
    vs={o[2][off:off+4] for o in vis}; hs={o[2][off:off+4] for o in hid}
    if len(vs)<=2 and not (vs & hs) and len(hid)>5:
        print(f'+{off:x} shown={[v.hex() for v in vs]} hidden sample={[h.hex() for h in list(hs)[:4]]} n_hidden_vals={len(hs)}')
