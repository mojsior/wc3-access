"""selfind.py save NAME | check NAME : find memory slots that hold the selected unit's address"""
import sys, struct, json, os
mode, name = sys.argv[1], sys.argv[2]; sys.argv=['x']; sys.path.insert(0,'src')
import gamemem,gamewin,world
P=gamemem.Process(gamewin.game_pid()); W=world.World(P); W.full_search()
t=[t for t in W.snapshot() if t.name==name and t.owner==0][0]
hits=P.find_all(struct.pack('<Q',t.addr),8)
f=os.path.join(os.environ.get('TEMP','.'),'selfind.json')
if mode=='save':
    json.dump(hits,open(f,'w')); print(name,hex(t.addr),len(hits),'slots')
else:
    old=json.load(open(f)); now=set(hits)
    same=[a for a in old if a in now]
    print(name,hex(t.addr),len(hits),'slots;', 'slots that switched:', [hex(a) for a in old if a in now][:20])
