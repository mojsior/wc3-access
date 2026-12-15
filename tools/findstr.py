import sys
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
s=args[0].encode()
for enc in [b'\0'+s+b'\0']:
    for a in P.find_all(enc, 1)[:60]:
        a+=1
        print(f'{a:x}', P.read(a-16,48))
