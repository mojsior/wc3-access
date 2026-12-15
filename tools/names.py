import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
seen=set()
for a in objs(0x230da08):
    t=tid(P.u32(a+0x50))
    if not t or t in seen or not t[0].islower(): continue
    seen.add(t)
    print(t, repr(P.cstr(a+0x54,60)), hex(P.u32(a+0x884)), hex(P.u32(a+0x828)), P.u32(a+0x82c))
