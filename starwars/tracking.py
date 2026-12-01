"""Space-view controller: WSMAIN AIM/AIMA, RHTRIG/RHRSDU/RESIDU,
and SWMP Q14 rotations. Float world adapter is provisional until choreography
and original position units are translated. No yoke input in this controller.
"""
from .mathbox import ONE, IDENTITY, rotate, rotation_step
from .math3d import Frame, vsub

# WSMAIN TRHTIC, entries 0..77 (remaining residue after a major rotation).
TICS = ((0,ONE), (18,16384),(37,16384),(55,16384),(73,16384),(91,16384),(110,16384),(128,16384),(146,16383),(165,16383),(183,16383),(201,16383),(219,16383),(238,16382),(256,16382),(274,16382),(292,16381),(311,16381),(329,16381),(347,16380),(366,16380),(384,16380),(402,16379),(420,16379),(439,16378),(457,16378),(475,16377),(493,16377),(512,16376),(530,16375),(548,16375),(567,16374),(585,16374),(603,16373),(621,16372),(640,16372),(658,16371),(676,16370),(694,16369),(713,16368),(731,16368),(749,16367),(767,16366),(786,16365),(804,16364),(822,16363),(840,16362),(859,16361),(877,16361),(895,16360),(913,16359),(932,16357),(950,16356),(968,16355),(986,16354),(1005,16353),(1023,16352),(1041,16351),(1059,16350),(1078,16349),(1096,16347),(1114,16346),(1132,16345),(1151,16344),(1169,16342),(1187,16341),(1205,16340),(1224,16338),(1242,16337),(1260,16335),(1278,16334),(1296,16333),(1315,16331),(1333,16330),(1351,16328),(1369,16327),(1388,16325),(1406,16324))


def s8(v):
    return ((v+128)&255)-128


def rate_add(residue, rate):
    """RHTRIG: balanced signed-byte magnitude, high byte of MUL #$80."""
    inc = rate//2 if rate >= 0 else -((~rate)//2)
    return max(-127,min(127,residue+inc))


def aim_rates(local):
    """AIMA scaling loop. Adapter scales oversized prototype vectors together.
    Restore the overflowing component; X overflow terminates before Y/Z shift.
    Return pitch, yaw signed high bytes (yaw complemented by the original).
    """
    peak = max(1.0, *(abs(v) for v in local))
    scale = min(1.0, 32767/peak)
    x,y,z = (int(v*scale) for v in local)
    front = x >= 256  # original tests signed high byte of M.XP
    if not front:
        y |= 1  # force termination, including directly behind
    for _ in range(17):
        if front:
            if not -32768 <= x*2 <= 32767: break
            x *= 2
        if not -32768 <= y*2 <= 32767: break
        y *= 2
        if not -32768 <= z*2 <= 32767: break
        z *= 2
    return s8(z>>8), s8(~(y>>8))


def deathstar_rates(local_direction):
    """AIMDTH: orientation toward the fixed Death Star axis."""
    x,y,z = (int(v*ONE)>>8 for v in local_direction)
    if x < 0:
        y,z = 127-y,127-z
    return s8(z), s8(~y)


def frame_from_rows(rows):
    # PRESUB uses columns of the original unit-vector matrix for local axes.
    f,r,u = [tuple(row[i]/ONE for row in rows) for i in range(3)]
    fr=Frame(f,r,u)
    # Keep prototype projection/world operations orthonormal, but do not
    # normalize or otherwise change the persistent original integer matrix.
    fr.orthonormalize()
    return fr


class SpaceTracking:
    PERIOD = 1/20  # source-frame estimate; compare against MAME later
    def __init__(self):
        self.rows=IDENTITY
        self.pitch_residue=self.yaw_residue=0
        self.clock=0.0
        self.target=None
        self.target_slot=0
        self.roll_ticks=0
        self.steps=0

    def effective_rows(self):
        rows=self.rows
        for axis,res in (("pitch",self.pitch_residue),("yaw",self.yaw_residue)):
            if res:
                s,c=TICS[abs(res)]
                rows=rotate(rows,axis,s if res>0 else -s,c)
        return rows

    def effective_frame(self):
        return frame_from_rows(self.effective_rows())

    def select(self, aliens, retreat):
        # AIM scans forward from AM.PTR. When no eligible slot remains,
        # AIMDTH resets AM.PTR; next frame scans from the first slot again.
        self.target=None
        if not retreat:
            for a in sorted(aliens,key=lambda a:a.slot):
                if a.slot>=self.target_slot and a.alive and a.spin<=0 and a.state!='flee':
                    self.target=a
                    self.target_slot=a.slot
                    return a
        self.target_slot=0
        return None

    def tick(self, cam, aliens, retreat, source_world=False):
        self.steps+=1
        if self.roll_ticks:
            sign=1 if self.roll_ticks>0 else -1
            self.rows=rotate(self.rows,'roll',sign*0x4ff,0x3fce)
            self.roll_ticks-=sign
        a=self.select(aliens,retreat)
        fr=self.effective_frame()
        if a is None:
            pitch,yaw=deathstar_rates(fr.to_local((1,0,0)))
        else:
            if source_world:
                from .space_math import pre2
                pitch,yaw=aim_rates(pre2(self.effective_rows(),vsub(a.pos,cam.pos)))
            else:
                pitch,yaw=aim_rates(fr.to_local(vsub(a.pos,cam.pos)))
        for axis,rate in (("pitch",pitch),("yaw",yaw)):
            attr=axis+'_residue'
            res,s,c=rotation_step(rate_add(getattr(self,attr),rate))
            setattr(self,attr,res)
            if s: self.rows=rotate(self.rows,axis,s,c)
        cam.fr=self.effective_frame()

    def advance(self,dt,cam,aliens,retreat=False):
        self.clock+=dt
        while self.clock >= self.PERIOD-1e-12:
            self.clock-=self.PERIOD
            self.tick(cam,aliens,retreat)
