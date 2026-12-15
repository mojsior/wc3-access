import re,struct,sys
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
U={'Tips','Game Menu','End Game','Return to Game'}
objs=[]
for a in P.find_all(struct.pack('<Q',B+0x231a690),8):
    p=P.u64(a+0x4c8); t=P.cstr(p,60) if p and p>0x10000 else ''
    c=re.sub(r'\|[cC][0-9a-fA-F]{8}|\|[rR]','',t)
    objs.append((a,c,P.read(a,0x500)))
vis=[o for o in objs if o[1] in U]; hid=[o for o in objs if o[1] not in U and o[1] not in ('Save Game','Load Game','Options','Help')]
for off in range(0,0x500,1):
    vs={o[2][off] for o in vis}
    if len(vs)==1:
        v=vs.pop(); n=sum(1 for o in hid if o[2][off]==v)
        if n < len(hid)*0.15: print(f'+{off:x} shown={v:#x} hidden_same={n}/{len(hid)}')
for o in vis: print(hex(o[0]),o[1])
