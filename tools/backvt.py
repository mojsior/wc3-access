import sys,struct
a=int(sys.argv[1],16); n=int(sys.argv[2],16) if len(sys.argv)>2 else 0x1000; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
d=P.read(a-n,n+8)
for o in range(0,n+8,8):
    v=struct.unpack_from('<Q',d,o)[0]
    if B<=v<B+P.size: print(f'-{n-o:x} {hex(a-n+o)} rva {v-B:x}')
