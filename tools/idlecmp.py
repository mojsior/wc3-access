import sys,struct,collections
sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); Wd=world.World(P); Wd.full_search()
W={b'hpea',b'opeo',b'uaco',b'ugho',b'ewsp'}
ws=[t for t in Wd.things if t.owner==0 and t.tid in W]
ds=[P.read(t.addr,0x950) for t in ws]
print([ (round(t.x),round(t.y)) for t in ws])
for o in range(0,0x950,4):
    vals=[d[o:o+4].hex() for d in ds]
    c=collections.Counter(vals)
    if len(c)==2 and sorted(c.values())==[1,len(ws)-1]:
        print(hex(o), vals)
