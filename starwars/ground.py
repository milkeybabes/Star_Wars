"""
ground.py - GROUND TERRAIN FOLLOWING: the laser tower / bunker surface
(PHIGD/PHEGD, WSGRND.MAC).

The maps are the 19 TOWER MAZES from the source (TBUNK, TSQUARE, TCLUSTR,
TTURNON, TWEDGE, TDIFF, TTRAP, TSYMTRC, TVALLEY, TTWRCTY and their T3
variants).  Each entry carries an "awakening sequence number": the maze is
flown through repeatedly (GD.SEQ 0..4) and each signed-world sequence switches on the towers
whose number has come up, so it fills up as you go.
"""
from . import vg
from .entities import explode_model, Sparks
from .ground_shot import GroundShot, bunker_cap
from .ground_math import ground_hit, unroll_site, draw_ground_model
from .mathbox import IDENTITY, rotate, rotation_step, s16
from .tracking import frame_from_rows, TICS
from . import space_math as sm
from .yoke import CUR_L, CUR_R, CUR_B, CUR_T
from .math3d import Camera, NEAR
from .math3d import Frame, depth_bright
from .screens import Phase

PASS_LEN = 0x8000
GD_MDT = 0x0F00          # model z offset ("part way up towers")
SCALE = 120              # .S=30.*4
TOP_Z = 0x58 * SCALE     # top of tower / cannon     (PGND z=58 hex)
CANNON_Z = 0x52 * SCALE  # bottom of cannon
STUB_Z = CANNON_Z
BUNKER_Z = 0x0E * SCALE
HALF_W = 560             # collision half width at flying height (tower is 4-5 units wide up there)
MAP_RPT = 13             # MAP$RPT - wrap point for waves past the table


class GObj:
    def __init__(self, e):
        self.kind = e["kind"]        # tower / bishop / bunker
        self.y = float(e["x"])       # map x is lateral (+right)
        self.x = float(e["y"])       # map y is forward
        self.seq = e["seq"]
        self.alive = True            # bunker alive / tower top alive
        self.armed = True
        self.view_ready = False
        self.view_pass = None
        self.whooshed = -1
        self.crashed = -1


class Towers(Phase):
    full_beam = True
    def enter(self):
        g = self.g
        order = g.data.mazes["wave_order"]
        gd = max(0, min(31, g.wave - 1))
        self.hard = g.wave_hard(gd)
        if gd >= len(order):
            gd = MAP_RPT + int(g.rng.random() * (len(order) - MAP_RPT))
        self.map_name = order[gd]
        self.objs = [GObj(e) for e in g.data.mazes["maps"][self.map_name]]
        self.towers_left = sum(1 for o in self.objs if o.kind != "bunker")   # GD.TWL
        self.twr_mult = g.data.scores["TSCTWR"]                               # TWRMUL
        self.pos_x = 0x80
        self.pos_y = 0.0
        self.alt = 0x2000            # initial height
        self.speed = 0x100
        self.clock = 0.0
        self.logic_ticks = 0
        self.rows = IDENTITY
        self.roll_residue = self.roll_actual = 0
        self.hit_roll = 0
        self.fired_count = 0
        self.max_live_shots = 0
        self.lat_v = 0.0
        self.climb = 0.0
        self.roll = 0.0
        self.seq = 0                 # GD.SEQ
        self.shots = []
        self.fx = []
        self.msg_t = 0.0
        self.msg = None
        self.splash = None
        self.splash_t = 0.0
        self.ph_sec = 0
        self.rebel_played = False
        self.cleared = False
        self.done_t = None
        g.board.cmd("PM4TH")         # battle music in fourths
        self.update_camera(0.0)

    # -------------------------------------------------------------- helpers
    def world(self, o, pass_i):
        return (pass_i * PASS_LEN + o.x, o.y, 0.0)

    def awake(self, o, pass_i):
        return o.seq <= self.seq and not self.cleared

    def effective_rows(self):
        if not self.roll_residue:return self.rows
        si,co=TICS[abs(self.roll_residue)]
        return rotate(self.rows,'roll',si if self.roll_residue>0 else -si,co)

    def update_camera(self, dt):
        self.g.cam.pos = (self.pos_x,self.pos_y,self.alt)
        self.g.cam.fr = frame_from_rows(self.effective_rows())

    def instances(self):
        # VWGRND masks the negative half-coordinate X into the next $4000
        # half-world segment: each map repeats every $8000 world units.
        p=int(self.pos_x//PASS_LEN)
        for o in self.objs:
            if not self.awake(o,p):continue
            k=p if p*PASS_LEN+o.x>=self.pos_x else p+1
            wx,wy,_=self.world(o,k)
            yield o,k,wx,wy

    def update(self, dt):
        super().update(dt)
        g=self.g
        g.clamp_cursor()
        if g.dead:
            from .finale import PlayerDeath
            g.goto(PlayerDeath(g,self));return
        self.clock+=dt
        while self.clock>=.05-1e-10:
            self.clock-=.05
            if self.tick_ground():return
        for e in self.fx:e.update(dt)
        self.fx=[e for e in self.fx if e.alive]
        g.update_lasers(dt,True,self.on_laser)
        self.msg_t=max(0,self.msg_t-dt)
        self.splash_t=max(0,self.splash_t-dt)

    def tick_ground(self):
        g=self.g;self.logic_ticks+=1
        # VIEW and MVGUN precede S1TWGD/S1MVGD in PHEGD.
        self.tick_shots()
        self.collide_and_fire(.05)
        x=int(g.input.x)//4;y=int(g.input.y-vg.VGOFFY)//4
        def mag(n):return n if n>=0 else ~n
        def signed(n,v):return -v if n<0 else v
        if g.roll_kick and not self.hit_roll:
            self.hit_roll=32 if g.roll_kick>0 else -32;g.roll_kick=0
        if self.hit_roll:self.hit_roll-=1 if self.hit_roll>0 else -1
        target=self.hit_roll*32+signed(x,mag(x)*2)
        limit=50 if self.hit_roll else 16
        delta=max(-limit,min(limit,target-self.roll_actual))
        self.roll_actual+=delta
        self.roll_residue,si,co=rotation_step(self.roll_residue+delta)
        if si:self.rows=rotate(self.rows,'roll',si,co)
        self.pos_x+=self.speed
        self.lat_v=signed(x,((self.speed>>4)*(mag(x)*2))>>4)
        self.climb=signed(y,((self.speed>>4)*mag(y))>>4)
        self.pos_y=s16(int(self.pos_y)+self.lat_v)
        self.alt=max(0x200,min(0x1c00,int(self.alt)+self.climb))
        self.speed=min(0x400,self.speed+1)
        self.seq=(int(self.pos_x)+0x8000)//0x10000
        self.update_camera(.05)
        sec=self.logic_ticks//16
        if sec>=14 and not self.rebel_played:
            self.rebel_played=True;g.board.cmd('PMREB')
        if self.seq>=5:self.cleared=True
        if self.cleared and s16(self.pos_x)>=0:
            from .trench import DiveToTrench
            g.goto(DiveToTrench(g));return True
        return False

    def spawn_shot(self, pos, mode):
        # GNGDAVAIL searches the final N slots; GNAVAIL searches all six.
        used={s.slot for s in self.shots if s.alive}
        start=6-bunker_cap(self.hard) if mode.startswith('b') else 0
        slot=next((i for i in range(start,6) if i not in used),None)
        if slot is None:return False
        pos=(pos[0],self.pos_y+s16(int(pos[1]-self.pos_y)),pos[2])
        self.shots.append(GroundShot(pos,mode,self.g.cam.pos,int(self.g.input.x)//4,slot))
        self.fired_count+=1
        self.max_live_shots=max(self.max_live_shots,sum(s.alive for s in self.shots))
        self.g.board.cmd('AUDTL');return True

    def tick_shots(self):
        g=self.g;rows=self.effective_rows();player=g.cam.pos
        for s in self.shots:
            if not s.alive:continue
            c=s.center_at(rows,player)
            if not s.visible(c):s.alive=False;continue
            q=sm.perspective(c)
            if q and 2*c[0]<=max(0x200,self.speed)+0x110 and CUR_L<q[0]<CUR_R and CUR_B<q[1]<CUR_T:
                if (g.input.fire or g.volleys) and s.hit(c,g.input.x,g.input.y):self.destroy_shot(s)
                else:s.alive=False;g.hit_player()
                continue
            s.tick_ground(player,self.lat_v)
        self.shots=[s for s in self.shots if s.alive]

    def destroy_shot(self,s):
        if not s.alive:return
        s.alive=False;self.g.add_score(self.g.data.scores['TSCSHT']);self.g.board.cmd('AUDSS')
        self.fx.append(Sparks(s.pos,20,1800,.6,vg.YELLOW))

    def collide_and_fire(self,dt):
        g=self.g
        for o,k,wx,wy in self.instances():
            fwd=int(wx-self.pos_x);lat=abs(s16(int(wy-self.pos_y)))
            depth=fwd>>1
            visible=0x100<=depth<0x3c00 and lat<fwd
            # VWGRND arms an object only while offstage, retaining damage.
            if o.view_pass!=k:
                o.view_pass=k;o.view_ready=False;o.armed=True
            if not visible:
                o.view_ready=True;o.armed=True;continue
            if not o.view_ready:continue
            # Approximate lateral collision envelope; original uses clipped
            # geometry and its near-distance gates rather than a sphere.
            if depth<=0x200+self.speed and lat<HALF_W*2 and o.crashed!=k:
                if o.kind!='bunker' or (o.alive and self.alt<1440):
                    o.crashed=k;g.hit_player(crash=True)
            if o.kind!='bunker' and depth<=2*self.speed+0x400 and lat<HALF_W*6 and o.whooshed!=k:
                o.whooshed=k;g.board.cmd('AUDPF')
            if not o.alive:continue
            if o.kind=='bunker':
                # GDBNKGN: distance-weighted probability, one shared slot
                # on hard indices 0/1. FRBFGN/FRBLGN/FRBRGN share setup.
                if g.rng.randrange(256)<=0x40-(depth>>8):
                    g.rng.randrange(256) # direction branch has common setup
                    self.spawn_shot((wx,wy,0x200),'bl' if wy<self.pos_y else 'br')
            else:
                # GDTWRGN/GDBSHGN: top straddles horizon or has just crossed it.
                top=(0x4000-depth)*2*0x58*120//0x4000
                cap=(0x4000-depth)*2*6*120//0x4000
                above=top-int(self.alt)
                if above<0:o.armed=True;continue
                if above>cap and not o.armed:continue
                o.armed=False
                for mode in (('wf','wr','wl') if o.kind=='tower' else ('wr','wl')):
                    if g.rng.randrange(256)>=128:self.spawn_shot((wx,wy,self.alt),mode)

    # -------------------------------------------------------------- shooting
    def on_laser(self, x, y):
        g = self.g
        rows=self.effective_rows()
        # CLGLZ: a visible fireball can be hit independently of structures.
        shot=None
        for s in self.shots:
            c=s.center_at(rows,g.cam.pos)
            if s.alive and s.hit(c,x,y) and (shot is None or c[0]<shot[0]):
                shot=(c[0],s)
        if shot:self.destroy_shot(shot[1])
        aim=unroll_site(rows,x,y)
        best=None
        for o,k,wx,wy in self.instances():
            if not o.view_ready:continue
            fwd=int(wx-self.pos_x);lat=s16(int(wy-self.pos_y));depth=fwd>>1
            if abs(lat)>=fwd:continue
            kind=ground_hit(o.kind,o.alive,depth,lat,self.alt,aim)
            if kind and (best is None or depth<best[0]):
                # GDHTGB uses $3*120*2 for bunkers and $(55+5)*120*2 for tops.
                height=3*120*2 if kind=='bunker' else (0x55+5)*120*2
                best=(depth,kind,o,(wx,self.pos_y+lat,height))
        if not best:
            return
        _,kind,o,tgt=best
        if kind=='shaft':
            self.splash=(x,y);self.splash_t=.12
            return
        o.alive = False
        g.board.cmd("AUDSX")
        fr = Frame()
        if kind == "bunker":
            g.add_score(g.data.scores["TSCBNK"])              # 200
            self.fx.extend(explode_model(g, ["BK1", "BK2", "BK3"], tgt, fr, (0, 0, 600), vg.RED,
                                         speed=1600, life=1.4))
        else:
            # SCRTWR - progressive: 200, 400, 600 ... per tower top
            g.add_score(self.twr_mult)
            self.twr_mult += g.data.scores["TSCTWR"]
            self.fx.extend(explode_model(g, ["TW1", "TW2", "TW3"], tgt, fr, (0, 0, 900), vg.RED,
                                         speed=1800, life=1.5))
            self.towers_left -= 1
            self.msg, self.msg_t = "NXT", 2.0
            if self.towers_left == 0:
                g.add_score(g.data.scores["TSCATP"])           # 50,000
                self.msg, self.msg_t = "ATP", 4.0

    # -------------------------------------------------------------- draw
    def draw(self, dl):
        g = self.g
        cam = GroundCamera();cam.pos=g.cam.pos;cam.fr=g.cam.fr
        # Source ground objects use PER2 with a half-world centre, and
        # a distance-dependent vector scale. Terrain/star treatment remains provisional.
        # VWSTRG draws green ground stars, not a blue horizon line.
        step=0x1000
        bx=(self.pos_x//step)*step;by=(self.pos_y//step)*step
        for i in range(1,9):
            for j in range(-6,7):
                q=cam.world_to_screen((bx+i*step,by+j*step,0))
                if q and -512<q[0]<512:dl.dot(*q,vg.GREEN,.55-i*.05)
        for o,k,wx,wy in self.instances():
            fwd=wx-self.pos_x
            if not o.view_ready or not 0x200<=fwd<0x7800:continue
            if abs(s16(int(wy-self.pos_y)))>=fwd:continue
            wy=self.pos_y+s16(int(wy-self.pos_y))
            pos=(wx,wy,2*GD_MDT)
            models=g.data.models
            depth=int(fwd)>>1
            if o.kind=='bunker':
                if o.alive:draw_ground_model(dl,models['BNK'],cam,pos,depth,vg.RED,vg.YELLOW)
            else:
                m=models['TWR'] if o.alive else models['STB']
                draw_ground_model(dl,m,cam,pos,depth,vg.WHITE,vg.YELLOW)
        for s in self.shots:s.draw_ground(dl,self.effective_rows(),g.cam.pos,g.frame)
        for e in self.fx:
            e.draw(cam, dl, g.frame)
        g.draw_lasers(dl)
        g.draw_crosshair(dl)
        g.draw_hud(dl)
        if self.splash_t>0 and self.splash:
            x,y=self.splash
            for dx,dy in ((8,8),(-8,8),(8,-8),(-8,-8)):
                dl.line(x+dx/3,y+dy/3,x+dx,y+dy,vg.YELLOW,.8)
        self.draw_tower_messages(dl, include_reward=not self.cleared)

    def draw_tower_messages(self,dl,include_reward=True):
        # VWMTWR / VWMTWZ: fixed ROM messages, BCD counts, frame masks.
        if self.map_name=='BUNK':return
        g=self.g
        from .hud import digits
        if self.towers_left:
            g.message(dl,'TWR',center=False)
            digits(g.font,dl,self.towers_left,2,360,408,vg.GREEN,commas=False)
            if include_reward:
                if self.logic_ticks & 0x30:
                    g.message(dl,'NXT',center=False)
                    digits(g.font,dl,self.twr_mult,6,-304,vg.VGRW7,vg.GREEN)
                else:g.message(dl,'RWD',center=False)
        else:g.message(dl,'ATP',center=False)


IDENT = Frame()


class GroundCamera(Camera):
    def proj(self,c):
        if c[0]<=NEAR:return None
        k=512/c[0]
        return c[1]*k,c[2]*k+vg.VGOFFY
