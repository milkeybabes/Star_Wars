"""
math3d.py - what the Star Wars "Matrix Processor" (math box) did in hardware:
rotate points into the viewer's frame and divide by depth.

World axes follow the source:  X forward, Y right, Z up.
Screen:  sx = Y/X * F         sy = Z/X * F * ASPECT + VGOFFY
"""
import math

from .vg import ASPECT, VGOFFY, clip_line

FOCAL = 640.0     # perspective scale in AVG x units
NEAR = 60.0


def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def vmul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def vlen(a): return math.sqrt(dot(a, a))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    l = vlen(a) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


class Frame:
    """orthonormal basis: f(orward) r(ight) u(p) expressed in world coords"""
    __slots__ = ("f", "r", "u")

    def __init__(self, f=(1, 0, 0), r=(0, 1, 0), u=(0, 0, 1)):
        self.f, self.r, self.u = f, r, u

    def copy(self):
        return Frame(self.f, self.r, self.u)

    def yaw(self, a):        # turn right for +a
        c, s = math.cos(a), math.sin(a)
        f, r = self.f, self.r
        self.f = norm(vadd(vmul(f, c), vmul(r, s)))
        self.r = norm(vsub(vmul(r, c), vmul(f, s)))

    def pitch(self, a):      # nose up for +a
        c, s = math.cos(a), math.sin(a)
        f, u = self.f, self.u
        self.f = norm(vadd(vmul(f, c), vmul(u, s)))
        self.u = norm(vsub(vmul(u, c), vmul(f, s)))

    def roll(self, a):       # right wing down for +a
        c, s = math.cos(a), math.sin(a)
        r, u = self.r, self.u
        self.r = norm(vsub(vmul(r, c), vmul(u, s)))
        self.u = norm(vadd(vmul(u, c), vmul(r, s)))

    def orthonormalize(self):
        # X fwd, Y right, Z up is right-handed:  f x r = u,  u x f = r
        self.f = norm(self.f)
        self.r = norm(cross(self.u, self.f))
        self.u = cross(self.f, self.r)

    def to_world(self, p):
        return (self.f[0] * p[0] + self.r[0] * p[1] + self.u[0] * p[2],
                self.f[1] * p[0] + self.r[1] * p[1] + self.u[1] * p[2],
                self.f[2] * p[0] + self.r[2] * p[1] + self.u[2] * p[2])

    def to_local(self, d):
        return (dot(self.f, d), dot(self.r, d), dot(self.u, d))


def look_frame(direction, up=(0, 0, 1)):
    f = norm(direction)
    r = cross(up, f)
    if vlen(r) < 1e-6:
        r = cross((0, 1, 0), f)
    r = norm(r)
    return Frame(f, r, cross(f, r))


class Camera:
    def __init__(self):
        self.pos = (0.0, 0.0, 0.0)
        self.fr = Frame()
        self.shake = (0.0, 0.0)

    def to_cam(self, p):
        return self.fr.to_local(vsub(p, self.pos))

    def proj(self, c):
        """camera-space point -> screen (x, y) or None if behind"""
        if c[0] <= NEAR:
            return None
        k = FOCAL / c[0]
        return (c[1] * k + self.shake[0], c[2] * k * ASPECT + VGOFFY + self.shake[1])

    def world_to_screen(self, p):
        return self.proj(self.to_cam(p))

    def line_cam(self, dl, a, b, color, bright=1.0):
        """draw a camera-space segment with near-plane clipping"""
        if a[0] <= NEAR and b[0] <= NEAR:
            return
        if a[0] <= NEAR or b[0] <= NEAR:
            t = (NEAR + 1 - a[0]) / (b[0] - a[0])
            m = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
            if a[0] <= NEAR:
                a = m
            else:
                b = m
        pa, pb = self.proj(a), self.proj(b)
        seg = clip_line(pa[0], pa[1], pb[0], pb[1], -560, 560, -640, 640)
        if seg:
            dl.line(seg[0], seg[1], seg[2], seg[3], color, bright)

    def line_world(self, dl, a, b, color, bright=1.0):
        self.line_cam(dl, self.to_cam(a), self.to_cam(b), color, bright)


def depth_bright(x, near=2000.0, far=30000.0, lo=0.35):
    if x <= near:
        return 1.0
    if x >= far:
        return lo
    return 1.0 - (1.0 - lo) * (x - near) / (far - near)
