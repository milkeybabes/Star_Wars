"""
game.py - the main loop logic.  Mirrors WSMAIN.MAC's structure: a PHASE
variable selects an init routine (PHIxxx) and an execute routine (PHExxx);
here each phase is a class with enter()/update()/draw().

This module never imports pygame: input arrives in Game.input, output is a
vg.DisplayList and sound-board command names.
"""
import json
import math
import os
import random

from . import vg
from .data import GameData
from .entities import LaserVolley, stars_init
from .math3d import Camera
from .yoke import Yoke, CUR_L, CUR_R, CUR_B, CUR_T
from .cockpit import draw_cockpit, draw_sight
from .dips import DEFAULT_OPTIONS, COIN_UNITS, BONUS_COINS

TICK = 1.0 / 60.0         # we run at 60 Hz;  the 6809 code counted "20. = 1 second"
SRC_SEC = 1.0 / 20.0      # one source frame


def src_frames(n):
    return n * SRC_SEC


class Input:
    def __init__(self):
        self.x = 0.0          # crosshair, AVG units
        self.y = vg.VGOFFY
        self.target = None  # None = direct logical input for deterministic tests/replays
        self.fire = False
        self.fire_pressed = False
        self.start_pressed = False
        self.coin_pressed = False
        self.coin_b_pressed = False
        self.typed = ""        # keyboard letters (initials entry convenience)

    def end_frame(self):
        self.fire_pressed = False
        self.start_pressed = False
        self.coin_pressed = False
        self.coin_b_pressed = False
        self.typed = ""



MAX_CREDITS = 18

HISCORE_FILE = os.path.join(os.path.expanduser("~"), ".starwars_py_hiscores.json")
DEFAULT_HISCORES = [
    ["JED", 300000], ["GRR", 260000], ["NMA", 230000], ["RUS", 200000], ["MHS", 180000],
    ["DLH", 160000], ["EDL", 140000], ["PMC", 120000], ["SWG", 100000], ["MAX", 80000],
]


class Game:
    def __init__(self, data=None, board=None, seed=None, options=None):
        self.data = data or GameData()
        self.font = vg.Font(self.data.font)
        if board is None:
            from .audio import NullBoard
            board = NullBoard()
        self.board = board
        self.rng = random.Random(seed)
        random.seed(seed)
        self.opts = DEFAULT_OPTIONS.copy()
        if options:
            self.opts.update(options)
        self.input = Input()
        self.yoke = Yoke()
        self.cam = Camera()
        self.frame = 0
        self.t = 0.0
        self.stars = stars_init()
        self.credit_units = 0
        self.bonus_coin_progress = 0
        self.freeze_steps = 0
        self.coinspk = 0
        self.next_attract_music = 400.0
        self.music_rng = random.Random(seed)
        self.hiscores = self.load_hiscores()
        self.reset_player()
        self.phase = None
        self.paused = False
        from .screens import Attract, CabinetService
        self.goto(CabinetService(self) if self.opts["service_mode"] else Attract(self))

    @property
    def credits(self):
        return self.credit_units // 2

    @property
    def partial_credit(self):
        return bool(self.credit_units % 2)

    def insert_coin(self, mech="a"):
        if self.opts["free_play"]:
            return
        units = self.opts["coin_a" if mech == "a" else "coin_b"]
        # COIN69: multiplier first, bonus from paid unit coins, then conversion.
        threshold, award = BONUS_COINS[self.opts["bonus_coin_adder"]]
        if threshold:
            bonuses, self.bonus_coin_progress = divmod(self.bonus_coin_progress + units, threshold)
            units += bonuses * award
        self.credit_units = min(MAX_CREDITS * 2,
                                self.credit_units + units * COIN_UNITS[self.opts["coinage"]])

    def update_coin_speech(self):
        # WSMAIN IFRAME: first whole credit -> FOR, further credit -> ALW once.
        n = self.credits
        if not n:
            self.coinspk = 0
        elif not self.coinspk:
            self.board.cmd("SPKFOR")
            self.coinspk = n
        elif n > self.coinspk:
            self.board.cmd("SPKALW")
            self.coinspk = 255

    def consume_credit(self):
        if self.opts["free_play"]:
            return True
        if not self.credits:
            return False
        self.credit_units -= 2
        return True

    # ---------------------------------------------------------------- persistent
    def load_hiscores(self):
        try:
            with open(HISCORE_FILE) as f:
                h = json.load(f)
            if isinstance(h, list) and h:
                return h[:10]
        except Exception:
            pass
        return [list(x) for x in DEFAULT_HISCORES]

    def save_hiscores(self):
        try:
            with open(HISCORE_FILE, "w") as f:
                json.dump(self.hiscores, f)
        except Exception:
            pass

    def is_hiscore(self):
        return self.score > self.hiscores[-1][1]

    # ---------------------------------------------------------------- player state (PHESG1)
    def reset_player(self):
        self.score = 0
        self.shields = self.opts["shields"]      # S.GAS: 6..9 units
        self.wave = 0                            # GM.WAV (0 based)
        self.dif = self.opts["difficulty"]       # GM.DIF
        self.bump = 0                            # GM.BMP
        self.first_wave = True                   # SC.FWV == 0
        self.shield_old = self.shields
        self.shield_hit_t = -100.0
        self.glow = 0.0                          # S.GLW - shield flash / invulnerable time
        self.roll_kick = 0.0                     # S.ROL
        self.q_ghit = False                      # Q.GHIT - first gun hit speech
        self.volleys = []
        self.pair = 0
        self.fire_cool = 0.0
        self.dead = False
        self.last_add = 0
        self.last_add_t = 0.0
        self.used_force = False

    def wave_hard(self, sub_wave):
        """WV.HRD = min(15, wave + difficulty)"""
        return min(15, min(31, sub_wave) + self.dif)

    # ---------------------------------------------------------------- phases
    def goto(self, phase):
        self.phase = phase
        phase.enter()

    def update(self, dt=TICK):
        if self.paused:
            self.input.end_frame()
            return
        # Coin switches are independent of the game tick, even in freeze mode.
        if self.input.coin_pressed:
            self.insert_coin('a')
        if self.input.coin_b_pressed:
            self.insert_coin('b')
        self.update_coin_speech()
        if self.opts['freeze'] and not self.opts['service_mode']:
            if self.input.fire_pressed:
                self.freeze_steps = 3  # 3 host updates = one nominal 20 Hz game tick
            if not self.freeze_steps:
                self.board.update(dt)
                self.input.end_frame()
                return
            self.freeze_steps -= 1
        self.frame += 1
        self.t += dt
        if self.glow > 0:
            self.glow = max(0.0, self.glow - dt)
        if self.input.target is not None:
            if self.opts.get("raw_yoke", False):
                self.input.x, self.input.y = self.input.target
            else:
                self.yoke.request(*self.input.target)
                self.input.x, self.input.y = self.yoke.advance(dt)
            self.clamp_cursor()
        self.phase.update(dt)
        self.board.update(dt)
        self.input.end_frame()

    def render(self):
        dl = vg.DisplayList(self.frame)
        self.phase.draw(dl)
        if self.paused:
            self.font.center(dl, "PAUSED", 0, vg.WHITE, 1.5)
        return dl

    # ---------------------------------------------------------------- scoring (WSGAS ADUSCR)
    def add_score(self, n):
        self.score += n
        self.last_add = n
        self.last_add_t = self.t

    # ---------------------------------------------------------------- shields (BG1GLW + DO1GAS)
    def hit_player(self, crash=False, glow_time=0.8):
        """one unit of deflector energy lost; returns True if this killed us"""
        if self.glow > 0 or self.dead:
            return False
        self.glow = glow_time
        self.roll_kick = self.rng.choice((-1, 1)) * 0.6
        if crash:
            self.board.cmd("AUDCR")
        else:
            self.board.cmd("AUDSH")
            if not self.q_ghit:
                self.q_ghit = True
                if self.shields > 3:
                    self.board.cmd("SPKHIT")
                    self.board.cmd("AUDRS")
        self.shield_old = self.shields
        self.shield_hit_t = self.t
        self.shields -= 1
        if self.shields < 0:
            self.shields = -1
            self.dead = True
            return True
        if self.shields == 0:
            self.board.cmd("SPKLOS")
            self.board.cmd("AUDDR")
        elif self.shields == 1:
            self.board.cmd("AUDRC")
        elif self.shields == 2:
            self.board.cmd("SPKR2T")
            self.board.cmd("AUDRD")
        return False

    # ---------------------------------------------------------------- player lasers (WSLAZR)
    def update_lasers(self, dt, allow=True, on_hit=None):
        self.fire_cool = max(0.0, self.fire_cool - dt)
        if allow and self.input.fire and self.fire_cool <= 0 and len(self.volleys) < 3:
            self.volleys.append(LaserVolley(self.input.x, self.input.y, self.pair,
                                            full_beam=getattr(self.phase,"full_beam",False)))
            self.pair ^= 1
            self.fire_cool = 0.16
            self.board.cmd("AUDXL")
            if hasattr(self.phase, "on_fire"):
                self.phase.on_fire()
            # collision is resolved against the view at the moment of firing,
            # as the 6809 did (CLBLZ etc.) - the bolts are just the picture
            if on_hit:
                on_hit(self.input.x, self.input.y)
                if getattr(self.phase,"pt_live",False):self.volleys[-1].resolved=True
        for v in self.volleys:
            v.update(dt)
        self.volleys = [v for v in self.volleys if not v.done]

    def draw_lasers(self, dl):
        for v in self.volleys:
            v.draw(dl)

    def clamp_cursor(self):
        i = self.input
        i.x = max(CUR_L, min(CUR_R, i.x))
        i.y = max(CUR_B, min(CUR_T, i.y))

    # ---------------------------------------------------------------- HUD
    def draw_crosshair(self, dl, highlight=False):
        x, y = self.input.x, self.input.y
        draw_cockpit(dl, x, y)
        draw_sight(dl, x, y, vg.YELLOW if highlight else vg.TURQ)

    def draw_hud(self, dl, wave_label=True):
        from .hud import draw_hud
        draw_hud(self, dl, wave_label)

    def message(self, dl, name, color=None, scale=1.0, y=None, center=True):
        m = self.data.message(name)
        if not m:
            return
        c = color if color is not None else vg.COLOR_NAMES.get(m["color"], vg.WHITE)
        yy = m["y"] if y is None else y
        if center:
            self.font.center(dl, m["text"], yy, c, scale)
        else:
            self.font.draw(dl, m["text"], m["x"], yy, c, scale)

    def text_block(self, dl, msgs, color=None, scale=1.0):
        for m in msgs:
            c = color if color is not None else vg.COLOR_NAMES.get(m["color"], vg.WHITE)
            self.font.draw(dl, m["text"], m["x"], m["y"], c, scale)
