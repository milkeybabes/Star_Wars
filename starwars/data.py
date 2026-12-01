"""
data.py - loads sw_data.json (generated from the 1983 source by
tools/extract_source.py) and draws the 3D models the way OBJDRW / BJGDRW do.
"""
import json
import os

from .math3d import NEAR, vadd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "data", "sw_data.json")


class Model:
    """points + a draw program of ('M'ove / 'L'ine, point index, colour tag)"""

    def __init__(self, name, d):
        self.name = name
        self.pts = [tuple(p) for p in d["pts"]]
        self.ops = [(o[0], o[1], o[2]) for o in d["ops"]]
        self.radius = max((abs(c) for p in self.pts for c in p), default=1)

    def draw(self, cam, dl, pos, fr, color, bright=1.0, scale=1.0, colors=None):
        """pos: world position, fr: Frame (object orientation), color: default colour
        colors: dict mapping colour tags from ground objects ('top','base','red'...)"""
        to_cam = cam.to_cam
        cache = {}

        def cp(i):
            c = cache.get(i)
            if c is None:
                p = self.pts[i]
                w = fr.to_world((p[0] * scale, p[1] * scale, p[2] * scale))
                c = to_cam(vadd(pos, w))
                cache[i] = c
            return c

        cur = None
        for op, idx, tag in self.ops:
            if idx >= len(self.pts):
                continue
            p = cp(idx)
            if op == "L" and cur is not None:
                col = color
                if colors and tag in colors:
                    col = colors[tag]
                cam.line_cam(dl, cur, p, col, bright)
            cur = p


class GameData:
    def __init__(self, path=DATA_PATH):
        with open(path) as f:
            d = json.load(f)
        self.raw = d
        self.models = {k: Model(k, v) for k, v in d["models"].items()}
        self.font = d["font"]
        self.deathstar = d["deathstar"]
        self.messages = d["messages"]
        self.msg_by_name = {m["name"]: m for m in self.messages if m["name"]}
        self.mazes = d["mazes"]
        self.trench = d["trench"]
        self.sound_commands = d["sound_commands"]
        self.scores = d["scores"]

    def message(self, name):
        return self.msg_by_name.get(name)

    def message_block(self, first, last):
        """all messages from the one named `first` through the one named `last`"""
        out, on = [], False
        for m in self.messages:
            if m["name"] == first:
                on = True
            if on:
                out.append(m)
            if on and m["name"] == last:
                break
        return out
