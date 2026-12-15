import sys,struct
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for a in objs(0x232cd78):
    print(f'{a:x}', struct.unpack('<3f',P.read(a+0xc0,12)), struct.unpack('<3f',P.read(a+0x78,12)))
