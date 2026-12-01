"""Native vector paths from WSVROM VGSITE/VGSTTR/VGSTBR/VGSTBM.
Left guns mirror the right-gun definitions. CXY establishes the assembler's
relative-vector origin, not a visible move. Coordinates use M.=10, NOASPECT.
"""
from . import vg
from .yoke import cockpit_shift

TOP = [
(vg.BLUE, [(0,3),(-7,3),(-9,1),(0,1)]),
(vg.BLUE, [(-9,1),(-9,-1),(0,-1)]),
(vg.BLUE, [(-9,-1),(-7,-3),(0,-3)]),
(vg.RED, [(-8,-2),(-10,-2),(-11,-1),(-9,-1)]),
(vg.RED, [(-11,-1),(-11,1),(-9,1)]),
(vg.RED, [(-11,1),(-10,2),(-8,2)]),
(vg.RED, [(-6,3),(-7,5),(-10,7),(-16,7),(-16,6),(-14,5),(-13,3),(-13,-3),(-14,-5),(-16,-6),(-16,-7),(-10,-7),(-7,-5),(-6,-3)]),
(vg.RED, [(-7,-5),(-13,-5),(-16,-7)]),
(vg.RED, [(-13,-5),(-12,-3),(-12,3),(-13,5),(-7,5)]),
(vg.RED, [(-13,5),(-16,7)]),
(vg.BLUE, [(-13,1),(-18,1),(-19,0),(-18,-1),(-13,-1)]),
(vg.BLUE, [(-13,0),(-19,0)])]
BOTTOM = [
(vg.BLUE, [(0,1),(-5,4),(-7,4),(-9,2),(-9,0),(-7,-2),(0,-6)]),
(vg.BLUE, [(0,-5),(-9,0)]),
(vg.BLUE, [(-9,2),(0,-3)]),
(vg.BLUE, [(0,0),(-7,4)]),
(vg.RED, [(-7,4),(-10,4),(-11,3),(-11,1),(-10,0),(-8,-1)]),
(vg.RED, [(-9,0),(-11,1)]),
(vg.RED, [(-11,3),(-9,2)]),
(vg.RED, [(-8,3),(-10,4)]),
(vg.RED, [(-6,4),(-6,6),(-7,8),(-10,10),(-16,10),(-16,9),(-14,8),(-13,6),(-13,0),(-14,-2),(-16,-3),(-16,-4),(-10,-4),(-7,-2),(-13,-2),(-16,-4)]),
(vg.RED, [(-13,-2),(-12,0),(-12,6),(-13,8),(-16,10)]),
(vg.RED, [(-13,8),(-7,8)]),
(vg.BLUE, [(-13,5),(-17,7),(-19,7),(-19,6),(-18,5),(-13,2)]),
(vg.BLUE, [(-13,3),(-19,6)]),
(vg.BLUE, [(-18,7),(-13,4)])]
NOSE = [
(vg.BLUE, [(-12,-3),(-10,3),(-8,5),(-5,7),(-3,9),(3,9),(5,7),(8,5),(10,3),(12,-3)]),
(vg.BLUE, [(9,-3),(7,3),(3,7),(-3,7),(-7,3),(-9,-3)]),
(vg.RED, [(-7,-3),(-4,6)]),
(vg.RED, [(4,7),(7,-3)]),
(vg.RED, [(9,4),(7,7),(4,11),(2,13),(3,9)]),
(vg.RED, [(2,13),(-2,13),(-3,9)]),
(vg.RED, [(-2,13),(-4,11),(-7,7),(-9,4)])]


def draw_cockpit(dl,x,y):
    dx,dy = cockpit_shift(x,y)
    def part(paths,bx,by,cx,cy,mirror=1):
        for color,points in paths:
            dl.poly([(bx+dx+mirror*(px-cx)*10,by+dy+(py-cy)*10) for px,py in points],color)
    for side in (-1,1):
        part(TOP,480*side,vg.VGOFFY,-10,0,side)
        part(BOTTOM,480*side,vg.VGLIMB,-10,3,side)
    part(NOSE,0,vg.VGLIMB,0,7)


def draw_sight(dl,x,y,color=vg.TURQ):
    for sx in (-1,1):
        for sy in (-1,1):
            dl.poly([(x+sx*a*10,y+sy*b*10) for a,b in [(1,1),(2,3),(2,2),(3,2),(1,1)]],color)


def laser_origins(pair,x,y):
    dx,dy = cockpit_shift(x,y)
    side = -1 if pair else 1
    return [(side*390+dx,vg.VGOFFY+dy),(side*395+dx,vg.VGLIMB+35+dy)]
