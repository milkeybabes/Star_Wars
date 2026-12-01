"""
trench.py - BASE STAR TRENCH (WSBASE.MAC, WSPANL.MAC).

A trench is a "pie" of "wedges" (TPIE / TWDGnn).  Every wedge is a list of
SHORT (800) or LONG (1000) sections; each section has 4 descriptor slots per
wall, top to bottom:
     0 = nothing   1 = wall panel   2 = catwalk (force field)   3 = wall gun
Walls are at Y = -400 / +400, levels are centred at Z = -200, -600, -A00,
-E00 (PNVLW starts at -E00 and steps 400 upward), the floor is at -1000.

The exhaust port (TYP$PORT) lies on the floor.  Your laser's impact point has
to land within 200 of it to launch the proton torpedoes (WSLAZR CLBLZ).
Holding fire until the port is in view earns the USE THE FORCE bonus (Q.FRC).
"""
import math

from . import vg
from .entities import Sparks, explode_model
from .trench_shot import PanelShot, panel_cap
from .mathbox import IDENTITY
from . import space_math as sm
from .yoke import CUR_L, CUR_R, CUR_B, CUR_T
from .ground import GroundCamera
from .math3d import FOCAL, Frame, vadd, vsub, vmul, vlen, norm, depth_bright
from .screens import Phase

SEG = {"short": 0x800, "long": 0x1000, "port": 0x1000}
WALL_Y = 0x400
FLOOR_Z = -0x1000
LEVEL_Z = [-0x200, -0x600, -0xA00, -0xE00]      # top .. bottom
VIEW = 0x7000
SPEED = 0x300 * 20                              # PHIBS: initial player speed 300 per frame
WALL_SCALE = 2.0                                # PSB2 doubles the half-size wall objects
FF_CUES = [vg.YELLOW, vg.PURPLE, vg.TURQ, vg.RED, vg.WHITE, vg.BLUE]   # TFFCUE colour cues


class WallObj:
    __slots__ = ("kind", "x", "side", "level", "alive", "fire_t", "hit_t", "cue")

    def __init__(self, kind, x, side, level, cue=0):
        self.kind, self.x, self.side, self.level = kind, x, side, level
        self.alive = True
        self.fire_t = 0.0
        self.hit_t = 0.0
        self.cue = cue

    @property
    def y(self):
        return self.side * WALL_Y

    @property
    def z(self):
        return LEVEL_Z[self.level]


def build_trench(g, bs_wav):
    t = g.data.trench
    order = t["pie_order"]
    if bs_wav < len(order):
        pie = t["pies"][order[bs_wav]]
    else:                                  # GNBASE - random pie from the PIEXX template
        pie = [w if w != "XX" else g.rng.choice(t["random_pick"]) for w in t["pies"]["PIEXX"]]
    segs, objs = [], []
    loc = 0
    port_loc = None
    cue = 0
    end_loc = None
    for wid in pie:
        for e in t["wedges"][wid]:
            ty = e["type"]
            if ty in SEG:
                segs.append((loc, SEG[ty]))
                cx = loc + 0x400
                has_ff = False
                for side, desc in ((-1, e["left"]), (1, e["right"])):
                    for lvl, code in enumerate(desc):
                        if code == 1:
                            objs.append(WallObj("panel", cx, side, lvl))
                        elif code == 2:
                            objs.append(WallObj("catwalk", cx, side, lvl, cue))
                            has_ff = True
                        elif code == 3:
                            objs.append(WallObj("gun", cx, side, lvl))
                if has_ff:
                    cue = (cue + 1) % len(FF_CUES)
                if ty == "port":
                    port_loc = loc
                loc += SEG[ty]
            elif ty == "next":
                break
            elif ty == "end":
                end_loc = loc
                break
        if end_loc is not None:
            break
    if end_loc is None:
        end_loc = loc
    if port_loc is None:
        port_loc = end_loc - 0x800
    return {"segs": segs, "objs": objs, "port": port_loc, "end": end_loc}


class Trench(Phase):
    full_beam = True

    def __init__(self, game, from_space=False, rerun=False, layout=None, retry_hard=None):
        super().__init__(game)
        self.from_space = from_space
        self.rerun = rerun
        self.layout = layout
        self.retry_hard = retry_hard

    def enter(self):
        g = self.g
        self.bs_wav = min(g.wave, 31)
        self.hard = g.wave_hard(self.bs_wav)
        if self.rerun:
            g.glow=0.0
            g.yoke.x.position=g.yoke.y.position=0
            g.input.x,g.input.y=0,vg.VGOFFY
            self.hard = min(15, (self.hard if self.retry_hard is None else self.retry_hard) + g.bump)
            # fresh copy of the same trench (NWBASE without GNBASE)
            for o in self.layout["objs"]:
                o.alive, o.hit_t, o.fire_t = True, 0.0, 0.0
        else:
            self.layout = build_trench(g, self.bs_wav)
            g.board.cmd("SPKUSE")                 # "Use the Force, Luke"
        L = self.layout
        self.objs = L["objs"]
        self.port_x = L["port"]
        self.end_x = L["end"]
        self.x = 0.0
        self.y = 0.0
        self.z = -0x101 if self.from_space or self.rerun else -0x800
        self.vy = 0.0
        self.vz = 0.0
        self.roll = 0.0
        self.speed = SPEED
        self.logic_clock = 0.0
        self.logic_ticks = 0
        self.max_live_shots = 0
        self.fired_count = 0
        self.q_frc = -1 if self.rerun else 0      # Q.FRC: 0 = may still use the force
        self.port_on = False                      # BS.PFL
        self.pt_live = False                      # PT.LIV - torpedo launched
        self.pt = None
        self.shots = []
        self.fx = []
        self.ph_tim = 0
        self.sec_t = 0.0
        self.dive = 0.0 if self.from_space or self.rerun else 1.7 # surface transition remains provisional
        self.force_msg_t = 0.0
        self.end_state = None
        self.end_t = 0.0
        self.has_catwalks = any(o.kind == "catwalk" for o in self.objs)
        self.place_camera()

    # -------------------------------------------------------------- camera
    def place_camera(self):
        g = self.g
        cam = g.cam
        fr = Frame()
        if self.dive > 0:
            k = self.dive / 1.7                   # 1 -> 0
            fr.pitch(-0.9 * k)
            fr.roll(math.pi * 2 * k * k)
            cam.pos = (self.x, self.y, self.z + 5200 * k)
        else:
            # S1TWBS is an RTS: no banking or pitching during active trench.
            cam.pos = (self.x, self.y, self.z)
        fr.orthonormalize()
        cam.fr = fr

    # -------------------------------------------------------------- update
    def update(self, dt):
        super().update(dt)
        g = self.g
        g.clamp_cursor()
        if self.end_state:
            self.update_end(dt)
            return
        if g.dead:
            from .finale import PlayerDeath
            g.goto(PlayerDeath(g, self))
            return
        if self.dive > 0:
            self.dive = max(0.0, self.dive - dt)
            self.place_camera()
        else:
            self.logic_clock += dt
            while self.logic_clock >= .05-1e-10:
                self.logic_clock -= .05
                self.tick_trench()
                if self.end_state or g.dead:break
        self.force_msg_t = max(0.0,self.force_msg_t-dt)
        for e in self.fx:
            e.update(dt)
        self.fx = [e for e in self.fx if e.alive]
        for o in self.objs:
            if o.hit_t > 0:
                o.hit_t -= dt
        g.update_lasers(dt, self.dive <= 0, self.on_laser)
        # about to bash our nose in the end wall?
        if not self.end_state and self.x >= self.end_x - 0x800:
            self.reach_end()

    def tick_trench(self):
        g=self.g
        self.logic_ticks+=1
        # PHEBS: view/collisions, MVGUN, DOBASE, then S1MVBS.
        self.tick_shots()
        self.move_torpedo()
        self.guns(.05)
        prev_x=self.x
        def mag(n):return n if n>=0 else ~n
        def signed(n,v):return -v if n<0 else v
        rx=int(g.input.x)//4;ry=int(g.input.y-vg.VGOFFY)//4
        # MUL uses the high byte of $0300 << 4 = $3000.
        self.vy=signed(rx, (0x30*mag(rx))>>4)
        self.vz=signed(ry, (0x30*(mag(ry)*2))>>4)
        self.x+=0x300
        self.y=max(-0x1ff,min(0x1ff,int(self.y)+self.vy))
        self.z=max(-0xdff,min(-0x101,int(self.z)+self.vz))
        self.place_camera()
        self.collide(prev_x)
        if self.logic_ticks%16==0:self.pseudo_second()
        # IWEDGE port flag: host layout lookahead, pending exact ring-buffer parity.
        if not self.port_on and self.port_x-self.x<0x8000:
            self.port_on=True
            if self.q_frc==0:
                self.q_frc=1;g.add_score(self.force_score());self.force_msg_t=3.5

    def tick_shots(self):
        g=self.g;player=(self.x,self.y,self.z)
        for s in self.shots:
            if not s.alive:continue
            c=s.center_at(IDENTITY,player)
            if not s.visible(c):s.alive=False;continue
            q=sm.perspective(c)
            if q and 2*c[0]<=0x300+0x110 and CUR_L<q[0]<CUR_R and CUR_B<q[1]<CUR_T:
                if (g.input.fire or g.volleys) and s.hit(c,g.input.x,g.input.y):self.destroy_shot(s)
                else:
                    s.alive=False;self.fx.append(Sparks(s.pos,14,1300,.45,vg.RED));g.hit_player(glow_time=.4)
            else:s.tick_panel(player,self.hard)
        self.shots=[s for s in self.shots if s.alive]

    def destroy_shot(self,s):
        if not s.alive:return
        s.alive=False;self.g.add_score(self.g.data.scores['TSCSHT']);self.g.board.cmd('AUDSS')
        self.fx.append(Sparks(s.pos,18,1500,.5,vg.YELLOW))

    def force_score(self):
        tab = self.g.data.scores["TSCFRC"]
        return tab[min(self.g.wave, len(tab) - 1)]

    def pseudo_second(self):
        g = self.g
        self.ph_tim += 1
        t = self.ph_tim
        if t == 2:
            g.board.cmd("PMRRP")                  # rebel theme with fast repeats
        if self.bs_wav % 2 == 0:
            if t == 16:
                g.board.cmd("SPKTRU")             # "Luke, trust me"
            elif t == 24:
                g.board.cmd("SPKYAU")             # "Yahoo! You're all clear, kid"
        else:
            if t == 16:
                g.board.cmd("SPKLET")             # "Let go, Luke"
            elif t == 22:
                g.board.cmd("SPKSTR")             # "The Force is strong with this one"

    def on_fire(self):
        if self.q_frc == 0 and not self.port_on:
            self.q_frc = -1                       # WSLAZR: DEC Q.FRC - no more using the force

    # -------------------------------------------------------------- catwalk collisions (PNVLW)
    def collide(self, prev_x):
        g = self.g
        for o in self.objs:
            if o.kind != "catwalk" or not (prev_x < o.x <= self.x):
                continue
            on_side = (self.y <= 0) if o.side < 0 else (self.y >= 0)
            top = o.z + 0x200
            if on_side and top - 0x400 <= self.z <= top:
                o.hit_t = 0.6
                if g.hit_player(crash=True, glow_time=0.4):
                    return
                g.roll_kick = g.rng.choice((-1, 1)) * 1.2

    # -------------------------------------------------------------- base guns (DOBASE / BSGUN)
    # TGPROB: (timer mask in frames, compare value) by difficulty 0..7
    TGPROB = [(0x0F, 0x80), (0x0F, 0x60), (0x0F, 0x40), (0x0F, 0x20),
              (0x07, 0x60), (0x07, 0x20), (0x03, 0x60), (0x03, 0x20)]

    def guns(self, dt):
        """DOBASE/BSGUN: scan panels from $2000 to $6000 ahead, left then right.
        Separate RNG reads emulate probabilities, not the POKEY polynomial phase.
        """
        g=self.g
        if self.pt_live or self.dive>0:return
        mask,cmp_=self.TGPROB[min(7,self.hard)]
        if self.logic_ticks & mask:return
        first=(int(self.x)&~0x7ff)+0x2400
        cap=panel_cap(self.hard,self.port_on)
        for o in sorted(self.objs,key=lambda o:(o.x,o.side,o.level)):
            if o.kind!='gun' or not o.alive or not first<=o.x or o.x-self.x>=0x6000:continue
            above=self.z-o.z
            if not 0<=above<0x800:continue
            rnd=g.rng.randrange(256)
            if above>=0x400:rnd=(rnd*g.rng.randrange(256))>>8
            if rnd<cmp_:continue
            used={s.slot for s in self.shots if s.alive}
            slot=next((i for i in range(6-cap,6) if i not in used),None)
            if slot is None:return
            self.shots.append(PanelShot((o.x,o.side*0x380,o.z),o.side,slot))
            self.fired_count+=1;self.max_live_shots=max(self.max_live_shots,len(used)+1)
            g.board.cmd('AUDTL')

    # -------------------------------------------------------------- lasers
    def on_laser(self, x, y):
        g = self.g
        cam=GroundCamera();cam.pos=g.cam.pos;cam.fr=g.cam.fr
        best=None
        for shot in self.shots:
            c=shot.center_at(IDENTITY,cam.pos)
            if shot.alive and shot.hit(c,x,y):
                depth=c[0]*2
                if best is None or depth<best[0]:best=(depth,shot)
        for o in self.objs:
            if not o.alive or o.kind == "catwalk":
                continue
            ahead = o.x - self.x
            if ahead < 200 or ahead > VIEW:
                continue
            c = cam.to_cam((o.x, o.y * 0.92, o.z))
            p = cam.proj(c)
            if not p:
                continue
            rad = max(12.0, 420 * 512 / c[0])
            if (p[0] - x) ** 2 + (p[1] - y) ** 2 < rad * rad:
                if best is None or c[0] < best[0]:
                    best = (c[0], o)
        if best:
            o = best[1]
            if isinstance(o, PanelShot):
                self.destroy_shot(o)
            else:
                o.alive = False
                g.board.cmd("AUDSX")
                pos = (o.x, o.y, o.z)
                if o.kind == "gun":
                    g.add_score(g.data.scores["TSCTRT"])     # 100
                    self.fx.extend(explode_model(g, ["WG1", "WG2", "WG3"], pos, Frame(),
                                                 (0, -o.side * 400, 0), vg.RED, speed=900, scale=2.0,
                                                 life=1.0))
                else:
                    g.add_score(g.data.scores["TSCPNL"])     # 50
                    self.fx.append(Sparks(pos, 16, 1200, 0.5, vg.GREEN))
        # proton torpedoes: laser impact point on the floor near the port
        if self.port_on and not self.pt_live:
            d = cam.fr.to_world((512, x, y - vg.VGOFFY))
            if d[2] < -1e-6:
                t = (FLOOR_Z - cam.pos[2]) / d[2]
                hx = cam.pos[0] + d[0] * t
                hy = cam.pos[1] + d[1] * t
                if 0 <= hx-self.x <= 0x7000 and abs(hy) <= 0x200 and abs(hx - self.port_x) <= 0x200:
                    self.launch_torpedo()

    def launch_torpedo(self):
        if self.pt_live:return
        g=self.g
        self.pt_live=True
        self.pt=[int(self.x)+0x100,int(self.y),int(self.z)]
        # FRPTGN clears the existing gun pool, scoring the shots it hits.
        for shot in self.shots:self.destroy_shot(shot)
        self.shots.clear()
        g.board.cmd("PMSF2")
        g.board.cmd("AUDPH")

    def move_torpedo(self):
        if not self.pt_live or self.pt is None:return
        p=self.pt
        p[0]=min(self.port_x,p[0]+0x600)
        dist=max(0,self.port_x-p[0])
        p[2]=min(p[2],dist-0x1000)
        limit=dist>>4
        p[1]=max(-limit,min(limit,p[1]))

    def torpedo_positions(self):
        if not self.pt_live or self.pt is None:return ()
        x,y,z=self.pt
        return ((x,y+0x80,z),(x,y-0x80,z))

    # -------------------------------------------------------------- end of trench
    def reach_end(self):
        g=self.g
        if self.pt_live:
            self.end_state="hit"
            if g.wave>=3 and g.wave&1:g.board.cmd("SPKGRE")
        else:
            self.end_state="miss"
            g.glow=0
            dead=g.hit_player(crash=True)
            if not dead:g.board.cmd("SPKR2N")
        self.end_t=0.0

    def update_end(self,dt):
        g=self.g
        self.end_t+=dt
        # PHIB0B/PHEB0B reset the same trench, without a two-second
        # artificial flashing hold. Dead players retain their death phase.
        if self.end_t<.05-1e-10:return
        g.volleys.clear();g.fire_cool=0.0
        if self.end_state=="hit":
            from .finale import DeathStarExplosion
            g.goto(DeathStarExplosion(g))
        elif g.dead:
            from .finale import PlayerDeath
            g.goto(PlayerDeath(g,self))
        else:
            g.goto(Trench(g,rerun=True,layout=self.layout,retry_hard=self.hard))

    # -------------------------------------------------------------- draw
    def draw(self, dl):
        g = self.g
        cam=GroundCamera();cam.pos=g.cam.pos;cam.fr=g.cam.fr
        x0 = self.x
        from .trench_geometry import draw_structure
        draw_structure(dl, cam, x0, self.end_x, self.layout['segs'])
        models = g.data.models
        for o in self.objs:
            ahead = o.x - x0
            if ahead < -600 or ahead > VIEW:
                continue
            b = 0.85
            pos = (o.x, o.y, o.z)
            fr = LEFT if o.side < 0 else RIGHT
            if o.kind == "panel":
                if o.alive:
                    models["WPN"].draw(cam, dl, pos, fr, vg.GREEN, b, WALL_SCALE)
            elif o.kind == "gun":
                if o.alive:
                    models["WGA"].draw(cam, dl, pos, fr, vg.RED, b, WALL_SCALE,
                                       colors={"red": vg.RED, "red_bright": vg.RED})
            else:
                if o.hit_t > 0:
                    models["WFG"].draw(cam, dl, pos, fr, "flash", 1.0, WALL_SCALE,
                                       colors={"flash": "flash"})
                else:
                    models["WFF"].draw(cam, dl, pos, fr, FF_CUES[o.cue], b, WALL_SCALE)
        # exhaust port on the floor
        if 0 < self.port_x - x0 < VIEW:
            models["PORT"].draw(cam, dl, (self.port_x, 0, FLOOR_Z), Frame(), vg.GREEN, 1.0, WALL_SCALE,
                                colors={"green": vg.GREEN, "turquoise": vg.TURQ,
                                        "red_bright": vg.RED, "red": vg.RED})
        # VWPTGN: two turquoise GNT stamps, separated by +/- $80.
        for pos in self.torpedo_positions():
            c=sm.pre2(IDENTITY,tuple(int(v-w) for v,w in zip(pos,cam.pos)))
            if not sm.in_view(c):continue
            q=sm.perspective(c)
            if q is None:continue
            # PTVW binary/linear scaling loop and GNT0 fuseball artwork.
            d=c[0];binary=6
            while True:
                binary-=1
                if not binary:break
                d=(d<<1)&0xffff
                if d&0x8000:break
            from .deathstar_explosion import avg_scale
            scale=10*avg_scale(0x7000|(binary<<8)|((d>>8)&0x7f))
            for a,b in [((0,0),(0,2)),((6,2),(0,0)),((0,0),(4,-2)),((0,-4),(0,0)),((0,0),(-4,-2)),((-4,4),(0,0))]:
                dl.line(q[0]+a[0]*scale,q[1]+a[1]*scale*vg.ASPECT,q[0]+b[0]*scale,q[1]+b[1]*scale*vg.ASPECT,vg.TURQ)
        for s in self.shots:
            s.draw_panel(dl,IDENTITY,g.cam.pos,g.frame)
        for e in self.fx:
            e.draw(cam, dl, g.frame)
        g.draw_lasers(dl)
        if not g.dead:
            g.draw_crosshair(dl)
        g.draw_hud(dl)
        # messages
        if (self.rerun and self.ph_tim <= 4) or self.end_state == "miss":
            g.message(dl, "MSD", scale=2.0, y=312) # VEWBS retry message
        elif self.force_msg_t > 0:
            s = vg.fmt_score(self.force_score())
            x = g.font.draw(dl, s, -320, vg.VGRW7, "flash")
            g.font.draw(dl, " FOR USING THE FORCE", x, vg.VGRW7, "flash")
        elif g.first_wave and self.port_on and not self.pt_live:
            g.message(dl, "EXH", scale=2.0, y=312)                  # EXHAUST PORT AHEAD
        elif self.t < 4 and self.q_frc == 0 and (g.frame // 15) % 2:
            g.message(dl, "USE")                  # USE THE FORCE
        elif self.has_catwalks and 4 <= self.t < 7 and (g.frame // 15) % 2:
            g.message(dl, "ACW", y=vg.VGRW7)      # AVOID CATWALKS


# wall object frames: object +Y points out of the wall into the trench (BJGROT / BJFROT flip)
LEFT = Frame()
RIGHT = Frame((1, 0, 0), (0, -1, 0), (0, 0, 1))


class DiveToTrench(Phase):
    """GROUND TO BASE TRENCH TRANSITION - handled by Trench's built-in roll-over"""

    def enter(self):
        self.g.goto(Trench(self.g))
