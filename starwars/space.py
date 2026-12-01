"""
space.py - SPACE WAVES (PHISP1/PHESP1, PHISP2/PHESP2) and the turn toward the
Death Star (PHIS0G..PHES1G).

Wave make-up comes from WSCPU.MAC: TSPWAV -> SET A1..A6 -> groups of three
(TWV1A, TRTH1D ...) starting 7C00 units ahead in the TBG formation slots.
The default flight logic now runs the original choreography tables through
a native Python interpreter (choreography.py). The earlier simple steering
remains available solely for A/B comparison.
"""
import math

from . import vg
from .entities import Fireball, explode_model, draw_stars, Sparks
from .game import src_frames
from .math3d import (FOCAL, Frame, look_frame, vadd, vsub, vmul, vlen, norm, dot, depth_bright)
from .screens import Phase, draw_deathstar
from .tracking import SpaceTracking
from . import choreography as ch
from .mathbox import rotate, ONE
from .yoke import CUR_L, CUR_R, CUR_B, CUR_T
from .space_shot import SpaceFireball
from . import space_math as sm

# ------------------------------------------------------------------ wave tables (WSCPU.MAC)
FORMATION = {   # .WB name, y, z   (x is always 7C00)
    "1A": [(0, 1), (-1, 0), (1, 0)],
    "1B": [(0, 1), (-1, 0), (1, 0)],
    "1C": [(0, 1), (-1, 0), (1, 0)],
    "1D": [(-2, 0), (2, 0), (0, 2)],
}
GROUPS = {      # TWVxx -> (shape, begin-slot) x3
    "TWV1A": [("TIE", "1A", 0), ("TIE", "1A", 1), ("TIE", "1A", 2)],
    "TWV1B": [("TIE", "1B", 0), ("TIE", "1B", 1), ("TIE", "1B", 2)],
    "TWV1C": [("TIE", "1C", 0), ("TIE", "1C", 1), ("TIE", "1C", 2)],
    "TWV1D": [("TIE", "1D", 0), ("TIE", "1D", 1), ("TIE", "1D", 2)],
    "TRTH1D": [("TIE", "1D", 0), ("TIE", "1D", 1), ("RTH", "1D", 2)],
    "TWV2A": [("TIE", "1A", 0), ("TIE", "1A", 1), ("TIE", "1A", 2)],
    "TWV2B": [("TIE", "1B", 0), ("TIE", "1B", 1), ("TIE", "1B", 2)],
    "TWV2C": [("TIE", "1C", 0), ("TIE", "1C", 1), ("TIE", "1C", 2)],
    "TWV2D": [("TIE", "1D", 0), ("TIE", "1D", 1), ("TIE", "1D", 2)],
}
GROUPS["TWV2Z"] = GROUPS["TWV2A"] + GROUPS["TWV2D"] + GROUPS["TWV2B"] + GROUPS["TWV2D"] + \
    GROUPS["TWV2C"] + GROUPS["TWV2D"]
SETS = [
    ["TWV1A", "TWV2B", "TWV2C", "TWV2Z"],
    ["TWV1B", "TRTH1D", "TWV2D", "TWV2C", "TWV2Z"],
    ["TWV1C", "TRTH1D", "TWV2D", "TWV2A", "TWV2B", "TWV2C", "TWV2Z"],
    ["TRTH1D", "TWV2D", "TWV2A", "TWV2B", "TWV2C", "TWV2Z"],
    ["TWV1D", "TRTH1D", "TWV2C", "TWV2D", "TWV2B", "TWV2Z"],
    ["TRTH1D", "TWV2D", "TWV2B", "TWV2D", "TWV2C", "TWV2Z"],
]
LIVES = {"TIE": 1, "RTH": 4}    # .WS TIE,1  /  .WS RTH,4

PLAYER_SPEED = 1800.0


class Alien:
    def __init__(self, kind, pos, vel):
        self.kind = kind
        self.pos = pos
        self.vel = vel
        self.fr = look_frame(vel)
        self.lives = LIVES[kind]
        self.state = "approach"
        self.st = 0.0
        self.side = 0.0
        self.vert = 0.0
        self.fire_t = 0.0
        self.alive = True
        self.spin = 0.0
        self.passing = False
        self.min_d = 1e9
        self.seen = False


class SpaceWave(Phase):
    def enter(self):
        g = self.g
        g.board.cmd("SPKSKP")
        g.cam.fr = Frame()
        g.cam.pos = (0.0, 0.0, 0.0)
        self.aliens = []
        self.fx = []
        self.shots = []
        self.sp_wav = min(g.wave, 31)
        self.hard = g.wave_hard(g.wave)
        self.queue = []
        self.set = SETS[min(self.sp_wav, len(SETS) - 1)]
        self.set_i = 0
        self.run_away = False
        self.q_rthv = False            # Darth seen
        self.q_shk = 9                 # shots until "I can't shake him"
        # PH.TIM starts a bit ahead on the very first wave
        self.ph = src_frames(2 * 20 - 1) if g.first_wave else 0.0
        self.music_done = set()
        self.passby = None
        self.roll = 0.0
        self.spawn_t = 0.0
        self.tracking = SpaceTracking()
        self.original_choreo = not (g.opts.get("legacy_choreography",False) or g.opts.get("legacy_camera",False))
        if self.sp_wav >= 6:
            self.set = SETS[4 + (self.sp_wav & 1)]
        self.source_clock = 0.0
        self.source_tick = 0
        self.source_projection = self.original_choreo and not g.opts.get("legacy_space_math",False)
        if self.original_choreo:
            for _ in range(3): self.spawn()

    # -------------------------------------------------------------- spawning (ADASHP)
    def next_ship(self):
        if not self.queue:
            name = self.set[min(self.set_i, len(self.set) - 1)]
            self.set_i += 1
            self.queue = [(kind,slot,i, ('2' if name.startswith('TWV2') else '1')+slot[1]+str(i+1)) for kind,slot,i in GROUPS[name]]
        return self.queue.pop(0)

    def spawn(self):
        g = self.g
        kind, slot, i, script = self.next_ship()
        oy, oz = FORMATION[slot][i]
        fr = g.cam.fr
        pos = vadd(g.cam.pos, vadd(vmul(fr.f, 0x7C00),
                                   vadd(vmul(fr.r, oy * 0x400 * 1.6), vmul(fr.u, oz * 0x400 * 1.6))))
        vel = vmul(fr.f, -4500.0)
        a = Alien(kind, pos, vel)
        a.slot = next(i for i in range(3) if all(not other.alive or other.slot != i for other in self.aliens))
        a.flight_fr = fr.copy()  # interim steering basis, independent of view tracking
        a.side = self.g.rng.uniform(-1, 1)
        a.vert = self.g.rng.uniform(-1, 1)
        a.fire_t = self.g.rng.uniform(0.8, 2.5)
        if self.original_choreo:
            a.rows = ch.START_ROWS
            a.pos = (0x7c00, oy*0x400, oz*0x400)
            a.vel = (0,0,0)
            a.fr = ch.frame_from_rows(a.rows)
            a.choreo = ch.Choreography('TCH'+script)
            a.status = 0
        self.aliens.append(a)

    # -------------------------------------------------------------- update
    def update(self, dt):
        super().update(dt)
        g = self.g
        g.clamp_cursor()
        legacy = g.opts.get("legacy_camera", False)
        if legacy:
            self.steer_player(dt)
        self.ph += dt
        self.music()
        if g.dead:
            self.die()
            return
        if self.original_choreo:
            self.source_clock += dt
            while self.source_clock >= 0.05-1e-12:
                self.source_clock -= 0.05
                self.tick_choreography()
                if g.dead:
                    self.die()
                    return
        else:
            # Previous prototype, retained for A/B comparison.
            if not self.run_away:
                self.spawn_t -= dt
                alive = sum(1 for a in self.aliens if a.alive)
                if alive < 3 and self.spawn_t <= 0:
                    self.spawn()
                    self.spawn_t = 0.45
            for a in self.aliens:
                self.move_alien(a, dt)
            self.aliens = [a for a in self.aliens if a.alive]
            if not legacy:
                if g.roll_kick:
                    self.tracking.roll_ticks = 7 if g.roll_kick > 0 else -7
                    g.roll_kick = 0.0
                self.tracking.advance(dt,g.cam,self.aliens,self.run_away)
                g.cam.pos = vadd(g.cam.pos, vmul(g.cam.fr.f, PLAYER_SPEED*dt))
        for s in self.shots:
            if self.source_projection:
                continue  # MOVAM is updated at the original game tick
            s.update(dt)
            d = vlen(vsub(s.pos, g.cam.pos))
            if d < 520 and s.alive:
                s.alive = False
                self.fx.append(Sparks(s.pos, 18, 1500, 0.5, vg.RED))
                if g.hit_player():
                    self.die()
                    return
        self.shots = [s for s in self.shots if s.alive]
        for e in self.fx:
            e.update(dt)
        self.fx = [e for e in self.fx if e.alive]
        g.update_lasers(dt, True, self.on_laser)
        # PHESP2: once every drone has run away, head for the Death Star
        if self.run_away and not self.aliens:
            g.goto(ToDeathStar(g, self if self.source_projection else None))

    def tick_choreography(self):
        g=self.g
        self.source_tick += 1
        if self.source_projection:
            self.tick_space_shots()
            if g.dead: return
        random_flags = g.rng.getrandbits(8) & (ch.R1|ch.R2)
        for a in sorted(self.aliens,key=lambda a:a.slot):
            if not a.alive: continue
            if self.run_away or a.state=='flee':
                # CPURET: pull Y/Z toward centre, then retreat to +X overflow.
                a.state='flee'
                x,y,z=a.pos
                def centre(v,n,step):
                    h=v>>8
                    if h>=n+step: h-=step
                    if h<=-n-step: h+=step
                    return h*256+(v&255)
                y,z=centre(y,7,2),centre(z,6,3)
                if x+0x400<=32767: x+=0x400
                elif abs(y>>8)<=8 and abs(z>>8)<=8: a.alive=False
                a.pos=(x,y,z)
                continue
            if self.source_projection:
                self.view_status(a)
            twist,move=a.choreo.tick(a.status)
            if a.spin>0:
                a.spin=max(0,a.spin-.05)
                a.rows=rotate(a.rows,'roll',5696,15362)
                a.pos=tuple(max(-0x7d00,min(0x7cff,int(p+v*.05))) for p,v in zip(a.pos,a.vel))
            else:
                a.rows,a.pos,vel=ch.advance(a.rows,a.pos,twist,move)
                a.vel=tuple(v*20 for v in vel)
            target=(0x1000 if twist&ch.T9 else 0,0,0)
            local=(sm.pre2 if self.source_projection else ch.local)(a.rows,tuple(t-p for t,p in zip(target,a.pos)))
            x,y,z=local
            status=random_flags
            if 0<=x<0x4000:
                status |= ch.AV
                if (sum(sm.squares((y,z))) if self.source_projection else ((y*y+z*z)>>14))<=0x20: status |= ch.AS
            # Keep prototype shot timer / projectile model in this stage.
            # Use the source's aim/visibility checks to supply C$AG to VM.
            before=len(self.shots)
            self.alien_audio_and_fire(a,.05,allow_fire=(x>0x800 and not twist&ch.T9 and a.spin<=0), source_local=local if self.source_projection else None)
            if len(self.shots)>before: status |= ch.AG
            if a.spin<=0: a.rows=ch.aim(a.rows,twist,local)
            a.fr=ch.frame_from_rows(a.rows)
            a.status=status
        self.aliens=[a for a in self.aliens if a.alive]
        if not self.run_away and len(self.aliens)<3: self.spawn()
        if g.roll_kick:
            self.tracking.roll_ticks=7 if g.roll_kick>0 else -7
            g.roll_kick=0.0
        self.tracking.tick(g.cam,self.aliens,self.run_away,source_world=self.source_projection)
        if self.source_projection:
            return
        # VIEW status for next CPU tick; projection remains prototype scale.
        for a in self.aliens:
            c=g.cam.to_cam(a.pos); p=g.cam.proj(c)
            ds=sum(v*v for v in a.pos)>>14
            if ds<=0x900: a.status|=ch.PM
            if ds<=0x100: a.status|=ch.PN
            if p and abs(p[0])<480 and -552<p[1]<408:
                a.status|=ch.PV
                rad=max(20,g.data.models[a.kind].radius*FOCAL/c[0]*.9)
                if abs(p[0]-g.input.x)+abs((p[1]-g.input.y)/vg.ASPECT)<rad*3: a.status|=ch.PS

    def source_center(self,a):
        return sm.pre2(self.tracking.effective_rows(),a.pos)

    def view_status(self,a):
        p=self.source_center(a)
        ds=sm.distance_sq(p)
        if ds is not None:
            if ds<=0x900:a.status|=ch.PM
            if ds<=0x100:a.status|=ch.PN
        if sm.in_view(p):
            a.status|=ch.PV
            q=sm.perspective(p)
            if q and abs(q[0]-self.g.input.x)+abs(q[1]-self.g.input.y)<=3*sm.hit_size(p): a.status|=ch.PS

    def music(self):
        g = self.g
        T = self.ph
        marks = [(2.0, "theme"), (10.0, "THB"), (20.0, "DES"), (21.0, "go")]
        for t, what in marks:
            if T >= t and what not in self.music_done:
                self.music_done.add(what)
                if what == "theme":
                    g.board.cmd("PMDAR" if (g.wave >= 3 and g.wave & 1) else "PMTH5")
                elif what == "THB":
                    g.board.cmd("PMTHB")
                elif what == "DES":
                    g.board.cmd("PMDES")
                elif what == "go":
                    self.run_away = True      # PH$SP2: CPURET - drones run away

    def steer_player(self, dt):
        g = self.g
        fr = g.cam.fr
        dx = g.input.x / 450.0
        dy = (g.input.y - vg.VGOFFY) / 420.0

        def dz(v):
            return 0.0 if abs(v) < 0.12 else (v - math.copysign(0.12, v)) / 0.88
        fr.yaw(dz(dx) * 1.25 * dt)
        fr.pitch(dz(dy) * 1.0 * dt)
        # bank a little into turns, plus the "roll if hit" kick (S.ROL)
        target_roll = dz(dx) * 0.35 + g.roll_kick
        g.roll_kick *= (1 - 2.5 * dt)
        fr.roll((target_roll - self.roll) * 3.0 * dt)
        self.roll += (target_roll - self.roll) * 3.0 * dt
        fr.orthonormalize()
        g.cam.pos = vadd(g.cam.pos, vmul(fr.f, PLAYER_SPEED * dt))

    def move_alien(self, a, dt):
        g = self.g
        cam = g.cam
        P = cam.pos
        rel = vsub(a.pos, P)
        dist = vlen(rel)
        a.st += dt
        flight = cam.fr if g.opts.get("legacy_camera", False) else a.flight_fr
        speed = 5200.0 + self.hard * 150
        if a.spin > 0:                       # Vader knocked into a spin
            a.spin -= dt
            a.fr.roll(9 * dt)
            a.fr.yaw(3 * dt)
            a.fr.orthonormalize()
            a.pos = vadd(a.pos, vmul(a.vel, dt))
            return
        if self.run_away:
            a.state = "flee"
        if a.state == "approach":
            tgt = vadd(P, vadd(vmul(flight.f, 1600), vadd(vmul(flight.r, a.side * 1500),
                                                          vmul(flight.u, a.vert * 900))))
            if dist < 2600:
                a.state, a.st = "pass", 0.0
        elif a.state == "pass":
            tgt = vadd(a.pos, vmul(norm(a.vel), 5000))
            if a.st > 1.3:
                a.state, a.st = "loop", 0.0
                a.side = g.rng.uniform(-1, 1)
                a.vert = g.rng.uniform(-1, 1)
        elif a.state == "loop":
            speed = 11000.0
            tgt = vadd(P, vadd(vmul(flight.f, 26000), vadd(vmul(flight.r, a.side * 9000),
                                                           vmul(flight.u, a.vert * 6000))))
            if vlen(vsub(tgt, a.pos)) < 7000 or a.st > 5.0:
                a.state, a.st = "approach", 0.0
        else:   # flee
            speed = 12000.0
            tgt = vadd(a.pos, vmul(norm(vadd(rel, vmul(cam.fr.u, 3000))), 10000))
            if dist > 45000 or a.st > 6:
                a.alive = False
        # steer velocity toward the target with a limited turn rate
        want = norm(vsub(tgt, a.pos))
        cur = norm(a.vel)
        turn = 2.4 * dt
        nd = norm(vadd(cur, vmul(vsub(want, cur), min(1.0, turn))))
        sp = vlen(a.vel)
        sp += (speed - sp) * min(1.0, 1.5 * dt)
        a.vel = vmul(nd, sp)
        a.pos = vadd(a.pos, vmul(a.vel, dt))
        up = vadd(flight.u, vmul(flight.r, math.sin(a.st * 1.7 + a.side * 3) * 0.6))
        a.fr = look_frame(a.vel, up)
        self.alien_audio_and_fire(a,dt)

    def alien_audio_and_fire(self,a,dt,allow_fire=True,source_local=None):
        g=self.g; cam=g.cam
        dist=vlen(vsub(a.pos,cam.pos))
        # pass-by sounds (WSMAIN: SPKELE + AUDPB on approach, AUDPS moving away)
        c = cam.to_cam(a.pos)
        ds=sm.distance_sq(self.source_center(a)) if source_local is not None else None
        passing=(ds is not None and ds<=0xa0) if source_local is not None else (dist < 0xA0 * 40 and c[0] > -500)
        if passing:
            if self.passby is None:
                self.passby = a
                a.min_d = dist
                g.board.cmd("SPKELE")
                g.board.cmd("AUDPB")
            elif self.passby is a:
                if dist <= a.min_d:
                    a.min_d = dist
                elif not a.passing:
                    a.passing = True
                    g.board.cmd("AUDPS")
        elif self.passby is a:
            self.passby = None
            a.passing = False
        # Darth in view the first time
        p = cam.proj(c)
        if a.kind == "RTH" and not self.q_rthv and p and abs(p[0]) < 500 and c[0] < 30000:
            self.q_rthv = True
            if self.sp_wav % 2 == 0:
                g.board.cmd("SPKSTA" if g.rng.random() < 0.5 else "SPKIMO")
            else:
                g.board.cmd("SPKHAV")
        # TGPROB source gating: original frame mask, compare byte and slot limit.
        if source_local is not None:
            mask,compare,limit=((15,128,1),(15,128,1),(15,128,2),(15,64,3),(7,128,4),(7,32,5),(7,32,6),(3,128,6),(3,96,6),(3,64,6),(3,48,6))[min(self.hard,10)]
            if allow_fire and a.status&ch.PV and not self.run_away and not self.source_tick&mask and g.rng.getrandbits(8)>compare and len(self.shots)<limit:
                self.fire(a)
            return
        # fire (WSGUNS FIRE GUNS)
        if allow_fire and a.state == "approach" and not self.run_away and 3500 < c[0] < 26000 and p and abs(p[0]) < 520:
            a.fire_t -= dt
            if a.fire_t <= 0 and len(self.shots) < 2 + self.hard // 4:
                a.fire_t = max(1.3, 4.0 - self.hard * 0.18) * g.rng.uniform(0.7, 1.3)
                self.fire(a)

    def fire(self, a):
        g = self.g
        P = g.cam.pos
        speed = 6500.0 + self.hard * 200
        lead = (0,0,0) if self.original_choreo else vmul(g.cam.fr.f, PLAYER_SPEED * vlen(vsub(P, a.pos)) / speed)
        aim = vadd(P, lead)
        v = vmul(norm(vsub(aim, a.pos)), speed)
        self.shots.append(SpaceFireball(a.pos) if self.source_projection else Fireball(a.pos, v, life=6.0))
        g.board.cmd("AUDTC")
        if self.q_shk > 0 and (not self.source_projection or self.tracking.target is a):
            self.q_shk -= 1
            if self.q_shk == 0:
                g.board.cmd("SPKSHK")      # "I can't shake him!"

    def tick_space_shots(self):
        # VWGUN before MVGUN: view/collision uses the current position;
        # invisible live shells are discarded, not allowed to reappear.
        g=self.g
        rows=self.tracking.effective_rows()
        for shot in self.shots:
            if not shot.alive: continue
            c=shot.center(rows)
            if not shot.visible(c):
                shot.alive=False
                continue
            q=sm.perspective(c)
            if q is not None and 2*c[0] <= 0x200+0x100+0x10:
                if CUR_L < q[0] < CUR_R and CUR_B < q[1] < CUR_T:
                    # Original VWGUN gives an active laser priority over a shield hit.
                    if (g.input.fire or g.volleys) and shot.hit(c, g.input.x,g.input.y):
                        self.destroy_shot(shot)
                    else:
                        shot.alive=False
                        self.fx.append(Sparks(shot.pos,18,1500,.5,vg.RED))
                        g.hit_player()
                    continue
            shot.tick()
        self.shots=[shot for shot in self.shots if shot.alive]

    def destroy_shot(self,shot):
        if not shot.alive:return
        shot.alive=False
        g=self.g
        g.add_score(g.data.scores["TSCSHT"])
        g.board.cmd("AUDTCZ")
        g.board.cmd("AUDSS")
        self.fx.append(Sparks(shot.pos,20,1800,.6,vg.YELLOW))

    # -------------------------------------------------------------- laser hits
    def on_laser(self, x, y):
        g = self.g
        cam = g.cam
        best = None
        for s in self.shots:
            if not s.alive: continue
            if self.source_projection:
                c=s.center(self.tracking.effective_rows())
                if s.hit(c,x,y) and (best is None or c[0]*2<best[0]):best=(c[0]*2,"shot",s)
                continue
            r = s.screen(cam)
            if r:
                (sx, sy), rad, depth = r
                if (sx - x) ** 2 + ((sy - y) / vg.ASPECT) ** 2 < rad * rad:
                    if best is None or depth < best[0]:
                        best = (depth, "shot", s)
        for a in self.aliens:
            if a.kind == "RTH" and (a.spin > 0 or a.state == "flee"):
                continue                  # already reeling / chased off
            if not a.alive: continue
            if self.source_projection:
                c=self.source_center(a)
                if not sm.in_view(c):continue
                p=sm.perspective(c)
                rad=sm.hit_size(c)
                dx,dy=abs(p[0]-x),abs(p[1]-y)
                if dx<=rad and dy<=rad and dx+dy<=rad+rad//2:
                    if best is None or c[0]*2<best[0]:best=(c[0]*2,"alien",a)
                continue
            c = cam.to_cam(a.pos)
            p = cam.proj(c)
            if not p:
                continue
            rad = max(20.0, g.data.models[a.kind].radius * FOCAL / c[0] * 0.9)
            if (p[0] - x) ** 2 + ((p[1] - y) / vg.ASPECT) ** 2 < rad * rad:
                if best is None or c[0] < best[0]:
                    best = (c[0], "alien", a)
        if not best:
            return
        _, kind, o = best
        if kind == "shot":
            self.destroy_shot(o)
        else:
            a = o
            if a.kind == "RTH":
                a.lives -= 1
                a.spin = 1.2
                if self.original_choreo: a.status |= ch.AH
                g.board.cmd("AUDSS")
                if a.lives <= 0:
                    g.add_score(g.data.scores["TSCA2D"])  # 2,000 - chased Darth off
                    a.state, a.st = "flee", 0.0
                    a.lives = 99
            else:
                a.alive = False
                g.add_score(g.data.scores["TSCA1D"])      # 1,000
                g.board.cmd("AUDSX")
                if self.passby is a:
                    g.board.cmd("AUDPBZ")
                    self.passby = None
                self.fx.extend(explode_model(g, ["TI1", "TI2", "TI3"], a.pos, a.fr, vmul(a.vel, 0.3),
                                             vg.GREEN, speed=1400))

    def die(self):
        from .finale import PlayerDeath
        self.g.goto(PlayerDeath(self.g, self))

    # -------------------------------------------------------------- draw
    def draw_world(self, dl):
        g = self.g
        cam = g.cam
        draw_stars(cam, dl, g.stars)
        if self.source_projection:
            draw_mini_deathstar(dl,self.tracking.effective_rows())
        for a in self.aliens:
            c = cam.to_cam(a.pos)
            if not a.alive or (not self.source_projection and c[0] < 80):
                continue
            m = g.data.models[a.kind]
            col = vg.GREEN if a.kind == "TIE" else vg.PURPLE
            if a.spin > 0 and (g.frame // 2) % 2:
                col = vg.WHITE
            if self.source_projection:
                center=self.source_center(a)
                if sm.in_view(center):
                    sm.draw_model(dl,m,center,a.rows,self.tracking.effective_rows(),col,0.75)
            else:
                m.draw(cam, dl, a.pos, a.fr, col, depth_bright(c[0], 3000, 32000, 0.45))
        for s in self.shots:
            if self.source_projection:s.draw_source(dl,self.tracking.effective_rows(),g.frame)
            else:s.draw(cam, dl, g.frame)
        for e in self.fx:
            e.draw(cam, dl, g.frame)

    def draw(self, dl):
        g = self.g
        self.draw_world(dl)
        g.draw_lasers(dl)
        g.draw_crosshair(dl)
        g.draw_hud(dl)
        if self.ph < 4.0 and (g.frame // 20) % 2 == 0:
            g.message(dl, "STF", y=vg.VGRW7)            # SHOOT TIE FIGHTERS
        elif self.shots and self.ph < 12.0 and (g.frame // 20) % 2 == 0:
            g.message(dl, "SFB", y=vg.VGRW7)            # SHOOT FIREBALLS


# ------------------------------------------------------------------ to the Death Star
def deathstar_center(rows):
    # VWDTHA: far direction uses first row of the downloaded unit vectors.
    x,y,z=rows[0]
    if x<=0 or abs(y)>=x or abs(z)>=x:return None
    return sm.perspective((x,y,z))


def draw_mini_deathstar(dl,rows,scale=.5):
    q=deathstar_center(rows)
    if q is None:return
    # BMIN/BMN2: original miniature at VGSCAL+100, half base scale.
    cx,cy=q
    def path(points,col):
        dl.poly([(cx+x*scale,cy+y*scale*vg.ASPECT) for x,y in points],col,.85)
    path([(49,10),(-49,-10)],vg.WHITE)
    path([(-49,-10),(-40,-30),(-20,-46),(0,-50),(20,-46),(40,-30),(49,-10),(49,10),(40,30),(20,46),(0,50),(-20,46),(-40,30),(-49,10),(-49,-10)],vg.GREEN)
    path([(33,20),(26,16),(20,17),(13,22),(10,30),(14,37),(22,38),(33,28),(33,20),(11,34)],vg.RED)
    path([(22,38),(22,17)],vg.RED)
    path([(13,22),(22,27)],vg.RED)
    path([(17,43),(32,37),(40,19),(30,11)],vg.GREEN)
    path([(40,3),(46,-18)],vg.GREEN)


class ToDeathStar(Phase):
    """PHIS0G/PHES0G (turn) then PHIS1G/PHES1G (hyper toward the growing Death Star)"""
    def __init__(self,game,space=None):
        super().__init__(game)
        self.space=space

    def enter(self):
        g = self.g
        self.stage = 0
        self.scale = 0.35
        self.star_b = 1.0
        self.clock=0.0
        self.dt_scale=0x7780
        self.dt_step=0x0100
        if self.space: self.scale=.5
        if g.first_wave and g.wave == 4:
            pass                                # "look at the size of that thing" comes next
        else:
            g.board.cmd("SPKTHI")               # "This is Red Five, I'm going in"
            g.board.cmd("AUDRY")

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.clamp_cursor()
        if self.space:
            self.update_source(dt)
            return
        g.update_lasers(dt, False)
        g.cam.pos = vadd(g.cam.pos, vmul(g.cam.fr.f, (2500 if self.stage == 0 else 9000) * dt))
        if self.stage == 0:
            if self.t > 1.6:
                self.stage = 1
                if g.first_wave and g.wave == 4:
                    g.board.cmd("SPKSIZ")
                g.board.cmd("AUDTH")         # thrust toward the Death Star
        else:
            self.scale *= (1 + 1.25 * dt)
            self.star_b = max(0.0, self.star_b - 0.6 * dt)
            if self.scale > 16:
                if g.wave == 0:
                    from .trench import Trench
                    g.goto(Trench(g, from_space=True))
                else:
                    from .ground import Towers
                    g.goto(Towers(g))

    def update_source(self,dt):
        g=self.g
        g.update_lasers(dt,self.stage==0,self.space.on_laser if self.stage==0 else None)
        self.clock+=dt
        while self.clock>=.05-1e-12:
            self.clock-=.05
            self.space.tracking.tick(g.cam,[],True,source_world=True)
            if self.stage==0:
                self.space.tick_space_shots()
                if g.dead:
                    self.space.die();return
                if self.space.tracking.rows[0][0]>=0x3f00:
                    self.stage=1
                    if g.first_wave and g.wave==4:g.board.cmd("SPKSIZ")
                    g.board.cmd("AUDTH")
            else:
                self.dt_scale=(self.dt_scale-(self.dt_step>>8))&0xff7f
                self.dt_step+=0x60
                self.scale=32*2**(2-((self.dt_scale>>8)&7))*(1-(self.dt_scale&255)/256)
                self.star_b=max(0,self.star_b-2/128)
                if self.dt_scale<=0x7310:
                    if g.wave==0:
                        from .trench import Trench
                        g.goto(Trench(g,from_space=True))
                    else:
                        from .ground import Towers
                        g.goto(Towers(g))
                    return
        for e in self.space.fx:e.update(dt)
        self.space.fx=[e for e in self.space.fx if e.alive]

    def draw(self, dl):
        g = self.g
        if self.space:
            draw_stars(g.cam,dl,g.stars,self.star_b)
            rows=self.space.tracking.effective_rows()
            if self.stage==0:
                draw_mini_deathstar(dl,rows)
                for shot in self.space.shots:shot.draw_source(dl,rows,g.frame)
                for e in self.space.fx:e.draw(g.cam,dl,g.frame)
                g.draw_lasers(dl)
            else:
                q=deathstar_center(rows)
                if q:draw_deathstar(g,dl,*q,self.scale)
            g.draw_crosshair(dl)
            g.draw_hud(dl)
            return
        draw_stars(g.cam, dl, g.stars, self.star_b)
        if self.stage == 0:
            s = 0.3 + self.t * 0.05
            x = 400 - self.t * 250
            draw_deathstar(g, dl, x, vg.VGOFFY, s, 0.8)
        else:
            draw_deathstar(g, dl, 0, vg.VGOFFY, self.scale, 1.0)
        g.draw_hud(dl)
