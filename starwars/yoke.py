"""WSINT DOPOTS/RHPOS/GNSITE, with a calibrated virtual potentiometer.

Real hardware auto-calibrates physical pots (RHLIM); the desktop supplies
already calibrated coordinates. Sampling/field periods are nominal, pending
MAME timing measurement. Position is signed 8.8, screen output is 10-bit.
"""
from .vg import VGOFFY

# WSVROM: signed integer expressions, division truncated toward zero.
X_MIN, X_MAX = -112, 112
Y_MIN, Y_MAX = -104, 120
CUR_L, CUR_R = X_MIN*4, X_MAX*4+3
CUR_B, CUR_T = Y_MIN*4+VGOFFY, Y_MAX*4+3+VGOFFY
POT_PERIOD = .008  # one sample per axis every other ~4 ms IRQ
FIELD_PERIOD = .024  # VGTIMR=5, next field after six IRQs if AVG halted


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def slew(position, target):
    """RHPOS: ceil magnitude to byte, then multiply by $30 or $60."""
    delta = (target << 8) + 0x80 - position
    if delta == 0:
        return position
    magnitude = min(0xf8, (abs(delta) + 255) // 256)
    step = magnitude * (0x60 if magnitude >= 0x40 else 0x30)
    # The final <=48/256 step can oscillate around target on hardware.
    return position + (step if delta > 0 else -step)


class Axis:
    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi
        self.value = self.previous = self.raw = 128
        self.position = 0

    def request(self, coord):
        # Inverse of GNSITE. Calibrated virtual 8-bit ADC (no pot drift).
        self.raw = clamp(int(round((coord - 2) / 4)) + 128, 1, 255)

    def sample(self):
        a,b,v = self.raw,self.previous,self.value
        if a >= v and b > v:
            self.value = min(a,b)
        elif a < v and b < v:
            self.value = max(a,b)
        self.previous = a

    def field(self):
        self.position = slew(self.position, clamp(self.value-128,self.lo,self.hi))

    @property
    def screen(self):
        return self.position >> 6


class Yoke:
    def __init__(self):
        self.x = Axis(X_MIN,X_MAX)
        self.y = Axis(Y_MIN,Y_MAX)
        self.pot_time = self.field_time = 0.0
        self.request(0, VGOFFY)

    def request(self, x, y):
        self.x.request(x)
        self.y.request(y-VGOFFY)

    def advance(self, dt):
        # Merge clocks in chronological order, independent of host frame size.
        while dt > 1e-12:
            step = min(dt, POT_PERIOD-self.pot_time, FIELD_PERIOD-self.field_time)
            self.pot_time += step
            self.field_time += step
            dt -= step
            if self.pot_time >= POT_PERIOD-1e-12:
                self.pot_time = 0.0
                self.x.sample(); self.y.sample()
            if self.field_time >= FIELD_PERIOD-1e-12:
                self.field_time = 0.0
                self.x.field(); self.y.field()
        return self.x.screen, self.y.screen+VGOFFY


def cockpit_shift(x,y):
    """WSSITE VWPLAN: signed high byte of SI.RS, unsigned MUL, high byte."""
    def axis(v, factor):
        n = int(v)//4
        return (-1 if n < 0 else 1) * (abs(n)*factor//256)
    return axis(x,110), axis(y-VGOFFY,80)
