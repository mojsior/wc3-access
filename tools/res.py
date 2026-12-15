import sys, struct
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
# dwords: gold then lumber within 0x40 bytes
g,l = int(args[0]), int(args[1])
for base,size in P.regions():
    d=P.read(base,size)
    pat=struct.pack('<I',g)
    i=d.find(pat)
    while i>=0:
        if i%4==0:
            w=d[i:i+0x80]
            for k in range(4,0x80,4):
                if w[k:k+4]==struct.pack('<I',l):
                    print(f'{base+i:x} lumber at +{k:x}')
        i=d.find(pat,i+1)
