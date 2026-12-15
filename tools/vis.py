import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
rows=[]
for a in objs(0x230da08):
    t=tid(P.u32(a+0x50))
    if t!='ngol': continue
    d=P.read(a,0x950); x,y=struct.unpack_from('<ff',d,0x888)
    rows.append(((x+1024)**2+(y-6912)**2, x,y,d))
rows.sort(key=lambda r:r[0])
near=rows[0][3]; far=[r[3] for r in rows[1:]]
for off in range(0,0x950,4):
    v=struct.unpack_from('<I',near,off)[0]
    fv=set(struct.unpack_from('<I',f,off)[0] for f in far)
    if v not in fv and len(fv)<=2:
        print(f'+{off:03x} near={v:x} far={",".join("%x"%x for x in fv)}')
