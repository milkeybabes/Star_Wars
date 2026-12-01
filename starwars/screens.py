"""
screens.py - attract mode, "SELECT A DEATH STAR", game over, initials.
Text and positions come from TCMES.MAC.
"""
import math

from . import vg
from .entities import draw_stars
from .math3d import vadd, vmul


def draw_deathstar(game, dl, cx, cy, scale, bright=1.0, trench_color=vg.WHITE):
    """the Death Star picture from WSVROM ("DEATH STAR PICS") - units are -50..50"""
    ds = game.data.deathstar
    vg.draw_picture(dl, ds["BSCIR"], cx, cy, scale, vg.GREEN, bright)
    vg.draw_picture(dl, ds["BSTRN"], cx, cy, scale, trench_color, bright)
    vg.draw_picture(dl, ds["BSDSH"], cx, cy, scale, vg.RED, bright)
    vg.draw_picture(dl, ds["BSNSD"], cx, cy, scale, vg.RED, bright * 0.8)
    vg.draw_picture(dl, ds["BSFRM"], cx, cy, scale, vg.GREEN, bright * 0.7)


class Phase:
    def __init__(self, game):
        self.g = game
        self.t = 0.0

    def enter(self):
        pass

    def update(self, dt):
        self.t += dt

    def draw(self, dl):
        pass


class CabinetService(Phase):
    """Read-only Python cabinet diagnostic; not Atari's ROM/RAM hardware test."""
    def enter(self):
        self.g.board.stop_all()

    def draw(self, dl):
        from .dips import describe
        g = self.g
        f = g.font
        f.center(dl, 'CABINET OPTIONS', 480, vg.WHITE, 1.3)
        for i, (name, value) in enumerate(describe(g.opts)):
            y = 360 - i*62
            f.draw(dl, name, -470, y, vg.GREEN)
            f.draw(dl, value, 160, y, vg.YELLOW)
        f.center(dl, 'PYTHON DIAGNOSTIC - READ ONLY', -340, vg.WHITE)
        f.center(dl, 'COINS 5 / 6   CREDITS '+str(g.credits), -395, vg.CYAN if hasattr(vg,'CYAN') else vg.WHITE)
        f.center(dl, 'ESC TO EXIT', -460, vg.WHITE)


# ------------------------------------------------------------------------ attract
class Attract(Phase):
    PAGES = ("title", "instructions", "scoring", "hiscores")
    PAGE_TICKS = (512, 512, 512, 256)
    PAGE_TIME = 25.6  # source banner duration, 20 Hz

    def enter(self):
        self.g.board.stop_all()
        self.g.cam.pos = (0.0, 0.0, 0.0)
        from .math3d import Frame
        self.g.cam.fr = Frame()
        self.page = 3
        self.g.next_attract_music = self.g.t + 400.0

    def update(self, dt):
        super().update(dt)
        g = self.g
        # stars drift a different way on each page (SMVBNR / SMVINS / SMVSCR / SMVHIS)
        dirs = [(1, 0, 1), (0, -1, 0), (0, 0, 1), (1, 0, 0)]
        d = dirs[self.page % 4]
        g.cam.pos = vadd(g.cam.pos, vmul(d, 6000 * dt))
        duration = self.PAGE_TICKS[self.page] / 20
        if self.t >= duration:
            self.t -= duration
            self.page = (self.page + 1) % len(self.PAGES)
        # STRTCK: extreme yoke positions select instructions or scores.
        if g.input.x <= -384 and self.page != 1:
            self.page, self.t = 1, 0.0
        elif g.input.x >= 384 and self.page != 3:
            self.page, self.t = 3, 0.0
        if g.opts["attract_music"] and g.t >= g.next_attract_music:
            g.board.cmd(g.music_rng.choice(("PMBEN", "PMCNT", "PMEND", "PMRRP",
                                             "PMTHB", "PMTH5", "PMREB", "PM4TH", "PMDAR")))
            g.next_attract_music += 400.0
        if (g.input.fire_pressed or g.input.start_pressed) and g.consume_credit():
            g.goto(StartGame(g))

    def draw(self, dl):
        g = self.g
        draw_stars(g.cam, dl, g.stars, 0.8)
        page = self.PAGES[self.page]
        f = g.font
        from .attract_art import draw_logo, draw_crawl
        from .hud import digits
        tick = int(self.t * 20 + 1e-8)
        # VWMES, without the gameplay shield gauge.
        f.draw(dl, 'SCORE', -408, vg.VGRW1, vg.RED)
        digits(f, dl, g.score, 8, -480, vg.VGRW3, vg.GREEN)
        f.draw(dl, 'WAVE', 384, vg.VGRW1, vg.RED)
        digits(f, dl, g.wave+1 if g.score else 0, 2, 312, vg.VGRW1, vg.GREEN, commas=False)
        if page == "title":
            draw_logo(dl, tick+1)
            draw_crawl(g, dl, tick+1)
        elif page in ("instructions", "scoring"):
            # VWPAGE: release one message every eight ticks, scroll scoring
            # from $3c0 at eight units/tick, fade near the end.
            # TCMES MOUT2 subtracts MSYOFF: enter from below in AVG y-up coordinates.
            instructions = page == "instructions"
            msgs = g.data.message_block("FLI", "FLZ") if instructions else g.data.message_block("SCR", "SCZ")
            visible = min(len(msgs), tick//8)
            offset = 0 if instructions else max(0, 0x3c0-tick*8)
            bright = max(0.06, 1.0-max(0,tick-(512-0xc0))/192)
            color = vg.RED if instructions else vg.PURPLE
            for m in msgs[:visible]:
                f.draw(dl,m['text'],m['x'],m['y']-offset,color,b=bright)
            if instructions and visible >= 4:
                f.draw(dl,str(max(6,min(9,g.opts['shields']))),84,144,vg.RED,b=bright)
        else:
            g.text_block(dl,g.data.message_block("CPY","CPZ"))
            g.message(dl, "RF2", vg.RED, center=False)
            bright=max(0.05,1.0-max(0,tick-(256-0x50))/80)
            scale=1.5
            for i,(name,sc) in enumerate(g.hiscores[:10]):
                y=(140-i*40)*scale
                f.draw(dl,f"{i+1:2d}.",-200*scale,y,vg.BLUE,scale,b=bright)
                f.draw(dl,name,-128*scale,y,vg.BLUE,scale,b=bright)
                f.draw(dl, f"{sc:,}".rjust(10),-16*scale,y,vg.BLUE,scale,b=bright)
        # VWCOIN: the extracted source messages have common top-row positions.
        # 16 source frames per alternation at the current 20 Hz timing assumption.
        flash = (int(g.t * 20) & 16) != 0
        free = g.opts["free_play"]
        if free or g.credits:
            g.message(dl, "STR", center=False)
        else:
            g.message(dl, "GVR" if flash else "INS", center=False)
        if free:
            g.message(dl, "FRE", center=False)
        elif g.credits or (g.partial_credit and flash):
            word = "CREDIT" if g.credit_units <= 2 else "CREDITS"
            f.draw(dl, word, -60, 432, vg.WHITE)
            x = -84
            if g.partial_credit:
                # The extracted font does not include VJHALF; draw the fraction.
                f.draw(dl, "1", x - 32, 444, vg.WHITE, 0.65)
                dl.line(x - 20, 432, x - 6, 454, vg.WHITE)
                f.draw(dl, "2", x - 10, 425, vg.WHITE, 0.65)
                x -= 44
            if g.credits:
                count = str(g.credits)
                f.draw(dl, count, x - f.width(count), 432, vg.WHITE)
        else:
            g.message(dl, {"1:2": "2PC", "1:1": "1CP", "2:1": "2CP"}[g.opts["coinage"]], center=False)



class StartGame(Phase):
    """PHISG1 / PHISG2"""

    def enter(self):
        g = self.g
        g.reset_player()
        g.board.cmd("SPKRED")          # "Red Five standing by"

    def update(self, dt):
        super().update(dt)
        if self.t >= 0.25:  # PHISG1 five source frames (provisional 20 Hz)
            self.g.goto(SelectDeathStar(self.g))

    def draw(self, dl):
        draw_stars(self.g.cam, dl, self.g.stars)


# ------------------------------------------------------------------------ select a death star
class SelectDeathStar(Phase):
    CHOICES = [  # wave index, centre, labels
        (0, (-250, 150)),
        (2, (0, -330)),
        (4, (250, 150)),
    ]
    RADIUS = 70.0     # x units (picture is -50..50 at scale 1.4)

    def enter(self):
        self.count = 256 / 20  # PHISDS $0100, provisional 20 Hz
        self.chosen = None
        self.chosen_t = 0

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.clamp_cursor()
        if self.chosen is None:
            self.count -= dt
            # PHESDS uses a trigger edge, not automatic fire held from start.
            if g.input.fire_pressed:
                self.on_laser(g.input.x, g.input.y)
            if self.chosen is None and self.count <= 0:
                self.choose(0)
        else:
            self.chosen_t += dt
            g.update_lasers(dt, False)
            if self.chosen_t > 1.2:
                g.wave = self.chosen
                from .space import SpaceWave
                g.goto(SpaceWave(g))

    def on_laser(self, x, y):
        if self.chosen is not None:
            return
        for wv, (cx, cy) in self.CHOICES:
            dx, dy = (x - cx), (y - cy) / vg.ASPECT
            if dx * dx + dy * dy < (self.RADIUS * 1.2) ** 2:
                self.choose(wv)
                return

    def choose(self, wv):
        self.chosen = wv
        self.g.board.cmd("AUDRY")

    def draw(self, dl):
        g = self.g
        draw_stars(g.cam, dl, g.stars, 0.6)
        blk = g.data.message_block("DS1", "DSZ")
        names = {"EASY": 0, "MEDIUM": 2, "HARD": 4, "WAVE 1": 0, "WAVE 3": 2, "WAVE 5": 4,
                 "NO BONUS": 0, "400,000": 2, "800,000": 4, "BONUS": 4}
        for m in blk:
            if m["text"] == "COUNTDOWN":
                if self.chosen is None:
                    g.font.draw(dl, m["text"], m["x"], m["y"], "flash")
                    g.font.draw(dl, str(max(0, math.ceil(self.count * 20 / 16))), m["x"] + 240, m["y"], vg.WHITE)
                continue
            wv = names.get(m["text"])
            if self.chosen is not None and wv is not None and wv != self.chosen:
                continue
            c = vg.COLOR_NAMES.get(m["color"], vg.WHITE)
            g.font.draw(dl, m["text"], m["x"], m["y"], c)
        for wv, (cx, cy) in self.CHOICES:
            if self.chosen is not None and wv != self.chosen:
                continue
            blink = self.chosen == wv and (g.frame // 4) % 2
            draw_deathstar(g, dl, cx, cy, 1.4, 1.0, vg.WHITE if not blink else vg.RED)
        g.draw_lasers(dl)
        if self.chosen is None:
            g.draw_crosshair(dl, highlight=any(
                (g.input.x-cx)**2 + ((g.input.y-cy)/vg.ASPECT)**2 < (self.RADIUS*1.2)**2
                for _, (cx,cy) in self.CHOICES))


# ------------------------------------------------------------------------ game over
class GameOver(Phase):
    """PHIEGM / PHEEGM"""

    def enter(self):
        g = self.g
        g.board.cmd("SPKSKP")
        g.board.cmd("SPKREM")        # "Remember..."
        g.board.cmd("SPKFOA")        # "...the Force will be with you, always"
        self.hi = g.is_hiscore()

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.cam.pos = vadd(g.cam.pos, vmul(g.cam.fr.f, 3000 * dt))
        if self.t > 5.0:
            if self.hi:
                g.goto(EnterInitials(g))
            else:
                a = Attract(g)
                g.goto(a)            # (Attract.enter resets the board first)
                g.board.cmd("PMBEN")  # Ben's theme when the game is lost without a high score
                a.page = 3

    def draw(self, dl):
        g = self.g
        draw_stars(g.cam, dl, g.stars, 0.7)
        g.message(dl, "GVR", y=60, scale=1.6)
        g.font.center(dl, vg.fmt_score(g.score), -40, vg.GREEN, 1.2)
        g.draw_hud(dl, False)


class EnterInitials(Phase):
    LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ.-"

    def enter(self):
        g = self.g
        g.board.cmd("PMCNT")           # Cantina band for a new high score
        self.name = ""
        self.slots = []
        cols = 10
        for i, ch in enumerate(self.LETTERS + "<"):
            r, c = divmod(i, cols)
            self.slots.append((ch, -330 + c * 74, -40 - r * 100))
        self.done_t = None

    def update(self, dt):
        super().update(dt)
        g = self.g
        g.clamp_cursor()
        if self.done_t is None:
            g.update_lasers(dt, True, self.on_laser)
            for ch in g.input.typed:
                if self.done_t is not None:
                    break
                self.add(ch)
            if self.t > 45:
                self.finish()
        else:
            g.update_lasers(dt, False)
            if self.t - self.done_t > 2.0:
                a = Attract(g)
                g.goto(a)
                a.page = 3

    def on_laser(self, x, y):
        for ch, sx, sy in self.slots:
            if abs(x - (sx + 8)) < 30 and abs(y - (sy + 12)) < 40:
                self.add(ch)
                return

    def add(self, ch):
        if ch == "<" or ch == "\b":
            self.name = self.name[:-1]
            return
        ch = ch.upper()
        if ch not in self.LETTERS:
            return
        self.name += ch
        self.g.board.cmd("AUDRY")
        if len(self.name) >= 3:
            self.finish()

    def finish(self):
        if self.done_t is not None:
            return
        g = self.g
        name = (self.name + "   ")[:3]
        g.hiscores.append([name, g.score])
        g.hiscores.sort(key=lambda e: -e[1])
        g.hiscores = g.hiscores[:10]
        g.save_hiscores()
        self.done_t = self.t

    def draw(self, dl):
        g = self.g
        g.text_block(dl, g.data.message_block("HS1", "HSZ"))
        f = g.font
        f.center(dl, (self.name + "___")[:3], 40, vg.YELLOW, 1.6)
        for ch, x, y in self.slots:
            if ch == "<":
                f.draw(dl, "RUB", x - 14, y + 4, vg.RED, 0.75)   # rub out
            else:
                f.draw(dl, ch, x, y, vg.TURQ, 1.2)
        g.draw_lasers(dl)
        g.draw_crosshair(dl)
