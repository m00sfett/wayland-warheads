"""The weapons and how hard their shells hit."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Weapon:
    name: str
    radius: float            # screen px
    damage: float
    count: int = 1
    spread: float = 0.0      # degrees between sub-shells
    ammo: int = -1           # per round, -1 = unlimited
    unlock: int = 1          # round from which it is available
    kind: str = "shell"      # shell | mini | quake | laser | nuke | shield
    quake: tuple = ()        # (width or 0 = whole field, depth, drop), screen px
    shake: float = 2.0       # screen px

    @property
    def offsets(self):
        """Angle offset of each sub-shell from the barrel, in degrees (0 for a single shell)."""
        return [(i - (self.count - 1) / 2) * self.spread for i in range(self.count)]


WEAPONS = (   # order = keys 1-9; a quake only works through the ground, a direct hit is a dud
    Weapon("Mini Shell", 9, 20, kind="mini", shake=1),
    Weapon("Shell", 16, 45),
    Weapon("Triple Shot", 12, 28, count=3, spread=5, ammo=3),
    Weapon("Big Bertha", 28, 60, ammo=2, unlock=2, shake=5),
    Weapon("Quake", 11, 0, ammo=2, unlock=3, kind="quake", quake=(560, 170, 60), shake=8),
    Weapon("Laser", 0, 70, ammo=3, unlock=4, kind="laser", shake=1),
    Weapon("Quake L", 14, 3, ammo=1, unlock=5, kind="quake", quake=(0, 260, 95), shake=12),
    Weapon("Nuke", 190, 115, ammo=1, unlock=6, kind="nuke", shake=16),
    Weapon("Interceptors", 0, 0, ammo=1, unlock=6, kind="shield", shake=0),
)
MINI, SHELL, TRIPLE, BERTHA, QUAKE, LASER, QUAKE_L, NUKE, SHIELD = range(len(WEAPONS))
IMPACT_V = (400.0, 850.0)    # screen px/s: shells at or below hit for x0.85, at or above for x1.15
DIVE_BONUS = 0.12            # extra damage for a shell coming straight down, from 45 deg on
INTERCEPT_R = 240.0          # screen px: a foreign shell this close to a shielded tank is shot down
NUKE_LEN = 4.5
LASER_GRAZE = 6.0        # screen px beside the hull that still count as a graze
LASER_GRAZE_DMG = 30
MINI_DIRECT = 100         # Mini Shell on a direct or near-direct hit: kills a bare 100-HP tank


def impact_factor(p, scale):
    """Damage factor of a shell from its speed and how steeply it comes down when it lands."""
    v = math.hypot(p.vx, p.vy) * scale
    lo, hi = IMPACT_V
    speed = 0.85 + 0.3 * min(1.0, max(0.0, (v - lo) / (hi - lo)))
    dive = math.degrees(math.atan2(-p.vy, abs(p.vx)))
    return speed * (1 + DIVE_BONUS * min(1.0, max(0.0, (dive - 45) / 45)))
