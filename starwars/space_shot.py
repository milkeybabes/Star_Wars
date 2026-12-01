"""WSGUNS FRAGUN/MOVAM/VWGUN: player-relative space shells.
The sparkler artwork is still an approximation; motion and view checks are
source-based. No effect on ground/trench projectile behaviour.
"""
import math
from . import vg, space_math as sm
from .mathbox import s16

class SpaceFireball:
    def __init__(self,pos):
        self.pos=tuple(s16(v) for v in pos)
        self.timer=0x40
        self.alive=True
    def tick(self):
        self.timer-=1
        if self.timer<=0:
            self.alive=False
            return
        # MOVAM uses NEG followed by ASRD3, not the stale /4 comment.
        self.pos=tuple(s16(v+(s16(-v)>>3)) for v in self.pos)
    def center(self,rows):return sm.pre2(rows,self.pos)
    @staticmethod
    def visible(c):
        x,y,z=c
        return 1<x<=0x7f00 and abs(y)<x and abs(z)<x
    @staticmethod
    def hit(c,x,y):
        if not SpaceFireball.visible(c):return False
        q=sm.perspective(c)
        if q is None:return False
        r=128*min(0x7fff,(0x200<<14)//c[0])//0x4000+10
        dx,dy=abs(q[0]-x),abs(q[1]-y)
        return dx<=r and dy<=r and dx+dy<=r+r//2
    def draw_source(self,dl,rows,frame):
        if not self.alive:return
        c=self.center(rows)
        if not self.visible(c):return
        p=sm.perspective(c)
        if p is None:return
        r=max(3,min(400,128*512/c[0]))
        # Existing sparkler approximation, now on the same projection as its hit test.
        for i in range(8):
            a=frame*.13+i*math.tau/8
            rr=r if i%2==0 else r*.55
            dl.line(*p,p[0]+math.cos(a)*rr,p[1]+math.sin(a)*rr*vg.ASPECT,vg.RED if (i+frame//3)%2 else vg.WHITE,1.)
        pts=[(p[0]+math.cos(i*math.tau/8-frame*.09)*r*.75,p[1]+math.sin(i*math.tau/8-frame*.09)*r*.75*vg.ASPECT) for i in range(9)]
        dl.poly(pts,vg.RED if frame%4<2 else vg.YELLOW,.8)
