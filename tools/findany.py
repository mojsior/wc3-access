import sys
args=sys.argv[1:]; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
for s in args:
    for enc in (s.encode()+b'\0', s.upper().encode()+b'\0', s.encode('utf-16-le')):
        print(enc[:20], [hex(h) for h in P.find_all(enc,1)[:8]])
