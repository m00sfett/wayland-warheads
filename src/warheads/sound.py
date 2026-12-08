"""Sound effects: pools of QSoundEffect per cue, with loops for engines and shells in flight."""
import sys

from PySide6.QtCore import QUrl

from . import sfx
from .paths import CACHE


FIRE_SFX = ("fire_mini", "fire_shell", "fire_triple", "fire_heavy", "fire_quake", "fire_laser", "fire_quake",
            "fire_nuke", "shield")
BOOM_SFX = ("boom_mini", "boom_m", "boom_s", "boom_l", "boom_m", "boom_mini", "boom_m", "boom_l", "boom_mini")
FLY = ("fly_mini", "fly_shell", "fly_triple", "fly_heavy", "fly_quake", "fly_mini", "fly_quake", "fly_nuke",
       "fly_mini")


class Sound:
    POOL = {"boom_s": 3, "boom_m": 3, "boom_l": 2, "thud": 2, "click": 2, "fire_shell": 2}

    def __init__(self, settings):
        self.settings = settings
        self.fx = {}
        self.turn = {}
        try:
            from PySide6.QtMultimedia import QSoundEffect
            paths = sfx.build(CACHE / "sfx")
        except Exception as e:   # no audio stack: play silently
            print(f"Sound disabled: {e}", file=sys.stderr)
            return
        for name, path in paths.items():
            pool = []
            for _ in range(self.POOL.get(name, 1)):
                fx = QSoundEffect()
                fx.setSource(QUrl.fromLocalFile(str(path)))
                if name == "engine" or name.startswith("fly_"):
                    fx.setLoopCount(QSoundEffect.Loop.Infinite.value)
                pool.append(fx)
            self.fx[name] = pool
            self.turn[name] = 0

    def volume(self):
        return 0.0 if self.settings["mute"] else self.settings["volume"] / 100

    def play(self, name, gain=1.0):
        pool = self.fx.get(name)
        if not pool or self.volume() == 0:
            return
        fx = pool[self.turn[name] % len(pool)]
        self.turn[name] += 1
        fx.setVolume(self.volume() * gain)
        fx.play()

    def loop(self, name, on, gain=1.0):
        pool = self.fx.get(name)
        if not pool:
            return
        fx = pool[0]
        if on and self.volume() > 0:
            fx.setVolume(self.volume() * gain)
            if not fx.isPlaying():
                fx.play()
        elif fx.isPlaying():
            fx.stop()

    def stop_all(self):
        for pool in self.fx.values():
            for fx in pool:
                fx.stop()
