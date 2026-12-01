"""
finale.py - death (PHIS0D/PHIG0D/PHIB0D), Death Star explosion (PHIDX1-3)
and the bonus count between waves (PHINXT/PHENXT).
"""
import math

from . import vg
from .entities import draw_stars
from .math3d import Frame, vadd, vmul
from .screens import Phase, GameOver, draw_deathstar


class PlayerDeath(Phase):
    """the view keeps rolling the wrong way while the shield is gone (2 seconds)"""

    def __init__(self, game, prev):
        super().__init__(game)
        self.prev = prev

    def enter(self):
        self.g.board.cmd("SPKSKP")

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.cam.fr.roll(-2.2 * dt)
        g.cam.fr.pitch(0.4 * dt)
        g.cam.fr.orthonormalize()
        g.cam.pos = vadd(g.cam.pos, vmul(g.cam.fr.f, 1200 * dt))
        g.update_lasers(dt, False)
        if self.t > 2.0:
            g.goto(GameOver(g))

    def draw(self, dl):
        g = self.g
        if hasattr(self.prev, "draw_world"):
            self.prev.draw_world(dl)
            g.draw_hud(dl)
        else:
            self.prev.draw(dl)
        if (g.frame // 6) % 2:
            g.message(dl, "SHG")              # SHIELD GONE
        dl.flash = max(dl.flash, 0.15 if (g.frame // 3) % 2 else 0.0)


class DeathStarExplosion(Phase):
    """PHIDX1..3: receding planet, then the original vector shockwave."""
    def enter(self):
        from .deathstar_explosion import Shockwave
        g=self.g
        self.stage=1
        self.scale=16.0
        self.logic_clock=0.0
        self.zoom_ticks=0
        self.shockwave=Shockwave()
        g.board.cmd("PMEND")
        g.cam.fr=Frame()
        g.cam.pos=(0.0,0.0,0.0)
        g.volleys.clear()

    def update(self,dt):
        super().update(dt)
        self.logic_clock+=dt
        while self.logic_clock>=.05-1e-10:
            self.logic_clock-=.05
            if self.stage==1:
                self.zoom_ticks+=1
                # Clip-calibrated smooth receding planet; the archived DT.SCL
                # sequence is not yet reconciled with the recorded ROM.
                self.scale=16.0*2**(-4*self.zoom_ticks/54)
                if self.zoom_ticks>=54:self.stage=2
            else:
                if self.shockwave.tick():self.g.board.cmd("AUDDF")
                if not self.shockwave.phase:
                    self.g.goto(NextWave(self.g));return

    def draw(self,dl):
        g=self.g
        if self.stage==1:
            draw_deathstar(g,dl,0,vg.VGOFFY,self.scale)
        elif self.shockwave.phase==1:
            from .space import draw_mini_deathstar
            from .mathbox import IDENTITY
            draw_mini_deathstar(dl,IDENTITY,scale=1.0)
        if self.stage==2:self.shockwave.draw(dl)
        g.draw_crosshair(dl)
        g.draw_hud(dl)


class NextWave(Phase):
    """PHENXT: PH.TIM counts 4,3,2,1,0,-1,-2 about once a second"""

    def enter(self):
        g = self.g
        self.ph = 4
        self.tick = 0.0
        self.lines = []
        self.port_scored = False

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.cam.pos = vadd(g.cam.pos, (4000 * dt, 0, 0))
        self.tick += dt
        if self.tick < 0.8:
            return
        self.tick = 0.0
        self.ph -= 1
        sc = g.data.scores
        if self.ph == 3:
            g.add_score(sc["TSCPRT"])                    # exhaust port 25,000
            self.lines.append(("EXHAUST PORT", sc["TSCPRT"]))
        elif self.ph == 2:
            n = max(0, g.shields)
            g.add_score(sc["TSCSHL"] * n)                # SCRSHL 5,000 per unit
            self.lines.append(("ENERGY", n))
        elif self.ph == 1:
            cap = g.opts["shields"]
            bonus = g.opts["bonus_shields"]
            if bonus:
                added = min(bonus, max(0, cap - g.shields))
                g.shields += added
                self.lines.append(("ADDED", added) if added else ("FULL", 0))
                g.board.cmd("AUDRY")
        elif self.ph == 0:
            if g.first_wave and g.wave > 0:              # SCRWAV - starting wave bonus
                key = "TSCBN%d" % min(4, g.wave)
                g.add_score(sc[key])
                self.lines.append(("WAVEBONUS", sc[key]))
        elif self.ph == -2:
            g.wave = min(98, g.wave + 1)
            if g.wave < 5:
                g.bump = min(4, g.bump + 1)
            g.dif = min(15, g.dif + g.bump)
            g.first_wave = False
            from .space import SpaceWave
            g.goto(SpaceWave(g))

    def draw(self, dl):
        g = self.g
        draw_stars(g.cam, dl, g.stars)
        f = g.font
        g.message(dl, "DSD", center=False)
        g.draw_crosshair(dl)
        for kind, v in self.lines:
            if kind == "ENERGY":
                g.message(dl, "BRE", center=False)
                f.center(dl, f"5,000  X  {v}", 144, "flash")
                f.center(dl, vg.fmt_score(5000 * v), 100, vg.WHITE)
            elif kind == "ADDED":
                g.message(dl, "BSE", center=False)
                f.center(dl, str(v), 112, vg.WHITE)
            elif kind == "FULL":
                f.center(dl, "SHIELD AT FULL STRENGTH", 72, "flash")
            elif kind == "WAVEBONUS":
                g.message(dl, "BON", center=False)
                f.center(dl, vg.fmt_score(v), -110, "flash", 1.3)
        g.draw_hud(dl)
