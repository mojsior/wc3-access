import sys,struct,time
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
regs=P.regions()
vt=struct.pack('<Q',B+0x23216b0)
hits=P.find_all(vt,8,regs)
fr=set()
for h in hits:
    for b,s in regs:
        if b<=h<b+s: fr.add((b,s)); break
print(len(hits),'fonts in',len(fr),'regions',sum(s for b,s in fr)/1e6,'MB')
t=time.time(); P.find_all(vt,8,list(fr)); print('quick',time.time()-t)
