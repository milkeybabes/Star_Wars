"""
app.py - pygame front end: window, controls, and the vector "monitor".

Controls
  mouse            the flight yoke - the crosshair follows it (like the arcade)
  left button / SPACE / CTRL / Z   fire
  arrow keys / WASD                 move crosshair (keyboard yoke)
  joystick                          left stick = yoke, any button = fire
  ENTER / 1        start            5 / 6   coin A / B (when free play is off)
  F3 reset  F5 pause  F8 AVI recording  F9 mute  F10 bezel  F11 fullscreen  F12 screenshot  ESC quit
"""
import argparse
import sys
from pathlib import Path
from datetime import datetime

import pygame

from . import vg
from .yoke import CUR_L, CUR_R, CUR_B, CUR_T, clamp
from .audio import PygameBoard
from .game import Game, TICK
from .viewport import layout, from_pixel
from . import dips
from .avi import AviWriter, FPS as AVI_FPS, SIZE as AVI_SIZE


class VectorMonitor:
    """draws a vg.DisplayList with glow + phosphor persistence"""

    def __init__(self, size, persistence=0.55, glow=True, artwork=False):
        self.persistence = persistence
        self.glow = glow
        self.bezel_original = None
        self.bezel_scaled = None
        self.artwork = False
        if artwork:
            self.toggle_artwork(size)
        else:
            self.resize(size)

    def toggle_artwork(self, size):
        if not self.artwork and self.bezel_original is None:
            path = Path(__file__).resolve().parent / "artwork" / "bezel.png"
            try:
                self.bezel_original = pygame.image.load(str(path)).convert_alpha()
            except (OSError, pygame.error) as exc:
                print(f"[artwork] Bezel unavailable: {exc}")
                self.resize(size)
                return
        self.artwork = not self.artwork
        self.resize(size)

    def resize(self, size):
        self.w, self.h = size
        rect, art = layout(size, self.artwork)
        self.ox, self.oy, self.vw, self.vh = rect
        self.artwork_rect = art
        self.bezel_scaled = None
        if art is not None:
            self.bezel_scaled = pygame.transform.smoothscale(self.bezel_original, art[2:])
        self.phos = pygame.Surface((self.vw, self.vh))
        self.phos.fill((0, 0, 0))
        self.sx = self.vw / 1024.0
        self.sy = self.vh / 1152.0
        self.thick = max(1, int(round(self.vw / 700)))

    def to_px(self, x, y):
        return (self.ox + (x + 512) * self.sx, self.oy + (576 - y) * self.sy)

    def from_px(self, x, y):
        return from_pixel((self.ox, self.oy, self.vw, self.vh), x, y)

    def draw(self, screen, dl):
        ph = self.phos
        # phosphor decay
        k = int(255 * self.persistence)
        ph.fill((k, k, k), special_flags=pygame.BLEND_MULT)
        sx, sy = self.sx, self.sy
        line = pygame.draw.line
        t = self.thick
        glow = self.glow
        for x0, y0, x1, y1, c, b in dl.vecs:
            if b <= 0:
                continue
            p0 = ((x0 + 512) * sx, (576 - y0) * sy)
            p1 = ((x1 + 512) * sx, (576 - y1) * sy)
            b = min(1.0, b)
            col = (int(c[0] * b), int(c[1] * b), int(c[2] * b))
            if glow:
                gc = (col[0] // 4, col[1] // 4, col[2] // 4)
                line(ph, gc, p0, p1, t + 3)
            if p0 == p1:
                pygame.draw.circle(ph, col, (int(p0[0]), int(p0[1])), max(1, t))
            else:
                line(ph, col, p0, p1, t)
        if dl.flash > 0:
            f = int(min(1.0, dl.flash) * 160)
            ph.fill((f, f, f), special_flags=pygame.BLEND_ADD)
        screen.fill((0, 0, 0))
        screen.blit(ph, (self.ox, self.oy))
        if self.bezel_scaled is not None:
            screen.blit(self.bezel_scaled, self.artwork_rect[:2])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Star Wars (Atari 1983) - Python port")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--size", default="1024x768")
    ap.add_argument("--artwork", choices=("none", "bezel"), default="none", help="optional cabinet bezel (F10 toggles)")
    dips.add_arguments(ap)
    ap.add_argument("--legacy-space-math", action="store_true", help="compare with Stage 03A space projection and status")
    ap.add_argument("--legacy-choreography", action="store_true", help="compare with Stage 02B enemy movement")
    ap.add_argument("--legacy-camera", action="store_true", help="compare with Stage 02A manual camera")
    ap.add_argument("--raw-yoke", action="store_true", help="bypass Atari yoke filtering for comparison")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--no-glow", action="store_true")
    ap.add_argument("--persistence", type=float, default=0.55, help="phosphor trail 0..0.9")
    ap.add_argument("--wave", type=int, default=None, help="debug: skip the selection and start at wave N")
    ap.add_argument("--trench", action="store_true", help="debug: start directly at trench (wave 1 or --wave N)")
    ap.add_argument("--explosion", action="store_true", help="debug: preview Death Star explosion directly")
    ap.add_argument("--surface", action="store_true", help="debug: start directly at the surface (wave 2 or --wave N)")
    ap.add_argument("--avi", type=Path, help="record clean 640x480 video to this AVI file")
    ap.add_argument("--seconds", type=float, help="stop recording and exit after this many seconds (requires --avi)")
    args = ap.parse_args(argv)
    if args.seconds is not None:
        import math
        if args.avi is None or not math.isfinite(args.seconds) or args.seconds <= 0 or args.seconds > 86400:
            ap.error('--seconds requires --avi and a duration in (0, 86400]')
    if args.avi is not None and args.avi.suffix.lower() != '.avi':
        ap.error('--avi requires a filename ending in .avi')
    try:
        options = dips.from_args(args)
    except ValueError as e:
        ap.error(str(e))
    if args.show_dips:
        for name, value in dips.describe(options):
            print(f"{name:22} {value}")
        return 0
    if args.service_mode == 'on' and (args.wave is not None or args.surface or args.trench or args.explosion):
        ap.error('service mode cannot be combined with gameplay debug starts')
    options.update(raw_yoke=args.raw_yoke, legacy_camera=args.legacy_camera,
                   legacy_choreography=args.legacy_choreography, legacy_space_math=args.legacy_space_math)

    pygame.mixer.pre_init(48000, -16, 2, 512)
    pygame.init()
    pygame.display.set_caption("STAR WARS  -  Atari 1983  (Python port)")
    w, h = (int(v) for v in args.size.lower().split("x"))
    flags = pygame.RESIZABLE
    window_size = (w, h)
    screen = pygame.display.set_mode((0, 0) if args.fullscreen else window_size,
                                     pygame.FULLSCREEN if args.fullscreen else flags)
    pygame.mouse.set_visible(False)
    try:
        board = PygameBoard()
    except Exception as e:  # noqa
        print("[audio] mixer unavailable:", e)
        from .audio import NullBoard
        board = NullBoard()
    game = Game(board=board, seed=args.seed, options=options)
    if args.explosion:
        from .finale import DeathStarExplosion
        game.wave=max(0,(args.wave or 1)-1)
        game.goto(DeathStarExplosion(game))
    elif args.trench:
        from .trench import Trench
        game.wave = max(0,(args.wave or 1)-1)
        game.goto(Trench(game,from_space=True))
    elif args.surface:
        from .ground import Towers
        game.wave = max(1, (args.wave or 2) - 1)
        game.goto(Towers(game))
    elif args.wave is not None:
        from .space import SpaceWave
        game.wave = max(0, args.wave - 1)
        game.board.cmd("SPKRED")
        game.goto(SpaceWave(game))
    mon = VectorMonitor(screen.get_size(), args.persistence, not args.no_glow,
                        artwork=args.artwork == "bezel")
    clock = pygame.time.Clock()
    joy = None
    if pygame.joystick.get_count():
        joy = pygame.joystick.Joystick(0)
        joy.init()
    device = "mouse"
    target_x, target_y = 0.0, vg.VGOFFY
    acc = 0.0
    fullscreen = args.fullscreen
    inp = game.input
    capture = None
    capture_monitor = None
    capture_screen = None
    limit = max(1, round(args.seconds * AVI_FPS)) if args.seconds is not None else None

    def start_capture(path):
        nonlocal capture, capture_monitor, capture_screen, acc
        # Separate phosphor buffer at a fixed size, independent of bezel/window.
        capture_monitor = VectorMonitor(AVI_SIZE, args.persistence, not args.no_glow)
        capture_screen = pygame.Surface(AVI_SIZE)
        capture = AviWriter(path)
        acc = 0.0
        print(f"[AVI] Recording {path} (640x480, 60 fps, uncompressed DIB, OpenDML, video only)", flush=True)

    def stop_capture():
        nonlocal capture, capture_monitor, capture_screen, acc, limit
        if capture is not None:
            writer, capture = capture, None
            writer.close()
            print(f"[AVI] Saved {writer.path}: {writer.frames_total} frames, {writer.frames_total / AVI_FPS:.2f} seconds (single OpenDML AVI)", flush=True)
        capture_monitor = capture_screen = None
        acc = 0.0
        limit = None

    try:
        if args.avi is not None:
            args.avi.parent.mkdir(parents=True, exist_ok=True)
            start_capture(args.avi)
            # Do not let an idle desktop pointer select an attract page.
            device = "keyboard"
        while True:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return
                if ev.type == pygame.VIDEORESIZE and not fullscreen:
                    window_size = (ev.w, ev.h)
                    screen = pygame.display.set_mode(window_size, flags)
                    mon.resize(screen.get_size())
                if ev.type == pygame.KEYDOWN:
                    k = ev.key
                    if k == pygame.K_ESCAPE:
                        return
                    if k in (pygame.K_F11,) or (k == pygame.K_RETURN and ev.mod & pygame.KMOD_ALT):
                        if not fullscreen:
                            window_size = screen.get_size()
                        fullscreen = not fullscreen
                        screen = pygame.display.set_mode((0, 0) if fullscreen else window_size,
                                                         pygame.FULLSCREEN if fullscreen else flags)
                        mon.resize(screen.get_size())
                        continue
                    if k == pygame.K_F8:
                        if capture is not None:
                            stop_capture()
                        else:
                            folder = Path("recordings")
                            folder.mkdir(exist_ok=True)
                            path = folder / (datetime.now().strftime("starwars_%Y%m%d_%H%M%S_%f") + ".avi")
                            try:
                                start_capture(path)
                            except OSError as exc:
                                print(f"[AVI] Cannot start recording: {exc}", flush=True)
                        continue
                    if k == pygame.K_F10:
                        mon.toggle_artwork(screen.get_size())
                        continue
                    if k in (pygame.K_RETURN, pygame.K_1, pygame.K_KP_ENTER):
                        inp.start_pressed = True
                    if k == pygame.K_5:
                        inp.coin_pressed = True
                    if k == pygame.K_6:
                        inp.coin_b_pressed = True
                    if k == pygame.K_F3:
                        game = Game(board=board, seed=args.seed, options=options)
                        inp = game.input
                        mon.phos.fill((0, 0, 0))
                        if capture_monitor is not None:
                            capture_monitor.phos.fill((0, 0, 0))
                        acc = 0.0
                        continue
                    if k == pygame.K_F5 or (k == pygame.K_p and game.phase.__class__.__name__ != "EnterInitials"):
                        game.paused = not game.paused
                        if hasattr(board, "set_paused"):
                            board.set_paused(game.paused)
                        continue
                    if k == pygame.K_F9 or (k == pygame.K_m and game.phase.__class__.__name__ != "EnterInitials"):
                        if hasattr(board, "toggle_mute"):
                            board.toggle_mute()
                        continue
                    if k == pygame.K_F12:
                        folder = Path("screenshots")
                        folder.mkdir(exist_ok=True)
                        path = folder / (datetime.now().strftime("starwars_%Y%m%d_%H%M%S_%f") + ".png")
                        pygame.image.save(screen, str(path))
                        print("[screenshot]", path)
                        continue
                    if k in (pygame.K_SPACE, pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_z):
                        inp.fire_pressed = True
                    if k == pygame.K_BACKSPACE:
                        inp.typed += "\b"
                    elif ev.unicode and ev.unicode.isalpha():
                        inp.typed += ev.unicode
                if ev.type == pygame.MOUSEMOTION:
                    device = "mouse"
                if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    inp.fire_pressed = True
                if ev.type == pygame.JOYAXISMOTION and abs(ev.value) > 0.15:
                    device = "joystick"
                if ev.type == pygame.JOYBUTTONDOWN:
                    inp.fire_pressed = True
                    device = "joystick"
            keys = pygame.key.get_pressed()
            mb = pygame.mouse.get_pressed()
            inp.fire = bool(mb[0] or keys[pygame.K_SPACE] or keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]
                            or keys[pygame.K_z] or (joy and any(joy.get_button(i) for i in range(joy.get_numbuttons()))))
            # yoke
            kx = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
            ky = (keys[pygame.K_UP] or keys[pygame.K_w]) - (keys[pygame.K_DOWN] or keys[pygame.K_s])
            if kx or ky:
                device = "keyboard"
                target_x += kx * 900 * TICK
                target_y += ky * 900 * TICK
            elif device == "joystick" and joy and joy.get_numaxes() >= 2:
                jx, jy = joy.get_axis(0), -joy.get_axis(1)
                # A centred spring-loaded joystick must return to centre.
                jx = 0 if abs(jx) < 0.05 else jx
                jy = 0 if abs(jy) < 0.05 else jy
                target_x = jx * (CUR_R if jx >= 0 else -CUR_L)
                target_y = vg.VGOFFY + jy * (CUR_T-vg.VGOFFY if jy >= 0 else vg.VGOFFY-CUR_B)
            elif device == "mouse":
                target_x, target_y = mon.from_px(*pygame.mouse.get_pos())
            target_x = clamp(target_x, CUR_L, CUR_R)
            target_y = clamp(target_y, CUR_B, CUR_T)
            inp.target = (target_x, target_y)

            elapsed = clock.tick(60) / 1000.0
            if capture is not None:
                # One fixed simulation update per output frame. A slow host may
                # take longer in real time, but never skips simulated frames.
                game.update(TICK)
            else:
                acc += elapsed
                steps = 0
                while acc >= TICK and steps < 4:
                    game.update(TICK)
                    acc -= TICK
                    steps += 1
                if steps == 4:
                    acc = 0.0
            dl = game.render()
            mon.draw(screen, dl)
            pygame.display.flip()
            if capture is not None:
                capture_monitor.draw(capture_screen, dl)
                capture.write(pygame.image.tobytes(capture_screen, 'RGB'))
                if limit is not None and capture.frames_total >= limit:
                    return 0
    finally:
        try:
            stop_capture()
        finally:
            pygame.quit()


if __name__ == "__main__":
    sys.exit(main())
