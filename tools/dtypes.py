import sys,struct,collections
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
hits=P.find_all(struct.pack('<Q',B+0x230da08),8,limit=300000)
c=collections.Counter(); ex={}
for a in hits:
    d=P.read(a,0x220)
    if len(d)<0x220: continue
    if struct.unpack_from('<Q',d,0x1b8)[0]!=B+0x2339558: continue
    tid=d[0x50:0x54][::-1]; c[tid]+=1; ex.setdefault(tid,a)
for t,n in c.most_common():
    a=ex[t]; p=P.u64(a+0x160); raw=P.read(p,0x100)
    import re
    strs=re.findall(rb'[ -~]{4,}',raw)
    print(t,n,hex(a),strs[:4])
