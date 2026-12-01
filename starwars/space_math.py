"""Space-stage mathbox adapter: PRE2, SQA, OBJCEN, POSTADD/PERS.
Source: SWMP.MAC, WSMAIN.MAC S2VW and WSOBJ.MAC.
Coordinates at the model centre are half relative world coordinates;
model vertices are added in mathbox units (not halved again).
"""
from .mathbox import mac_q14, s16
from . import vg


def pre2(rows, relative):
    half=tuple(s16(v)>>1 for v in relative)
    return tuple(mac_q14(tuple((half[j],rows[j][i]) for j in range(3))) for i in range(3))


def squares(p):
    return tuple((v*v)>>14 for v in p)


def distance_sq(p):
    if any(not -0x4000 <= v < 0x4000 for v in p): return None
    return sum(squares(p))


def in_view(p):
    x,y,z=p
    xx,yy,zz=squares(p)
    return 0x10 < x <= 0x7f00 and yy<xx and zz<xx


def perspective(p):
    x,y,z=p
    if x<=0x10: return None
    # IMATH sets dividend $0200; reciprocal is Q14. Saturation is
    # approximate until the divider is checked against MAME.
    q=min(0x7fff,(0x200<<14)//x)
    return ((y*q)>>14, ((z*q)>>14)+vg.VGOFFY)


def hit_size(p):
    return (80*min(0x7fff,(0x200<<14)//max(1,p[0])))//0x4000+10


def draw_model(dl,model,center,ship_rows,view_rows,color,bright):
    # CONCAT then POSTADD: rotate each model vertex by concatenated basis,
    # add already transformed centre; the source's Y and Z use same divider.
    matrix=tuple(tuple(mac_q14(tuple((ship_rows[k][i],view_rows[k][j]) for k in range(3))) for i in range(3)) for j in range(3))
    projected=[]
    for vertex in model.pts:
        p=tuple(center[i]+mac_q14(tuple(zip(vertex,matrix[i]))) for i in range(3))
        projected.append(perspective(p))
    cur=None
    for op,i,_ in model.ops:
        if i>=len(projected):continue
        p=projected[i]
        if op=='L' and cur is not None and p is not None:
            seg=vg.clip_line(*cur,*p,-510,510,-612,600)
            if seg:dl.line(*seg,color,bright)
        cur=p
