"""The battlefield: terrain bitmap, tanks, shells and the physics that depend on the pixel level.

Coordinates are game pixels with y pointing UP (row 0 = bottom of the world).
One game pixel is `scale` screen pixels (the pixel level), so all tuning below is
given in screen pixels and converted per world.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .weapons import WEAPONS, Weapon


DT = 1 / 60
AIR, DIRT, GRASS, DEEP, SCORCH, SNOW, PACKED, SLUSH, WOOD, STONE = range(10)
SNOWY = (SNOW, PACKED, SLUSH)   # fresh, pressed by tracks, dirtied by flying earth
# story props stamped into the terrain: tracks crush wood up to the hull top, stone only blasts remove
# --- tuning in screen pixels (same feel at every pixel level) --------------
S_GRAVITY = 240.0
S_V_PER_POWER = 8.4      # power 100 -> 840 px/s: crosses a 3000 px screen, apex ~1470 px
S_WIND = 40.0            # max |wind| acceleration
S_DRIVE_SPEED = 60.0     # tank top speed, screen px/s
S_TANK_W, S_TANK_H, S_BARREL = 44, 20, 30
CLIMB = {1: 6, 2: 4, 3: 2}   # max step a tank climbs from a standstill, in game px per pixel level
AIM_DOWN = 15.0              # the barrel may point this far below the horizon, on either side


@dataclass
class Tank:
    name: str
    x: float
    angle: float
    color: int
    cpu: bool = False
    level: str = "normal"    # CPU skill
    slot: int = 1            # player slot 1-4: picks the drive keys
    team: str = ""           # "A" / "B" in team matches
    y: float = 0.0
    hp: float = 100.0
    power: float = 60.0
    fuel: float = 0.0
    dodged: float = 0.0      # fuel spent dodging since the last own turn
    dodge_fuel: float = 0.0  # own dodge budget for the shot in the air (dodge option short/medium/long)
    weapon: int = 1
    armed: tuple | None = None   # (angle, power) of a nuke prepared last turn
    shield: bool = False         # interceptors up until the own next turn
    vx: float = 0.0          # driving speed, game px/s
    speed: float = 1.0       # top speed factor (story: engine upgrade)
    grip: float = 0.5        # share of top speed left in snow (story: plow blade, snow chains)
    kind: str = "tank"       # tank | bunker | fortress (story enemies that never move)
    max_hp: float = 100.0
    armor: float = 0.0       # armor bonus: soaks damage before the hit points, kept for the whole match
    bogged: bool = False     # the tracks pressed snow on the last pixel
    stall: float = 0.0       # seconds the drive has pushed into a wall without moving
    heave: bool = False      # story: stalled tracks climb a wall up to the hull height
    lift: bool = False       # story: a barrel dug into a rise is raised, not a stop
    vy: float = 0.0
    fall_from: float | None = None
    shots: int = 0
    ranged: dict = field(default_factory=dict)   # CPU: shots fired at each target (slot)
    misses: dict = field(default_factory=dict)   # CPU: best miss of the last volley at each target (slot), game px
    aim_at: object = None                        # CPU: target of the volley in the air
    ammo: list = field(default_factory=lambda: [w.ammo for w in WEAPONS])
    ghosts: list = field(default_factory=list)   # trails of the last volley
    ghost_wind: float = 0.0                      # wind when that volley was fired
    smoke_t: float = 0.0
    snow: float = 0.0        # game px of snow lying on the hull (only drawn)

    @property
    def alive(self):
        return self.hp > 0

    @property
    def punch(self):
        """Shot strength from health: 1.0 at full HP down to 0.5 at 0 HP (armor does not count)."""
        return 0.5 + 0.5 * min(1.0, max(0.0, self.hp / self.max_hp))


@dataclass
class Projectile:
    x: float
    y: float
    vx: float
    vy: float
    weapon: Weapon
    owner: Tank | None = None
    age: float = 0.0
    trail: list = field(default_factory=list)


def display_angle(a):
    """Barrel angle as shown: 0 at the horizon to 90 straight up, negative below, on either side."""
    return round(a if a <= 90 else 180 - a)


def generate_heights(w, h, terrain, rng, span=1):
    """Surface height per column in game px. span: the field is that many screens wide."""
    x = np.arange(w) / w * span
    if terrain == "flat":
        base, amps, top = 0.06, (0.012, 0.006, 0.002), 0.12
    elif terrain == "mountains":
        base, amps, top = 0.09, (0.07, 0.04, 0.012), 0.25
    elif terrain == "insane":
        base, amps, top = 0.1, (0.13, 0.07, 0.02), 0.45
    else:
        base, amps, top = 0.06, (0.022, 0.011, 0.004), 0.12
    freqs = ((1, 2.2), (3, 5.5), (9, 14))
    hs = np.full(w, base * h)
    for a, (f0, f1) in zip(amps, freqs):
        hs += rng.uniform(0.6, 1) * a * h * np.sin(2 * math.pi * rng.uniform(f0, f1) * x + rng.uniform(0, 6.3))
    if terrain == "insane":   # plateaus with sheer walls
        step = max(4, int(h * 0.035))
        hs = 0.7 * np.round(hs / step) * step + 0.3 * hs     # sheer walls, but not flat tops
        for _ in range(rng.randint(3, 6) * span):
            c, half = rng.uniform(0.15, 0.85) * w, rng.uniform(0.01, 0.04) * w / span
            spike = np.clip(1 - np.abs(np.arange(w) - c) / half, 0, 1)
            hs += np.sign(spike) * (0.8 + 0.2 * spike) * rng.uniform(0.08, 0.2) * h
    return np.clip(hs, 0.02 * h, top * h)


class World:
    """The terrain bitmap plus the physics that depend on the pixel level."""

    def __init__(self, w, h, scale=1, edges="vanish"):
        self.w, self.h, self.scale, self.edges = w, h, scale, edges
        self.mat = np.zeros((h, w), np.uint8)
        s = scale
        self.g = S_GRAVITY / s
        self.v_per_power = S_V_PER_POWER / s
        self.half = max(3, round(S_TANK_W / 2 / s))
        self.th = max(3, round(S_TANK_H / s))
        self.barrel = max(4, round(S_BARREL / s))
        self.pivot = self.th * 0.72
        self.climb = CLIMB.get(s, 2)
        self.climb_run = max(self.climb + 1, round(self.th / 2))   # at full speed: half a hull
        self.version = 0
        self.dirty = None    # (x0, x1) columns changed since the last render, or None
        self.quake_phase = None
        self.boxes = []      # (x0, y0, x1, y1) of props that stop shells (story mode)

    def touch(self, x0=0, x1=None):
        x1 = self.w if x1 is None else x1
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        self.version += 1
        if self.dirty is None:
            self.dirty = (x0, x1)
        else:
            self.dirty = (min(self.dirty[0], x0), max(self.dirty[1], x1))

    def fill(self, heights):
        rows = np.arange(self.h)[:, None]
        hs = np.asarray(heights)[None, :]
        depth = hs - 1 - rows
        grass = max(2, round(5 / self.scale))
        self.mat[:] = AIR
        self.mat[depth >= 0] = DIRT
        self.mat[depth >= round(36 / self.scale)] = DEEP
        self.mat[(depth >= 0) & (depth < grass)] = GRASS
        self.touch()

    def solid(self, x, y):
        if y < 0:
            return True
        xi, yi = int(x), int(y)
        return 0 <= xi < self.w and yi < self.h and self.mat[yi, xi] != AIR

    def surface(self, x):
        """Height of the topmost solid pixel + 1 in column x."""
        col = np.nonzero(self.mat[:, int(min(self.w - 1, max(0, x)))])[0]
        return int(col[-1]) + 1 if len(col) else 0

    def support(self, x, lim, half=None):
        """Resting height under a tank (or something `half` wide) at x, looking only at rows below `lim`."""
        lim = int(min(self.h, max(0, lim)))
        i, half = int(x), self.half if half is None else half
        x0, x1 = max(0, i - half), min(self.w, i + half + 1)
        rows = np.nonzero(self.mat[:lim, x0:x1].any(axis=1))[0]
        return int(rows[-1]) + 1 if len(rows) else 0

    def body_free(self, x, y, half=None, th=None):
        i, yi = int(x), int(round(y))
        half, th = self.half if half is None else half, self.th if th is None else th
        x0, x1 = max(0, i - half), min(self.w, i + half + 1)
        return not self.mat[max(0, yi):max(0, yi + th), x0:x1].any()

    def stone_in_body(self, x, y):
        """Stone (rock, wall) in the hull box at (x, y): tracks climb dirt, stone only blasts away."""
        i, yi = int(x), int(round(y))
        x0, x1 = max(0, i - self.half), min(self.w, i + self.half + 1)
        return bool((self.mat[max(0, yi):max(0, yi + self.th), x0:x1] == STONE).any())

    # --- ballistics -----------------------------------------------------
    def step(self, p, wind, dt=DT):
        p.vx += wind / self.scale * dt
        p.vy -= self.g * dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        p.age += dt
        if self.edges == "wrap":
            p.x %= self.w
        elif self.edges == "bounce" and not 0 <= p.x < self.w:
            p.x = -p.x if p.x < 0 else 2 * self.w - p.x - 0.01
            p.vx = -p.vx * 0.85

    def collide(self, p, tanks):
        """Return 'out', 'ground', a Tank, or None."""
        if not 0 <= p.x < self.w:
            return "out"
        for t in tanks:
            if t.alive and (t is not p.owner or p.age > 0.25) \
                    and abs(p.x - t.x) <= self.half + 0.5 and t.y <= p.y <= t.y + self.th:
                return t
        if self.solid(p.x, p.y) or any(x0 <= p.x <= x1 and y0 <= p.y <= y1 for x0, y0, x1, y1 in self.boxes):
            return "ground"
        return None

    def muzzle(self, tank, angle=None):
        a = math.radians(tank.angle if angle is None else angle)
        return tank.x + self.barrel * math.cos(a), tank.y + self.pivot + self.barrel * math.sin(a)

    def launch(self, tank, angle=None, power=None, weapon=WEAPONS[1], spread=0.0):
        a = (tank.angle if angle is None else angle) + spread
        # a damaged tank's reach shrinks with its punch; reach grows with v², hence the root
        v = (tank.power if power is None else power) * self.v_per_power * math.sqrt(tank.punch)
        mx, my = self.muzzle(tank, a)
        r = math.radians(a)
        return Projectile(mx, my, v * math.cos(r), v * math.sin(r), weapon, tank)

    def fly(self, proj, wind, tanks, max_steps=1500):
        """Simulate to impact; returns (x, y) or None when it leaves sideways."""
        for _ in range(max_steps):
            self.step(proj, wind)
            hit = self.collide(proj, tanks)
            if hit == "out":
                return None
            if hit is not None:
                return proj.x, proj.y
        return None

    def beam(self, tank, angle, tanks):
        """Laser from the muzzle in a straight line until the ground or the screen edge.
        Returns (start, end, [(tank, distance to its hull in game px)]) for the other live tanks."""
        mx, my = self.muzzle(tank, angle)
        a = math.radians(angle)
        d = np.arange(0, 2 * (self.w + self.h), 0.5)
        xs, ys = mx + d * math.cos(a), my + d * math.sin(a)
        inside = (xs >= 0) & (xs < self.w) & (ys < self.h)
        n = int(np.argmin(inside)) if not inside.all() else len(d)
        xs, ys = xs[:n], ys[:n]
        xi, yi = xs.astype(int), ys.astype(int)
        hit = (yi < 0) | (self.mat[np.clip(yi, 0, self.h - 1), xi] != AIR)
        if hit.any():
            n = int(np.argmax(hit))
            xs, ys = xs[:n + 1], ys[:n + 1]
        if not len(xs):
            return (mx, my), (mx, my), []
        out = []
        for t in tanks:
            if t is tank or not t.alive:
                continue
            dx = np.maximum(np.abs(xs - t.x) - self.half, 0)
            dy = np.maximum(np.abs(ys - (t.y + self.th / 2)) - self.th / 2, 0)
            out.append((t, float(np.hypot(dx, dy).min())))
        return (mx, my), (float(xs[-1]), float(ys[-1])), out

    # --- terrain changes ------------------------------------------------
    def crater(self, cx, cy, r, scorch=0.0):
        x0, x1 = max(0, int(cx - r - 1)), min(self.w, int(cx + r + 2))
        y0, y1 = max(0, int(cy - r - 1)), min(self.h, int(cy + r + 2))
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        sub = self.mat[y0:y1, x0:x1]
        if scorch:
            rs = r * (1 + scorch)
            ys0, ys1 = max(0, int(cy - rs - 1)), min(self.h, int(cy + rs + 2))
            xs0, xs1 = max(0, int(cx - rs - 1)), min(self.w, int(cx + rs + 2))
            yy2, xx2 = np.mgrid[ys0:ys1, xs0:xs1]
            ring = self.mat[ys0:ys1, xs0:xs1]
            ring[((xx2 - cx) ** 2 + (yy2 - cy) ** 2 <= rs * rs) & (ring != AIR)] = SCORCH
            x0, x1 = min(x0, xs0), max(x1, xs1)
        sub[d2 <= r * r] = AIR
        self.touch(x0, x1)

    def shatter(self, x0, x1, depth, drop, rng, fissure=True):
        """Quake: cut out a layer of about `drop` rows (game px) low in the top `depth` rows, so
        the ground above sinks as one piece, and crack it. The drop varies smoothly along the
        quake with a little jitter per chunk: stepped, broken ground instead of noise."""
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        sinks = []
        if x0 >= x1:
            return sinks
        chunk = max(2, round(10 / self.scale))
        if self.quake_phase is None:
            self.quake_phase = rng.uniform(0, 6.3)
        for c0 in range(x0, x1, chunk):
            c1 = min(x1, c0 + chunk)
            top = max(self.surface(c) for c in range(c0, c1))
            lo = max(0, int(top - depth))
            wob = 0.8 + 0.2 * math.sin(c0 / max(4, 160 / self.scale) + self.quake_phase)
            k = min(int((top - lo) * 0.6), int(drop * wob * rng.uniform(0.92, 1.08)))
            if k > 0:
                sinks.append([c0, c1, lo, k])
        # vertical fissures
        for c in (range(x0, x1, max(6, int(48 / self.scale))) if fissure else ()):
            x, y = c + rng.uniform(-4, 4), self.surface(c)
            for _ in range(int(depth * 1.1)):
                xi = int(x)
                if 0 <= xi < self.w and 0 <= int(y) < self.h:
                    self.mat[int(y), xi] = AIR
                    if xi + 1 < self.w and self.scale == 1:
                        self.mat[int(y), xi + 1] = AIR
                x += rng.choice((-1, 0, 0, 1))
                y -= 1
        self.touch(x0, x1)
        return sinks

    def sink(self, s, step):
        """Lower columns s = [c0, c1, lo, remaining] by up to `step` rows as one rigid block, eating
        the layer at row lo. Returns the rows still to go."""
        c0, c1, lo, rem = s
        d = int(min(rem, step))
        if d > 0:
            sub = self.mat[lo:, c0:c1]
            sub[:-d] = sub[d:].copy()
            sub[-d:] = AIR
            self.touch(c0, c1)
        s[3] = rem - d
        return s[3]

    def settle(self, x0, x1, tanks, passes=2):
        """Let loose material in columns x0..x1 fall; tanks block it. Returns True if anything moved."""
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        filled = np.nonzero(self.mat[:, x0:x1].any(axis=1))[0]
        if not len(filled):
            return False
        sub = self.mat[:int(filled[-1]) + 2, x0:x1]    # nothing above the highest pixel can fall
        block = np.zeros(sub.shape, bool)
        for t in tanks:
            tx0, tx1 = max(x0, int(t.x) - self.half), min(x1, int(t.x) + self.half + 1)
            if tx0 < tx1:
                block[max(0, int(t.y)):max(0, int(t.y) + self.th), tx0 - x0:tx1 - x0] = True
        moved = False
        for k in range(passes):
            for off in (0, 1):
                lo, hi = sub[off:-1:2], sub[off + 1::2]
                n = min(len(lo), len(hi))
                lo, hi = lo[:n], hi[:n]
                fall = (lo == AIR) & (hi != AIR) & ~block[off:-1:2][:n]
                if fall.any():
                    moved = True
                    lo[fall] = hi[fall]
                    hi[fall] = AIR
        if moved:
            self.touch(x0, x1)
        return moved
