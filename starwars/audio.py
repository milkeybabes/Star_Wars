"""
audio.py - a stand-in for the Star Wars sound board.

The main board only ever sends one byte per sound (DOXMT in WSXMT.MAC); the
board decides what to do with it.  We keep the same model: the game calls
board.cmd("SPKRED"), board.cmd("PMTH5"), board.cmd("AUDXL") ... using the very
names from SNDPBX.MAC, and the board routes them:

    SPK*  speech  -> one speech channel, requests queue up (like SPKIRQ)
    PM*   music   -> one music channel, a new tune replaces the old one
    AUD*  effects -> a pool of effect channels

Each name maps to starwars/sounds/<NAME>.wav, made by mame/sw_sound_rip.lua +
tools/trim_wavs.py.  Missing files are simply silent.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SOUND_DIR = os.path.join(HERE, "sounds")


class NullBoard:
    """records commands - used by the headless tests"""

    def __init__(self):
        self.log = []
        self.t = 0.0

    def cmd(self, name):
        self.log.append((round(self.t, 2), name))

    def update(self, dt):
        self.t += dt

    def stop_all(self):
        self.log.append((round(self.t, 2), "RESET"))

    def speech_busy(self):
        return False


class PygameBoard:
    # sounds that should stop when their "end" command arrives
    STOPPERS = {"AUDPBZ": "AUDPB", "AUDTCZ": "AUDTC"}

    def __init__(self, sound_dir=SOUND_DIR, music_vol=0.8, sfx_vol=0.9, speech_vol=1.0):
        import pygame
        self.pg = pygame
        self.sounds = {}
        self.missing = set()
        self.dir = sound_dir
        pygame.mixer.set_num_channels(12)
        self.ch_music = pygame.mixer.Channel(0)
        self.ch_speech = pygame.mixer.Channel(1)
        self.ch_sfx = [pygame.mixer.Channel(i) for i in range(2, 12)]
        self.vol = {"music": music_vol, "sfx": sfx_vol, "speech": speech_vol}
        self.speech_q = []
        self.playing_sfx = {}
        self.muted = False
        found = 0
        if os.path.isdir(sound_dir):
            for f in os.listdir(sound_dir):
                if f.lower().endswith(".wav"):
                    found += 1
        if not found:
            print(f"[audio] no .wav files in {sound_dir}  -  run mame/sw_sound_rip.lua then "
                  f"tools/trim_wavs.py (see README).  Playing silently.")
        else:
            print(f"[audio] {found} sound files available")

    def _get(self, name):
        s = self.sounds.get(name)
        if s is None and name not in self.missing:
            p = os.path.join(self.dir, name + ".wav")
            if os.path.exists(p):
                try:
                    s = self.pg.mixer.Sound(p)
                    self.sounds[name] = s
                except Exception as e:  # noqa
                    print("[audio] cannot load", p, e)
                    self.missing.add(name)
            else:
                self.missing.add(name)
        return s

    def cmd(self, name):
        if name in self.STOPPERS:
            ch = self.playing_sfx.pop(self.STOPPERS[name], None)
            if ch:
                ch.fadeout(120)
        if name == "SPKSKP":
            self.speech_q.clear()
            return
        s = self._get(name)
        if s is None:
            return
        if name.startswith("SPK"):
            if self.ch_speech.get_busy() or self.speech_q:
                if len(self.speech_q) < 4:
                    self.speech_q.append(s)
            else:
                self._play(self.ch_speech, s, "speech")
        elif name.startswith("PM"):
            self._play(self.ch_music, s, "music")
        else:
            free = [c for c in self.ch_sfx if not c.get_busy()]
            ch = free[0] if free else self.ch_sfx[0]
            self._play(ch, s, "sfx")
            self.playing_sfx[name] = ch

    def _play(self, ch, s, kind):
        ch.set_volume(0 if self.muted else self.vol[kind])
        ch.play(s)

    def update(self, dt):
        if self.speech_q and not self.ch_speech.get_busy():
            self._play(self.ch_speech, self.speech_q.pop(0), "speech")

    def speech_busy(self):
        return self.ch_speech.get_busy() or bool(self.speech_q)

    def stop_all(self):
        self.speech_q.clear()
        self.pg.mixer.stop()
        self.playing_sfx.clear()
        self.pg.mixer.unpause()

    def set_paused(self, paused):
        (self.pg.mixer.pause if paused else self.pg.mixer.unpause)()

    def toggle_mute(self):
        self.muted = not self.muted
        for kind, channels in (("music", [self.ch_music]), ("speech", [self.ch_speech]), ("sfx", self.ch_sfx)):
            for c in channels:
                c.set_volume(0 if self.muted else self.vol[kind])
