import sys, struct, pickle
sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
F='C:/Users/sean/AppData/Local/Temp/claude/s/354873364289/scratchpad/cam.pkl'
hits=pickle.load(open(F,'rb')); keep=[]
for h in hits:
    x,y=struct.unpack('<ff',P.read(h,8))
    if x%16 or y%16: keep.append(h)
pickle.dump(keep,open(F,'wb')); print(len(keep))
for h in keep[:60]: print(f'{h:x}', struct.unpack('<ff',P.read(h,8)), f'rva {h-B:x}' if B<=h<B+P.size else '')
