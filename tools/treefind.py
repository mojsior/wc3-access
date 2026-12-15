import sys,struct,collections
pat=sys.argv[1].encode(); sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
hits=P.find_all(pat,4,limit=200000)
print(len(hits),'hits')
# group by alignment within likely objects: look for a vtable pointer before each hit
c=collections.Counter()
ex={}
for h in hits[:20000]:
    d=P.read(h-0x100,0x100)
    for o in range(0,0x100,8):
        v=struct.unpack_from('<Q',d,o)[0]
        if B<=v<B+P.size:
            k=(0x100-o, v-B); c[k]+=1; ex.setdefault(k,h)
for k,n in c.most_common(12): print(f'vt at hit-{k[0]:#x} rva {k[1]:x}: {n}  e.g. {ex[k]:#x}')
