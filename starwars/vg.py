"""
vg.py - the 'vector generator'.

The game never touches pixels.  Like the real AVG (Atari's Analog Vector
Generator) it builds a display list of vectors every frame and a backend
(pygame, or PIL for headless tests) draws it.

Coordinates are AVG units, exactly as used in the 1983 source:
    x : -512 .. +512   (left .. right)
    y : -576 .. +576   (bottom .. top)   - y units are 2/3 the size of x
                                           units, which is why the source
                                           uses its ASPECT 3/2 macro
The 3D view is centred at y = VGOFFY (-104), with the HUD rows above it.
"""
import math

# ---------------------------------------------------------------- constants (WSVROM.MAC / WSGLOB.MAC)
VGOFFY = -104          # 3D view centre offset
VGEDGL, VGEDGR = -510, 510
VGEDGT, VGEDGB = 600, -612
VGLIMT, VGLIMB = 408, -552
VGRW0, VGRW1, VGRW2, VGRW3 = 552, 528, 504, 480
VGRW7 = 384
VGRW9 = 336
SCREEN_YMAX = 576
ASPECT = 1.5           # y units per x unit for "round" shapes

# AVG colour numbers -> RGB
BLUE, GREEN, TURQ, RED, PURPLE, YELLOW, WHITE = 1, 2, 3, 4, 5, 6, 7
PALETTE = {
    0: (0, 0, 0),
    BLUE: (70, 110, 255),
    GREEN: (40, 255, 60),
    TURQ: (40, 240, 255),
    RED: (255, 50, 40),
    PURPLE: (230, 60, 255),
    YELLOW: (255, 240, 40),
    WHITE: (255, 255, 255),
}
COLOR_NAMES = {"BLU": BLUE, "GRN": GREEN, "TRQ": TURQ, "RED": RED, "PRP": PURPLE,
               "YLW": YELLOW, "WHT": WHITE, "VJMFL": "flash"}


def rgb(c, frame=0):
    """colour number or 'flash' -> rgb tuple"""
    if c == "flash":
        # VJMFL - the source's flashing colour (cycles every few frames)
        return PALETTE[(YELLOW, WHITE, RED, WHITE)[(frame // 4) % 4]]
    if isinstance(c, tuple):
        return c
    return PALETTE.get(c, PALETTE[WHITE])


class DisplayList:
    __slots__ = ("vecs", "frame", "flash")

    def __init__(self, frame=0):
        self.vecs = []          # (x0, y0, x1, y1, (r,g,b), intensity 0..1)
        self.frame = frame
        self.flash = 0.0        # full-screen flash (shield hit / explosions)

    def line(self, x0, y0, x1, y1, color, b=1.0):
        self.vecs.append((x0, y0, x1, y1, rgb(color, self.frame), b))

    def dot(self, x, y, color, b=1.0):
        self.vecs.append((x, y, x, y, rgb(color, self.frame), b))

    def poly(self, pts, color, b=1.0, closed=False):
        c = rgb(color, self.frame)
        for i in range(len(pts) - 1):
            self.vecs.append((pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], c, b))
        if closed and len(pts) > 2:
            self.vecs.append((pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], c, b))


# ---------------------------------------------------------------- text using Ed Logg's vector font
class Font:
    def __init__(self, fontdata):
        self.g = fontdata

    def width(self, text, scale=1.0):
        w = 0
        for ch in text.upper():
            g = self.g.get(ch) or self.g.get(" ")
            w += g["advance"]
        return w * scale

    def draw(self, dl, text, x, y, color, scale=1.0, b=1.0):
        c = rgb(color, dl.frame)
        for ch in text.upper():
            g = self.g.get(ch)
            if g is None:
                g = self.g[" "]
            for s in g["strokes"]:
                dl.vecs.append((x + s[0] * scale, y + s[1] * scale,
                                x + s[2] * scale, y + s[3] * scale, c, b))
            x += g["advance"] * scale
        return x

    def center(self, dl, text, y, color, scale=1.0, b=1.0, cx=0):
        return self.draw(dl, text, cx - self.width(text, scale) / 2, y, color, scale, b)


def fmt_score(n):
    return f"{n:,}"


# ---------------------------------------------------------------- 2D pictures (Death Star from WSVROM)
def draw_picture(dl, strokes, cx, cy, scale, color=None, b=1.0):
    for s in strokes:
        x0, y0, x1, y1, bright = s[0], s[1], s[2], s[3], s[4]
        dl.line(cx + x0 * scale, cy + y0 * scale * ASPECT, cx + x1 * scale, cy + y1 * scale * ASPECT,
                color if color is not None else GREEN, b * min(1.0, 0.45 + bright / 12))


def clip_line(x0, y0, x1, y1, xmin=-512, xmax=512, ymin=-576, ymax=576):
    """Liang-Barsky clip, returns None or clipped segment"""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if p == 0:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                if t > t0:
                    t0 = t
            else:
                if t < t0:
                    return None
                if t < t1:
                    t1 = t
    return (x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy)
