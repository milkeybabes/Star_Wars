"""WSBASE BSVBOT/BSVSID/BSVFAR geometry. Open top, no transverse floor ribs."""
from . import vg

# TBSBL: two upper edges and four longitudinal floor lines.
BOTTOM_LINES = ((-0x400,0),(0x400,0),(-0x400,-0x1000),
                (-0x200,-0x1000),(0x200,-0x1000),(0x400,-0x1000))
# TBSBF: far end is a U, not a closed rectangle.
FAR_POINTS = ((-0x400,0),(-0x400,-0x1000),(0x400,-0x1000),(0x400,0))
VIEW=0x7000


def draw_structure(dl, cam, x, end, segments):
    far=min(end,x+VIEW)
    if far<=x:return
    _,py,pz=cam.pos
    for y,z in BOTTOM_LINES:
        # BSVBOT clips against the 45-degree field at the near endpoint.
        near=x+max(0x200,abs(y-py),abs(z-pz))
        if near<far:
            cam.line_world(dl,(far,y,z),(near,y,z),vg.GREEN,.875)
    # BSVSDW: near wedge truncation and vertical wall lines only.
    for loc,_ in segments:
        dx=loc-x
        if dx<=0 or loc>=far:continue
        z=max(-0x1000,pz-2*dx) if dx<0x800 else -0x1000
        for y in (-0x400,0x400):
            if abs(y-py)<=dx:
                cam.line_world(dl,(loc,y,z),(loc,y,0),vg.GREEN,.75)
    for (y,z),(yy,zz) in zip(FAR_POINTS,FAR_POINTS[1:]):
        cam.line_world(dl,(far,y,z),(far,yy,zz),vg.GREEN,.625)
    # BSVEND: once the actual end is in range, its upper edge is green.
    if end<=x+VIEW:
        cam.line_world(dl,(end,-0x400,0),(end,0x400,0),vg.GREEN,1.0)
