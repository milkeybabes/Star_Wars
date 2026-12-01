"""TCMES VWBNNR/SPMESS/VWSPMS and WSVROM banner vector definitions.
All artwork coordinates in native AVG units. The original perspective effect
uses an affine scale around a fixed vanishing point, not a 3D camera.
"""
from . import vg

# WSVROM SWST/SWSA/SWSR/SWWW/SWWA/SWRS: VOFFM, CXY, AON/AOFF/DROP.
# Coordinates are decimal, M=10, NOASPECT. 'd' gives the drop-line length.
LOGO = (
    ((-60,-129),(60,46), '112,46 112,33 98,33 d5 93,1 d3 75,1 d5 83,33 65,33 64,30 69,28 74,19 d5 72,11 d5 60,1 d3 10,1 d3 19,15 51,15 52,17 48,19 d1 43,28 d3 47,36 60,46'),
    ((18,-129),(38,46), '56,1 d3 40,1 d3 37,8 d4 20,8 d5 19,1 d5 3,1 d3 15,46 38,46 m27,34 d3 34,20 23,20 27,34'),
    ((55,-129),(15,46), '-13,46 d5 -4,1 13,1 d4 9,15 38,1 d3 72,1 d3 63,15 36,15 32,17 38,23 d2 33,34 15,46 m16,34 d2 22,30 23,28 19,23 6,23 2,34 16,34'),
    ((-95,-186),(45,54), 'd3 38,32 54,54 68,54 d3 61,32 78,54 92,54 d4 64,0 d6 40,0 d6 45,15 32,0 d6 8,0 d6 26,54 45,54'),
    ((-8,-186),(51,54), '64,0 d6 44,0 d6 41,8 d6 20,8 d6 14,0 d6 -8,0 d6 20,54 51,54 m34,42 d5 40,21 23,21 34,42'),
    ((41,-186),(41,54), '3,54 4,0 24,0 d6 22,18 56,0 d6 116,0 d6 128,12 d6 122,23 99,35 90,37 88,41 124,41 d4 116,54 76,54 66,44 d3 70,34 d4 89,23 d1 97,21 98,18 70,18 51,21 65,29 d2 61,42 41,54 m36,42 d3 46,36 47,32 39,29 18,29 17,42 36,42'),
)
CRAWL = (
    'OBI-WAN KENOBI IS GONE BUT HIS',
    'PRESENCE IS FELT WITHIN THE FORCE.',
    "THE EMPIRE'S DEATH STAR, UNDER THE",
    'COMMAND OF DARTH VADER, NEARS THE',
    'REBEL PLANET.  YOU MUST JOIN THE',
    'REBELLION TO STOP THE EMPIRE.',
    'THE FORCE WILL BE WITH YOU.',
    'ALWAYS',
)
ALARMS = (0x41,0x50,0x60,0x70,0x80,0x90,0xA0,0xB8)


def avg_scale(linear, binary):
    # Relative to VGSCAL=$7200. Linear DAC attenuation uses complement.
    return (256-linear)/256 * 2**(2-binary)


def draw_logo(dl, tick):
    if not 0 < tick < 0xF8:
        return
    scale=avg_scale(max(0x40,tick),3)
    bright=min(1,(0x18+3*tick)/255) if tick<0x40 else ((~tick+0x18)&255)/255
    for offset, initial, commands in LOGO:
        x,y=initial
        ox,oy=offset
        def point(px,py):
            return ((ox+px-initial[0])*10*scale,
                    vg.VGLIMT+(oy+py-initial[1])*10*scale)
        for op in commands.split():
            if op.startswith('d'):
                # DROP/RISE: blank down, then draw stepped intensity back up.
                n=int(op[1:]); total=5 if oy==-129 else 6
                for j in range(n,0,-1):
                    a,b=point(x,y-j),point(x,y-j+1)
                    dl.line(*a,*b,vg.BLUE,bright*(total-j+1)/total)
            else:
                blank=op.startswith('m')
                nx,ny=map(int,op.lstrip('m').split(','))
                if not blank:
                    dl.line(*point(x,y),*point(nx,ny),vg.BLUE,bright)
                x,y=nx,ny


def crawl_state(tick):
    """Replay SPMESS at 20 Hz: 8.8 scale increments, staggered alarms.
    Return (line index, scale word) for active messages. No render side effects.
    """
    sizes={}; speeds={}
    for frame in range(1,min(tick,0x200)+1):
        for i in list(sizes):
            if frame<0xE0:
                if frame>=0x40: sizes[i]+=speeds[i]
            elif frame<0x160:
                if i==0: speeds[i]=0x400
            else:
                sizes[i]+=speeds[i]
                if sizes[i]>=0xF000:
                    if i+1 in speeds: speeds[i+1]=0x400
                    del sizes[i]
        if frame in ALARMS:
            i=ALARMS.index(frame); sizes[i]=0; speeds[i]=0x100
    return tuple(sizes.items())


def draw_crawl(g,dl,tick):
    for i,word in crawl_state(tick):
        text=CRAWL[i]
        linear=(word>>8)&255
        scale=avg_scale(linear,1)
        # TSPMX centers each line with half-character width, plus four units.
        x=(-len(text)*12+4)*scale
        y=vg.VGLIMT-560*scale
        g.font.draw(dl,text,x,y,vg.GREEN,scale,((~linear+0x10)&255)/255)
