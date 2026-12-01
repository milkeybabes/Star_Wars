"""WSCPU.MAC choreography interpreter and original TCH tables.
Hexadecimal .CT timing is encoded exactly as Atari's macro; one update per
source frame. Motion uses signed Q14 mathbox rotation and original world units.
"""
from .mathbox import ONE, rotate, mac_q14
from .tracking import frame_from_rows

AH, AD, AS, AV, R1, R2, AG = 1,2,4,8,0x10,0x20,0x40
PN, PS, PV, PM = 0x400,0x800,0x1000,0x2000
RL, RR, PU, PD, YR, YL, T9, T0 = 1,2,4,8,0x10,0x20,0x40,0x80
MD, MD2, MU, MU2, MF, MF2 = 1,2,4,8,0x10,0x20
MF3, MU3, MD3 = MF+MF2,MU+MU2,MD+MD2
# Compact transcription of WSCPU TCH tables. t duration, twist, move;
# u until; i if; j goto; s gosub; r return. Labels retain source names.
SOURCE = '''
TCH2A1:
s SPLIT
TCH1A1:
t 40 0 MF;t 40 0 MF2;t 20 PU MF;u AS;t 20 T0 0;u PN;t 40 RL+T0 MF;u AS;t 20 T0 0;u 0;j TCH1AZ
TCH2A2:
s SPLIT
TCH1A2:
t 40 RR MF2;t 20 YR MF;u AS;t 20 YR+T0 MF;u 0;t 40 RR MF;u AS;t 20 YR+T0 MF;u 0;t 20 RR MF2;u AS;t 20 YR+T0 MF;u 0;j TCH1AZ
TCH2A3:
s SPLIT
TCH1A3:
t 40 RL MF2;t 20 YL MF;u AS;t 20 YL+T0 MF;u 0;t 40 RL MF;u AS;t 20 YL+T0 MF;u 0;t 20 RL MF2;u AS;t 20 YL+T0 MF;u 0;j TCH1AZ
TCH1AZ:
u AS+AG;t 20 RR+T0 MF2;u AG;t 20 RL MF2;j TCH1AZ;u 0;t 10 0 MU2;j TCH1AZ
TCH2B1:
s SPLIT
TCH1B1:
t 20 0 MF+MU;t 20 0 MF+MD;t 20 0 MF+MU;t 20 0 MF+MD;t 20 PU MF;u AS;t 20 T0 0;u 0;t 20 0 MF+MU;t 20 0 MF+MD;t 40 T0 MF+MU;t 20 0 MF+MU;t 20 0 MF+MD;u AS;t 20 T0 MU;u 0;j TCH1BZ
TCH2B2:
s SPLIT
TCH1B2:
t 10 0 MF+MU2;t 10 0 MF+MD2;t 10 0 MF2+MU2;t 10 0 MF2+MD2;u AS;t 20 T0 MF+MD;u 0;u AS;t 20 T0 MF+MU;u 0;j TCH1BZ
TCH2B3:
s SPLIT
TCH1B3:
t 10 0 MF+MU2;t 10 0 MF+MD2;t 10 0 MF2+MU2;t 10 0 MF2+MD2;u AS;t 20 T0 MF+MD;u 0;j TCH1BZ
TCH1BZ:
u AS+AG;t 20 RR+T0 MF2;u AG;t 20 RR MF2;j TCH1BZ;u 0;t 10 0 MU2;u PN;t 80 RR+T0 MF;u 0;t 20 RR+T0 MU2;t 20 RL+T0 MD2;t 20 RL+T0 MU2;t 20 RR+T0 MD2;j TCH1BZ
TCH2C1:
s SPLIT
TCH1C1:
t 10 0 MF+MU;t 10 0 MF+MD;t 10 0 MF+MU;t 10 0 MF+MD;t 20 PU MF;u AS;t 20 T0 0;u 0;u AS;t 20 T0 MU;u 0
TCH2C2:
s SPLIT
TCH1C2:
t 20 RR+T0 MF+MU;t 20 RR+T0 MF2+MU;t 20 YR MF+MU;u AS;t 20 YR+T0 MF+MU;u 0;j TCH1CZ
TCH2C3:
s SPLIT
TCH1C3:
t 20 RL+T0 MF+MU;t 20 RL+T0 MF2+MU;t 20 YL MF+MU;u AS;t 20 YL+T0 MF+MU;u 0;j TCH1CZ
TCH1CZ:
u AS+AG;t 20 RR+T0 MF2+MU;u AG;t 20 RL MF2;j TCH1CZ;u 0;t 10 0 MD2;j TCH1CZ
TCH2D1:
s SPLIT
TCH1D1:
u PN;t 80 RR+T0 MF+MU2;u 0;t 80 RR+T0 MU2;t 80 RR+T0 MU2;t 80 RR+T0 MU2;t 80 RR+T0 MU2;u AS;t 20 RL+T0 MU2;u 0;j TCH1DZ
TCH2D2:
s SPLIT
TCH1D2:
u PN;t 80 RR+T0 MF+MU2;u 0;t 40 RL+T0 MU2;i R1;t 20 RR+T0 MU2;i 0;t 40 RL+T0 MU2;i R1;t 20 RL+T0 MU2;i 0;t 40 RL+T0 MU2;u AS;t 20 RR+T0 MU2;u 0;j TCH1DZ
TCH2D3:
s SPLIT
TCH1D3:
u PN;t 02 T0 MF+MU2;t 02 T0 MF+MD2;t 02 T0 MF+MU2;t 02 T0 MF+MD2;t 02 T0 MF+MU2;t 02 T0 MF+MD2;t 02 T0 MF+MU2;t 02 T0 MF+MD2;u 0;u AH;t 20 T0+YL+YR MU2;t 20 T0+PU+PD MU2;t 20 T0+YL+YR MD2;t 20 T0+PU+PD MD2;t 20 T0+YL+YR MU2;t 20 T0+PU+PD MU2;t 20 T0+YL+YR MD2;t 20 T0+PU+PD MD2;u AS;t 20 RL+T0 MF;u 0;j TCH1DZ
SPLIT:
t 01 T0 MF;i R1;j SPLIT20;i R2;t 20 T0 MF3+MU3;j SPLIT40;i 0;t 20 T0 MF3+MD3;j SPLIT40
SPLIT20:
i R2;t 20 T0+RR MF3+MU3;j SPLIT40;i 0;t 20 T0+RR MF3+MD3;j SPLIT40
SPLIT40:
i R2;t 20 T9+RL MF2;i 0;r
TCH1DZ:
t 10 0 MU2;u PN;t 40 RL+T0 MF2;u AS+AG;t 20 RR+T0 MF2;u AG;t 20 RL MF;u 0;u PN+PS;t 40 RL+T0 MF2;u AS+AG+PS;t 20 RR+T0 MF2;u AG+PS;t 20 RL MF;u 0;i PS;j DZ20;i 0;j TCH1DZ
DZ20:
i R1;t 20 RR MU2;j TCH1DZ;i 0;t 20 RL MF2;j TCH1DZ
'''


def mask(expr):
    return sum(globals()[k] if k != '0' else 0 for k in expr.split('+'))


def compile_tables(source):
    ops=[]; labels={}
    for line in source.splitlines():
        line=line.strip()
        if not line: continue
        if line.endswith(':'): labels[line[:-1]]=len(ops); continue
        for ins in line.split(';'):
            op,*args=ins.split()
            if op=='t':
                n=min(int(args[0],16),0x73)
                timer=(4+(n&0x70)*2+(n&3)*8)>>1
                ops.append((op,timer,mask(args[1]),mask(args[2])))
            elif op in ('u','i'): ops.append((op,mask(args[0])))
            elif op in ('j','s'): ops.append((op,args[0]))
            else: ops.append((op,))
    return tuple((i[0],labels[i[1]]) if i[0] in ('j','s') else i for i in ops),labels

OPS,LABELS=compile_tables(SOURCE)

class Choreography:
    def __init__(self,label):
        self.pc=LABELS[label]; self.ret=None; self.control=0
        self.timer=0; self.twist=self.move=0; self.active=False
        self.decode(0)

    def decode(self,status):
        for _ in range(200):
            op,*p=OPS[self.pc]
            if op=='u':
                self.control=p[0]; self.pc+=1; continue
            if status & self.control:
                self.pc+=1; continue
            self.pc+=1
            if op=='i':
                if p[0] and not status&p[0]:
                    while OPS[self.pc][0]!='i': self.pc+=1
            elif op=='j': self.pc=p[0]
            elif op=='s': self.ret=self.pc; self.pc=p[0]
            elif op=='r': self.pc=self.ret
            elif op=='t':
                self.timer,self.twist,self.move=p; self.active=True; return
        raise RuntimeError('choreography did not reach timed instruction')

    def tick(self,status):
        if status & self.control:
            # CHCN.E scans forward to next UNTIL, regardless of branches.
            while OPS[self.pc][0]!='u': self.pc+=1
            self.decode(status)
        else:
            self.timer-=1
            if self.timer<0: self.decode(status)
        return self.twist,self.move


START_ROWS=((-ONE,0,0),(0,-ONE,0),(0,0,ONE))
SIN,COS=0x4ff,0x3fce # TSNGLE entry 5

def turn(rows,axis,sign): return rotate(rows,axis,sign*SIN,COS)

def local(rows,vector):
    return tuple(mac_q14(tuple((vector[j],rows[j][i]) for j in range(3))) for i in range(3))

def advance(rows,pos,twist,move):
    # CPUAL explicit roll/pitch/yaw in bit order; CPUMVL follows.
    for bit,axis,sign in ((RL,'roll',-1),(RR,'roll',1),(PU,'pitch',1),(PD,'pitch',-1),(YR,'yaw',-1),(YL,'yaw',1)):
        if twist&bit: rows=turn(rows,axis,sign)
    vel=[0,0,0]
    for bit,axis,sign,shift in ((MD,2,-1,6),(MD2,2,-1,5),(MU,2,1,6),(MU2,2,1,5),(MF,0,1,6),(MF2,0,1,5)):
        if move&bit:
            for i in range(3): vel[i]+=(sign*rows[i][axis])>>shift
    pos=tuple(max(-0x7d00,min(0x7cff,p+v if -32768<=p+v<=32767 else p)) for p,v in zip(pos,vel))
    return rows,pos,tuple(vel)


def aim(rows,twist,player_local):
    # CPUAL's automatic aiming follows movement. Explicit yaw/pitch overrides
    # automatic correction; a free roll assists the active correction.
    _,y,z=player_local
    yh,zh=y>>8,z>>8
    # CP.* tracks net explicit actions (opposite commands cancel).
    yaw=bool(twist&YR)!=bool(twist&YL)
    pitch=bool(twist&PU)!=bool(twist&PD)
    roll=bool(twist&RL)!=bool(twist&RR)
    if twist&T0:
        if not yaw:
            rows=turn(rows,'yaw',-1 if y>=0 else 1)
            if not roll and abs(zh+1)>1:
                rows=turn(rows,'roll',-1 if (yh^zh)>=0 else 1); roll=True
        if not pitch:
            rows=turn(rows,'pitch',1 if z>=0 else -1)
            if not roll and abs(yh+1)>1:
                rows=turn(rows,'roll',1 if (yh^zh)>=0 else -1)
    return rows
