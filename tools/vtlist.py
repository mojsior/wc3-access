"""vtlist.py RVA TEXTOFF : objects with this vtable and the C string their TEXTOFF points to"""
import sys,struct
rva=int(sys.argv[1],16); off=int(sys.argv[2],16); sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for a in P.find_all(struct.pack('<Q',B+rva),8):
    p=P.u64(a+off); t=P.cstr(p,60) if p and p>0x10000 else ''
    print(hex(a), repr(t))
