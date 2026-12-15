import sys
addrs=[int(a,16) for a in sys.argv[1:]]; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for a in addrs: print(hex(a), hex((P.u64(a) or 0)-B))
