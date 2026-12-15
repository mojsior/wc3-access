import sys,struct
a=int(sys.argv[1],16); sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
print(struct.unpack('<3f',P.read(a+0xc0,12)), struct.unpack('<3f',P.read(a+0x78,12)), P.f32(a+0x108))
