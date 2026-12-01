"""WSGUNS ground shell slots and movement, native integer world coordinates."""
from .mathbox import s16
from .space_shot import SpaceFireball
from . import space_math as sm

BUNKER_CAPS=(1,1,2,2,3,3,4,4,5,5,6,6)

def bunker_cap(hard):
    return BUNKER_CAPS[min(max(0,hard),len(BUNKER_CAPS)-1)]

def clamp(v,a,b):return max(a,min(b,v))

class GroundShot(SpaceFireball):
    def __init__(self,pos,mode,player,site_x=0,slot=0):
        # X is unwrapped for the host surface, other axes retain word arithmetic.
        self.pos=tuple(map(int,pos));self.mode=mode;self.slot=slot
        self.alive=True;self.timer=0x70
        dx=max(1,self.pos[0]-int(player[0]));dy=self.pos[1]-int(player[1])
        self.angle=min(255,abs(dy)*256//dx) if abs(dy)<dx else 0
        self.reverse=(site_x*dy>=0 and (abs(site_x)*2 & 255)>=self.angle)
        if self.reverse and mode.startswith('b'):
            self.mode='br' if mode=='bl' else 'bl'
    def center_at(self,rows,player):
        return sm.pre2(rows,tuple(int(a-b) for a,b in zip(self.pos,player)))
    def tick_ground(self,player,vy):
        x,y,z=self.pos;px,py,pz=map(int,player)
        if self.mode.startswith('w'):
            x-=0x100
            y+= {'wl':-0x100,'wr':0x100,'wf':0}[self.mode]
        else:
            # SLEWX + SLWYL/R, MOVBL/BR. Sign and asymmetrical slew follow source.
            left=self.mode=='bl'
            match=int(vy)+((-int(vy))>>3)
            if (left and match>=0) or (not left and match<0): y+=match
            hi=s16(x-px)>>8
            if hi>=0:x-=hi*4
            lateral=(max(0,s16(x-px))>>8)*self.angle
            if left:lateral=-lateral
            if self.reverse:lateral=-lateral
            err=py+lateral+(0x100 if left else -0x100)-y
            fast=(err>=0)==left
            y+=clamp(err>>(3 if fast else 5),-0x180,0x180)
            err=pz+0x100-z
            if err>=0:z+=min(0x200,err>>3)
        self.pos=(x,s16(y),s16(z))
    def draw_ground(self,dl,rows,player,frame):
        # Reuse source-space sparkler adapter with player-relative coordinates.
        rel=SpaceFireball(tuple(int(a-b) for a,b in zip(self.pos,player)))
        rel.alive=self.alive;rel.draw_source(dl,rows,frame)
