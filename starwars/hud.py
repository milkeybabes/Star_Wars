"""Shared gameplay instrument artwork: VGTITL, VWMES, VWGAS, GA1..GA9.
Coordinates are vector-generator units, not window pixels.
"""
from . import vg


def gauge_color(n):
    return vg.GREEN if n >= 5 else vg.YELLOW if n >= 3 else vg.RED


def gauge(dl, n, color, *, diagonal=True, upright=True, base=True, reveal=None):
    """WSVROM GA/GSU/GSB: two mirrored halves, M=10, ASPECT=3/2."""
    n = max(0, min(9, n))
    if not n:
        return
    for side in (-1, 1):
        x = side * n * 30
        y = vg.VGRW0
        if diagonal:
            dl.line(0, y, x, y - 15*n, color)
        if upright:
            dl.line(x, y - 15*n, x, y, color)
        if base:
            for i in range(n-1, -1, -1):
                if reveal is not None and (i*2+1)>reveal: continue
                dl.line(side*30*(i+1), y, side*30*i, y, color)
                if i:
                    h = 6 if i == 6 else 3 if i == 3 else 1
                    if reveal is None or i*2 <= reveal:
                        dl.line(side*30*i, y-15*h, side*30*i, y, color)


def digits(font, dl, number, slots, x, y, col, b=1.0, commas=True):
    # VW8DIG/VW6DIG: suppressed zeroes occupy the same space as blank glyphs.
    # At least two score digits, and one digit for the wave number.
    s=str(max(0,number)).zfill(2 if commas and slots==8 else 1)
    s=' ' * max(0,slots-len(s)) + s
    seen=False
    for i,c in enumerate(s):
        x=font.draw(dl,c,x,y,col,b=b)
        if c!=' ': seen=True
        if commas and seen and (len(s)-i-1) in (3,6):
            x=font.draw(dl,',',x,y,col,b=b)
    return x


def draw_hud(g, dl, wave_label=True):
    f=g.font
    f.draw(dl,'SCORE',-408,vg.VGRW1,vg.RED)
    digits(f,dl,g.score,8,-480,vg.VGRW3,vg.GREEN)
    # VWMES decrements SC.ADT by $08 every 20 Hz mainline frame.
    age=max(0,int((g.t-g.last_add_t)*20+1e-8))
    timer=max(0,0xff-age*8)
    if g.last_add and timer>=0x20:
        digits(f,dl,g.last_add,6,-432,432,vg.YELLOW,b=timer/255)
    if wave_label:
        f.draw(dl,'WAVE',384,vg.VGRW1,vg.RED)
        digits(f,dl,g.wave+1,2,312,vg.VGRW1,vg.GREEN,commas=False)
    n=max(0,g.shields)
    old=g.shield_old
    elapsed=int(max(0,g.t-g.shield_hit_t)*20+1e-8)
    # Presentation-only GSVNEW sequence; does not alter hit immunity.
    anim=old==n+1 and elapsed<max(0,10-old)+2+2*n and not g.dead
    color=gauge_color(n)
    if n or anim:
        f.draw(dl,'SHIELD',-72,456,color if n else vg.RED)
        if anim:
            delay=max(0,10-old)
            if elapsed<delay:
                gauge(dl,old,'flash')
            else:
                gauge(dl,n,color)
                if elapsed==delay:
                    gauge(dl,old,'flash',diagonal=False)
                else:
                    gauge(dl,n,'flash',diagonal=False,upright=False,reveal=max(0,2*n-(elapsed-delay-1)))
        else:
            gauge(dl,n,color)
        f.draw(dl,str(n),-12,504,'flash' if anim else color)
    else:
        g.message(dl,'SHG',scale=2.0,center=False)
    if g.glow>0 and (g.frame//3)%2:
        dl.flash=max(dl.flash,0.25*g.glow)
