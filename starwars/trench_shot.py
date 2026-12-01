"""WSGUNS TGNBS, PANLIN, MOVPL/MOVPR and SLEWX.
Unwrapped longitudinal host coordinates preserve the source's word differences.
"""
from .mathbox import s16
from .space_shot import SpaceFireball
from . import space_math as sm

CAPS=(1,1,2,2,3,3,3,4)

def panel_cap(hard,port=False):
    return 6 if port else CAPS[min(7,max(0,hard))]

class PanelShot(SpaceFireball):
    def __init__(self,pos,side,slot):
        self.pos=tuple(map(int,pos));self.side=side;self.slot=slot
        self.alive=True;self.timer=0x40
    def tick_panel(self,player,hard):
        x,y,z=self.pos;px,py,pz=map(int,player)
        # SLEWX uses the high byte of signed forward separation.
        hi=s16(x-px)>>8
        if hi>=0:x-=hi*4
        dz=pz-z
        if dz>=0:z+=dz>>4
        target=py if hard>=1 else self.side*0x180
        dy=target-y
        if (self.side<0 and dy>=0) or (self.side>0 and dy<0):y+=dy>>4
        self.pos=(x,y,z)
    def center_at(self,rows,player):
        return sm.pre2(rows,tuple(int(a-b) for a,b in zip(self.pos,player)))
    def draw_panel(self,dl,rows,player,frame):
        p=SpaceFireball(tuple(int(a-b) for a,b in zip(self.pos,player)))
        p.alive=self.alive;p.draw_source(dl,rows,frame)
