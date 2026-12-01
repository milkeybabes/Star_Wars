"""WSXPLD XP.PH0..3, DCIRCL, DRING; AVG scale conversion.
The original circle is a 28-segment WSVROM BCR2 vector stamp.
"""
from . import vg

CIRCLE = ((-49,-10),(-46,-20),(-40,-30),(-30,-40),(-20,-46),(-10,-49),
          (0,-50),(10,-49),(20,-46),(30,-40),(40,-30),(46,-20),(49,-10),
          (50,0),(49,10),(46,20),(40,30),(30,40),(20,46),(10,49),(0,50),
          (-10,49),(-20,46),(-30,40),(-40,30),(-46,20),(-49,10),(-50,0),(-49,-10))

def avg_scale(word):
    return 2.0**(2-((word>>8)&7)) * (256-(word&255))/256


def circle(dl, word, color, bright=1.0):
    scale=32*avg_scale(word)
    dl.poly([(x*scale,vg.VGOFFY+y*scale*vg.ASPECT) for x,y in CIRCLE],color,bright)


def circles(dl, word, count, color, bright=1.0):
    for _ in range(count):
        circle(dl,word,color,bright)
        word=(word-2)&0xffff
    return word


def rings(dl,word,count,color):
    for _ in range(count):
        circle(dl,word,color)
        word=(word-4)&0xff7f


def expansion_word(count):
    # XP.PH1/2: 16-bit complement, then add scale command; low-byte
    # sign selects whether the binary scale needs a carry correction.
    d=(~(count*8))&0xffff
    if not d&0x8000:d=((d-0x100)|0x80)&0xffff
    d=(d+0x7670)&0xffff
    if not d&0x80:d=(d-0x100)&0xff7f
    return d


class Shockwave:
    def __init__(self):
        self.phase=1
        self.count=1

    def tick(self):
        """Advance one mainline frame; return True for each AUDDF trigger."""
        if self.phase==1:
            self.count+=2
            # Actual IFLO in the archived source immediately advances.
            if self.count<0x3f:self.phase,self.count=2,1;return True
        elif self.phase==2:
            self.count+=2
            if self.count>=0x3f:self.phase,self.count=3,1;return True
        elif self.phase==3:
            self.count+=3
            if self.count>=0x50:self.phase,self.count=4,0x80;return True
        elif self.phase==4:
            self.count-=4
            if self.count<8:self.phase=0
        return False

    def draw(self,dl):
        n=self.count
        if self.phase==1:
            circles(dl,0x76f0,n,vg.RED,.55)
        elif self.phase==2:
            w=circles(dl,0x76f0,n,vg.BLUE)
            n+=2
            if n<0x3f:
                circles(dl,w,0x3f-n,vg.RED)
                rings(dl,expansion_word(n),8-((n>>2)&7),vg.RED)
        elif self.phase==3:
            w=circles(dl,0x7670,n,vg.WHITE)
            n+=3
            if n<0x3f:
                circles(dl,w,0x3f-n,vg.BLUE)
                rings(dl,expansion_word(n),16-(n&15),vg.BLUE)
        elif self.phase==4:
            n-=4
            if n>=8:rings(dl,0x7500+n,63^((n>>1)&63),vg.WHITE)
