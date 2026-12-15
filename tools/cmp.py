import sys, struct
sys.argv=[sys.argv[0]]
exec(open('tools/mem.py').read().split('if __name__')[0])
objsl = objs(0x230da08)
rows=[]
for a in objsl:
    t = tid(P.u32(a+0x50)) or '?'
    if t[0] in 'A B Y L'.split() or t[0]=='A': continue
    d = P.read(a, 0x950)
    rows.append((t, a, d))
rows.sort()
want = ['hpea','htow','ewsp','etol','ngol','nftb','ngst','nfsp']
sel=[r for r in rows if r[0] in want]
seen=set(); pick=[]
for r in sel:
    if r[0] not in seen: seen.add(r[0]); pick.append(r)
print('off   '+' '.join(f'{r[0]:>9}' for r in pick))
for off in range(0x10, 0x950, 4):
    vals=[struct.unpack_from('<I', r[2], off)[0] for r in pick]
    if len(set(vals))>1 and max(vals) < 0x100000 :
        print(f'+{off:03x} '+' '.join(f'{v:>9x}' for v in vals))
