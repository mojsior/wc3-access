import sys, struct
args=sys.argv[1:]; sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
for t in args:
    a=int(t,16)
    print('==',t)
    for p in P.find_all(struct.pack('<Q',a),8)[:20]:
        print(f'  {p:x}')
