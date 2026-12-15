import sys,struct,math
sys.argv=['x']
exec(open('tools/mem.py').read().split('if __name__')[0])
import numpy as np
cam=0x1af73939310
T=np.array(struct.unpack('<3f',P.read(cam+0xc0,12))); E=np.array(struct.unpack('<3f',P.read(cam+0x78,12)))
d=(T-E)/np.linalg.norm(T-E); r=np.array([1,0,0.]); u=np.cross(r,d)
print('T',T,'E',E,'up',u)
pts={'htow':(0x1af6fd0e018,(725,395)),'mine':(0x1af6fcc8be8,(490,105)),'pea':(0x1af6fd0e968,None)}
for k,(a,s) in pts.items():
    p=np.array(struct.unpack('<3f',P.read(a+0x888,12)))
    v=p-E; zc=v@d; xc=v@r; yc=v@u
    print(k,p,'ndc',xc/zc,yc/zc,'screen',s)
