"""
entities.py - things shared by every phase: the player's lasers, enemy
fireballs ("GUNSHOT PICTURES" in WSVROM), and exploding debris (WSXPLD).
"""
import math
import random

from .math3d import Frame, FOCAL, vadd, vmul, vsub, vlen, norm, depth_bright
from . import vg
from .cockpit import laser_origins

LASER_TIME = 0.14
# "LAZAR FIRE COLORS" - the bolts shift colour as they travel
LASER_COLORS = [vg.RED, vg.YELLOW, vg.WHITE, vg.YELLOW, vg.RED]


class LaserVolley:
    def __init__(self, tx, ty, pair, full_beam=False):
        self.tx, self.ty = tx, ty
        self.t = 0.0
        self.corners = laser_origins(pair, tx, ty)
        self.done = False
        self.resolved = False
        self.full_beam = full_beam

    def update(self, dt):
        self.t += dt
        if self.t >= LASER_TIME:
            self.done = True

    def draw(self, dl):
        k = min(1.0, self.t / LASER_TIME)
        if self.full_beam:
            for cx,cy in self.corners:
                if self.resolved:
                    dl.line(cx,cy,self.tx,self.ty,vg.TURQ,1.0-k*.45)
                else:
                    # LAZVW: repeatedly halve the remaining vector; TLZFR.
                    x,y=cx,cy
                    for col,br in ((vg.TURQ,1),(vg.BLUE,1),(vg.BLUE,.8),(vg.BLUE,.5),(vg.BLUE,.25)):
                        nx,ny=(x+self.tx)/2,(y+self.ty)/2
                        dl.line(x,y,nx,ny,col,br);x,y=nx,ny
            return
        col = LASER_COLORS[int(k * (len(LASER_COLORS) - 1))]
        for cx, cy in self.corners:
            # bolt = segment sliding from the corner to the crosshair, shrinking
            a = k * 0.85
            b = min(1.0, k * 0.85 + 0.35 * (1 - k) + 0.12)
            x0, y0 = cx + (self.tx - cx) * a, cy + (self.ty - cy) * a
            x1, y1 = cx + (self.tx - cx) * b, cy + (self.ty - cy) * b
            dl.line(x0, y0, x1, y1, col, 1.0)
            dl.line(x0 + 3, y0, x1 + 1, y1, col, 0.6)


class Fireball:
    """an enemy shot. travels to where the player was aimed at; can be shot."""
    RADIUS = 160.0

    def __init__(self, pos, vel, life=6.0):
        self.pos = pos
        self.vel = vel
        self.life = life
        self.spin = random.random() * 6.28
        self.alive = True
        self.hit_player = False

    def update(self, dt):
        self.pos = vadd(self.pos, vmul(self.vel, dt))
        self.life -= dt
        self.spin += dt * 9
        if self.life <= 0:
            self.alive = False

    def draw(self, cam, dl, frame):
        c = cam.to_cam(self.pos)
        p = cam.proj(c)
        if not p:
            return
        r = max(3.0, self.RADIUS * FOCAL / c[0])
        r = min(r, 400)
        n = 8
        for i in range(n):
            a = self.spin + i * math.pi * 2 / n
            rr = r if i % 2 == 0 else r * 0.55
            x1 = p[0] + math.cos(a) * rr
            y1 = p[1] + math.sin(a) * rr * vg.ASPECT
            col = vg.RED if (i + frame // 3) % 2 else vg.WHITE
            dl.line(p[0], p[1], x1, y1, col, 1.0)
        # ring
        pts = []
        for i in range(9):
            a = -self.spin * 0.7 + i * math.pi * 2 / 8
            pts.append((p[0] + math.cos(a) * r * 0.75, p[1] + math.sin(a) * r * 0.75 * vg.ASPECT))
        dl.poly(pts, vg.RED if frame % 4 < 2 else vg.YELLOW, 0.8)

    def screen(self, cam):
        c = cam.to_cam(self.pos)
        p = cam.proj(c)
        if not p:
            return None
        return p, max(10.0, self.RADIUS * FOCAL / c[0] * 1.3), c[0]


class Debris:
    """one spinning piece of an exploded object (TI1/TI2/TI3, TW1-3, BK1-3, WG1-3)"""

    def __init__(self, model, pos, vel, fr, spin, color, life=1.6, scale=1.0, colors=None):
        self.model = model
        self.pos = pos
        self.vel = vel
        self.fr = fr
        self.spin = spin
        self.color = color
        self.life = life
        self.t = 0.0
        self.scale = scale
        self.colors = colors
        self.alive = True

    def update(self, dt):
        self.t += dt
        self.pos = vadd(self.pos, vmul(self.vel, dt))
        self.fr.yaw(self.spin[0] * dt)
        self.fr.pitch(self.spin[1] * dt)
        self.fr.roll(self.spin[2] * dt)
        self.fr.orthonormalize()
        if self.t >= self.life:
            self.alive = False

    def draw(self, cam, dl, frame):
        fade = max(0.0, 1.0 - self.t / self.life)
        col = self.color if (frame // 2) % 3 else vg.WHITE
        self.model.draw(cam, dl, self.pos, self.fr, col, bright=0.3 + 0.7 * fade, scale=self.scale,
                        colors=self.colors)


class Sparks:
    """burst of short radial streaks"""

    def __init__(self, pos, n=24, speed=2500.0, life=0.9, color=vg.YELLOW):
        self.pos = pos
        self.life = life
        self.t = 0.0
        self.alive = True
        self.color = color
        self.parts = []
        for _ in range(n):
            d = norm((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)))
            self.parts.append(vmul(d, speed * random.uniform(0.4, 1.0)))

    def update(self, dt):
        self.t += dt
        if self.t > self.life:
            self.alive = False

    def draw(self, cam, dl, frame):
        k = self.t / self.life
        for v in self.parts:
            a = vadd(self.pos, vmul(v, self.t))
            b = vadd(self.pos, vmul(v, self.t * 0.75))
            col = self.color if frame % 3 else vg.WHITE
            cam.line_world(dl, a, b, col, 1.0 - k * 0.8)


def explode_model(game, pieces, pos, fr, base_vel=(0, 0, 0), color=vg.GREEN, speed=900.0, scale=1.0,
                  colors=None, life=1.6):
    out = []
    for name in pieces:
        m = game.data.models[name]
        d = norm((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.3, 1)))
        v = vadd(base_vel, vmul(d, speed * random.uniform(0.6, 1.2)))
        spin = (random.uniform(-4, 4), random.uniform(-4, 4), random.uniform(-6, 6))
        out.append(Debris(m, pos, v, fr.copy(), spin, color, life=life, scale=scale, colors=colors))
    out.append(Sparks(pos, speed=speed * 2.5, color=vg.YELLOW))
    return out


def stars_init(n=90, spread=60000.0):
    return [(random.uniform(-spread, spread), random.uniform(-spread, spread), random.uniform(-spread, spread))
            for _ in range(n)]


def draw_stars(cam, dl, stars, bright=1.0, wrap=60000.0):
    """stars live in a box around the camera and wrap (WSSTAR)"""
    px, py, pz = cam.pos
    out = []
    for s in stars:
        x = (s[0] - px + wrap) % (2 * wrap) - wrap + px
        y = (s[1] - py + wrap) % (2 * wrap) - wrap + py
        z = (s[2] - pz + wrap) % (2 * wrap) - wrap + pz
        c = cam.to_cam((x, y, z))
        p = cam.proj(c)
        if p and -520 < p[0] < 520 and -600 < p[1] < 600:
            b = depth_bright(c[0], 5000, 60000, 0.25) * bright
            dl.dot(p[0], p[1], vg.WHITE, b)
