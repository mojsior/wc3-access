import sys
args=sys.argv[1:]; sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
regs=P.regions(private_only=False)
for s in args:
    for enc in (s.encode(), s.encode('utf-16-le')):
        hits=P.find_all(enc,1,regs)[:12]
        print(enc[:24])
        for h in hits: print('  ',hex(h), P.read(h-16,64))
