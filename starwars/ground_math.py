"""Ground projection / collision adapter (WSGRND GDVIEW, GRLZIN/GRLZCL,
WSOBJ BJGPNT/BJGDRW). AVG divider and near clipping remain approximations.
"""
from . import vg
from .mathbox import mac_q14, s16


def scale_byte(depth):
    return ((depth >> 8) << 2) & 255


def vector_scale(depth):
    return (256-scale_byte(depth))/256


def base_brightness(depth):
    # GDVIEW: COMA; LDB #40; MUL; ADDA #40.
    return (0x40+((255-scale_byte(depth))*0x40 >> 8))/127


def unroll_site(rows,x,y):
    # GRLZIN: transpose U1, transform (0,LZ.CX,LZ.CY) using PSUB.
    y=int(y-vg.VGOFFY);x=int(x)
    return tuple(mac_q14(((x,rows[i][1]),(y,rows[i][2]))) for i in (1,2))


def ground_hit(kind, alive, depth, lateral, altitude, aim):
    """GRLZCL: rectangular projected ground object envelope; distinguish
    shaft splash from destructible bunker or tower top. Coordinates are
    unrolled screen units with VGOFFY removed. depth is PRE2 half-world X.
    """
    if not 0x100 <= depth < 0x3c00 or (kind=='bunker' and not alive):
        return None
    reciprocal=min(0x7fff,(0x200<<14)//(2*depth))
    def mul(a,q):return (a*q)>>14
    cy=mul(s16(lateral),reciprocal);cz=mul(-int(altitude),reciprocal)
    q=max(0,reciprocal-0x100)
    radius=mul((7 if kind=='bunker' else 4)*120*2,q)
    height=mul((6 if kind=='bunker' else 0x58)*120*2,q)
    ay,az=aim
    if abs(ay-cy)>radius+10 or not 0<=az-cz<=height:return None
    if kind=='bunker':return 'bunker'
    if az+10-cz>=mul(0x52*120*2,q):return kind if alive else None
    return 'shaft'


def draw_ground_model(dl,model,cam,pos,depth,top_color,base_color):
    # PLOT 0 positions the beam before MOVD M.GDSC. Subsequent vector
    # deltas (not the centre) are scaled by the AVG's linear scale byte.
    center=cam.world_to_screen(pos)
    if center is None:return
    sc=vector_scale(depth)
    verts=[cam.to_cam(tuple(pos[i]+2*p[i] for i in range(3))) for p in model.pts]
    cur=None
    near=60.0 # same host near plane as existing GroundCamera
    def project(p):
        a,b=cam.proj(p)
        return center[0]+(a-center[0])*sc,center[1]+(b-center[1])*sc
    for op,idx,tag in model.ops:
        if idx>=len(verts):continue
        nxt=verts[idx]
        if op=='L' and cur is not None:
            a,b=cur,nxt
            if a[0]>near or b[0]>near:
                if min(a[0],b[0])<=near:
                    t=(near+1-min(a[0],b[0]))/abs(b[0]-a[0])
                    lo,hi=(a,b) if a[0]<b[0] else (b,a)
                    m=tuple(lo[i]+(hi[i]-lo[i])*min(1,t) for i in range(3))
                    if a[0]<b[0]:a=m
                    else:b=m
                if a[0]>near and b[0]>near:
                    seg=vg.clip_line(*project(a),*project(b),-510,510,-612,600)
                    if seg:
                        color=top_color if tag=='top' else base_color
                        dl.line(*seg,color, .8 if top_color==vg.RED and tag=='top' else 1 if tag=='top' else base_brightness(depth))
        cur=nxt
