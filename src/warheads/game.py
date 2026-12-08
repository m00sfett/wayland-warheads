"""Qt-free game logic: bitmap terrain, tanks, ballistics, weapons, CPU aiming.

Coordinates are game pixels with y pointing UP (row 0 = bottom of the world).
One game pixel is `scale` screen pixels (the pixel level), so all tuning below is
given in screen pixels and converted per world.
"""
import math
import random
from dataclasses import dataclass, field, replace

import numpy as np

DT = 1 / 60
AIR, DIRT, GRASS, DEEP, SCORCH, SNOW, PACKED, SLUSH = range(8)
SNOWY = (SNOW, PACKED, SLUSH)   # fresh, pressed by tracks, dirtied by flying earth

# --- tuning in screen pixels (same feel at every pixel level) --------------
S_GRAVITY = 240.0
S_V_PER_POWER = 8.4      # power 100 -> 840 px/s: crosses a 3000 px screen, apex ~1470 px
S_WIND = 40.0            # max |wind| acceleration
S_FUEL = 80.0
S_DRIVE_SPEED = 60.0
S_TANK_W, S_TANK_H, S_BARREL = 44, 20, 30
S_FALL_SAFE = 12.0
FALL_DMG_PER_S = 0.75    # damage per screen px fallen beyond the safe height
CLIMB = {1: 6, 2: 4, 3: 2}   # max step a tank climbs, in game px per pixel level
TURN_ANGLE_SPEED = 40.0
AIM_DOWN = 15.0              # the barrel may point this far below the horizon, on either side
TURN_POWER_SPEED = 25.0
MAX_PARTICLES = 1800

# Key bindings use Qt key codes (plain ints, so this module stays Qt-free).
K_ESC, K_TAB, K_BACKTAB, K_RETURN, K_ENTER = 0x01000000, 0x01000001, 0x01000002, 0x01000004, 0x01000005
K_LEFT, K_UP, K_RIGHT, K_DOWN = 0x01000012, 0x01000013, 0x01000014, 0x01000015
MAX_PLAYERS = 4
KEY_ACTIONS = (("aim_left", "Aim left"), ("aim_right", "Aim right"), ("power_up", "Power up"),
               ("power_down", "Power down"), ("fire", "Fire"), ("next_weapon", "Next weapon"),
               ("prev_weapon", "Previous weapon"),
               *((f"p{n}_{d}", f"P{n} drive {d}") for n in range(1, MAX_PLAYERS + 1) for d in ("left", "right")),
               ("menu", "Options"), ("mute", "Mute"), ("new_round", "New round"),
               ("fast_forward", "Fast-forward (CPUs only)"), ("minimize", "Minimize to tray"), ("quit", "Quit"))
# P1 drives with A/D; the others need their own pair to dodge while someone else is shooting
DRIVE_KEYS = {1: "AD", 2: "JL", 3: "FH", 4: ",."}
DEFAULT_KEYS = {"aim_left": [K_LEFT], "aim_right": [K_RIGHT], "power_up": [K_UP], "power_down": [K_DOWN],
                "fire": [ord(" "), K_RETURN, K_ENTER], "next_weapon": [K_TAB], "prev_weapon": [K_BACKTAB],
                **{f"p{n}_{d}": [ord(ks[i])] for n, ks in DRIVE_KEYS.items() for i, d in enumerate(("left", "right"))},
                "menu": [ord("O")], "mute": [ord("M")], "new_round": [ord("N")],
                "fast_forward": [ord("S")], "minimize": [ord("B")], "quit": [ord("Q")]}
MAX_KEYS = 4
KEY_LIMIT = 0x01FFFFFF       # Qt.Key_unknown and above are not real keys
# Esc always opens the menu and 1-9 pick weapons; modifiers (Shift = fine/fast aim) can't be bound
RESERVED_KEYS = {K_ESC} | {ord(str(i)) for i in range(1, 10)}
MODIFIER_KEYS = {0x01000020, 0x01000021, 0x01000022, 0x01000023, 0x01000024, 0x01001103}


def clean_keys(raw):
    """Validate key bindings. An action missing from `raw` (or not a list) gets its defaults; an
    explicit empty list stays empty. Explicit keys win over defaults of other actions."""
    out, used = {}, set()
    raw = dict(raw) if isinstance(raw, dict) else {}
    for d in ("left", "right"):        # 0.1 had one drive pair
        if f"drive_{d}" in raw and f"p1_{d}" not in raw:
            raw[f"p1_{d}"] = raw[f"drive_{d}"]
    for action, _ in KEY_ACTIONS:
        vals = raw.get(action)
        if not isinstance(vals, list):
            continue
        keys = out[action] = []
        for k in vals:
            if isinstance(k, int) and not isinstance(k, bool) and 0 < k < KEY_LIMIT \
                    and k not in RESERVED_KEYS | MODIFIER_KEYS and k not in used and len(keys) < MAX_KEYS:
                keys.append(k)
                used.add(k)
    for action, _ in KEY_ACTIONS:
        if action not in out:
            out[action] = [k for k in DEFAULT_KEYS[action] if k not in used]
            used.update(out[action])
    return {a: out[a] for a, _ in KEY_ACTIONS}


def bind_key(keys, action, key):
    """Return new bindings with `key` added to `action` (and taken away from any other action)."""
    if key in RESERVED_KEYS or key in MODIFIER_KEYS or action not in keys:
        return keys
    new = {a: [k for k in ks if k != key] for a, ks in keys.items()}
    new[action] = (new[action] + [key])[-MAX_KEYS:]
    return new


LEVELS = ["rookie", "normal", "hard", "veteran", "ace"]
KINDS = ["human"] + LEVELS + ["off"]
DEFAULT_PLAYERS = [{"name": "YOU", "kind": "human", "team": "A"}, {"name": "CPU", "kind": "normal", "team": "A"},
                   {"name": "CPU 3", "kind": "off", "team": "B"}, {"name": "CPU 4", "kind": "off", "team": "B"}]
TEAMS = ("A", "B")
COLORS = (0xFF5CE65C, 0xFFF05050, 0xFF58A8FF, 0xFFE8C440)
NAME_LEN = 10
DEFAULTS = {"players": DEFAULT_PLAYERS, "terrain": "hills", "pixel": 1, "unlock": "rounds",
            "edges": "vanish", "ghost": True, "effects": "full", "volume": 70, "mute": False,
            "teams": "off", "snow": "light", "keys": DEFAULT_KEYS}
CHOICES = {"terrain": ["flat", "hills", "mountains", "insane"],
           "pixel": [1, 2, 3],
           "unlock": ["rounds", "wins", "all"],
           "edges": ["vanish", "bounce", "wrap"],
           "ghost": [True, False],
           "effects": ["full", "reduced"],
           "teams": ["off", "sides", "random"],
           "snow": ["off", "light", "medium", "heavy"],
           "mute": [False, True]}

# aim noise: (start, decay per shot, floor); angle sd = 3.5*s deg, power sd = 6*s
AIM = {"rookie": (1.8, 0.92, 0.75), "normal": (1.0, 0.72, 0.22), "hard": (0.5, 0.72, 0.1),
       "veteran": (0.3, 0.6, 0.07), "ace": (0.17, 0.55, 0.05)}


def clean_name(v, fallback):
    name = "".join(c for c in v if c.isprintable()).strip()[:NAME_LEN] if isinstance(v, str) else ""
    return name or fallback


def clean_players(raw, difficulty=None):
    """Four player slots; at least two are always in play."""
    raw = raw if isinstance(raw, list) else []
    out = []
    for i, d in enumerate(DEFAULT_PLAYERS):
        p = raw[i] if i < len(raw) and isinstance(raw[i], dict) else {}
        kind = p.get("kind")
        if kind not in KINDS:
            kind = difficulty if i == 1 and difficulty in LEVELS else d["kind"]
        team = p.get("team") if p.get("team") in TEAMS else d["team"]
        out.append({"name": clean_name(p.get("name"), d["name"]), "kind": kind, "team": team})
    for p in out:
        if sum(q["kind"] != "off" for q in out) >= 2:
            break
        if p["kind"] == "off":
            p["kind"] = "normal"
    return out


def make_lineup(players, teams):
    """(slot, name, kind, team) of every tank in play. Teams need three tanks and both teams
    filled; otherwise everyone plays for themselves (team "")."""
    on = [(i + 1, p["name"], p["kind"], p["team"]) for i, p in enumerate(players) if p["kind"] != "off"]
    if teams == "off" or len(on) < 3 or len({e[3] for e in on}) < 2:
        return [e[:3] + ("",) for e in on]
    return on


def clean_settings(raw):
    """Validate settings from an untrusted source (config file); unknown keys are dropped."""
    out = dict(DEFAULTS)
    raw_d = raw if isinstance(raw, dict) else {}
    out["keys"] = clean_keys(raw_d.get("keys"))
    out["players"] = clean_players(raw_d.get("players"), raw_d.get("difficulty"))   # 0.1: one CPU skill
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        if k in ("keys", "players"):
            continue
        if k == "volume":
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = int(min(100, max(0, v)))
        elif k in CHOICES and v in CHOICES[k] and type(v) is type(CHOICES[k][0]):
            out[k] = v
    return out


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


WEAPONS = (   # order = keys 1-9; a quake only works through the ground, a direct hit is a dud
    Weapon("Mini Shell", 9, 20, kind="mini", shake=1),
    Weapon("Shell", 16, 45),
    Weapon("Triple Shot", 12, 28, count=3, spread=5, ammo=3),
    Weapon("Big Bertha", 28, 60, ammo=2, unlock=2, shake=5),
    Weapon("Quake", 11, 0, ammo=2, unlock=3, kind="quake", quake=(560, 170, 60), shake=8),
    Weapon("Laser", 0, 60, ammo=1, unlock=4, kind="laser", shake=1),
    Weapon("Quake L", 14, 3, ammo=1, unlock=5, kind="quake", quake=(0, 260, 95), shake=12),
    Weapon("Nuke", 190, 115, ammo=1, unlock=6, kind="nuke", shake=16),
    Weapon("Interceptors", 0, 0, ammo=1, unlock=6, kind="shield", shake=0),
)
MINI, SHELL, TRIPLE, BERTHA, QUAKE, LASER, QUAKE_L, NUKE, SHIELD = range(len(WEAPONS))
WIND_STEP = 0.2 * S_WIND     # max wind change between turn cycles (2 on the HUD's 0-10 scale)
IMPACT_V = (400.0, 850.0)    # screen px/s: shells at or below hit for x0.85, at or above for x1.15
DIVE_BONUS = 0.12            # extra damage for a shell coming straight down, from 45 deg on
INTERCEPT_R = 240.0          # screen px: a foreign shell this close to a shielded tank is shot down
# CPU: chance to raise interceptors while a foe has a nuke armed
SHIELD_CHANCE = {"rookie": 0.2, "normal": 0.5, "hard": 0.7, "veteran": 0.85, "ace": 0.95}
NUKE_LEN = 4.5
LASER_GRAZE = 6.0        # screen px beside the hull that still count as a graze
LASER_GRAZE_DMG = 30
# CPU dodging per level: (chance to react to a shot coming its way, reaction time in s)
DODGE = {"rookie": (0.1, 0.9), "normal": (0.3, 0.6), "hard": (0.5, 0.45), "veteran": (0.7, 0.3),
         "ace": (0.85, 0.2)}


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
    weapon: int = 1
    armed: tuple | None = None   # (angle, power) of a nuke prepared last turn
    shield: bool = False         # interceptors up until the own next turn
    vy: float = 0.0
    fall_from: float | None = None
    shots: int = 0
    ranged: dict = field(default_factory=dict)   # CPU: shots fired at each target (slot)
    ammo: list = field(default_factory=lambda: [w.ammo for w in WEAPONS])
    ghosts: list = field(default_factory=list)   # trails of the last volley
    ghost_wind: float = 0.0                      # wind when that volley was fired
    smoke_t: float = 0.0
    snow: float = 0.0        # game px of snow lying on the hull (only drawn)

    @property
    def alive(self):
        return self.hp > 0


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


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: int
    kind: str = "debris"     # debris | spark | smoke | ash | dust | text
    size: float = 1.0        # game px (debris) or screen px (smoke)
    text: str = ""
    age: float = 0.0


@dataclass
class Effect:
    kind: str                # blast | muzzle | nuke | shock | quake
    x: float
    y: float
    r: float                 # game px
    dur: float
    t: float = 0.0
    shake: float = 0.0       # screen px peak
    blocking: bool = True
    style: str = ""           # weapon kind for blasts
    speed: float = 0.0        # quake wave speed, game px/s
    x2: float = 0.0           # laser end point
    y2: float = 0.0


def impact_factor(p, scale):
    """Damage factor of a shell from its speed and how steeply it comes down when it lands."""
    v = math.hypot(p.vx, p.vy) * scale
    lo, hi = IMPACT_V
    speed = 0.85 + 0.3 * min(1.0, max(0.0, (v - lo) / (hi - lo)))
    dive = math.degrees(math.atan2(-p.vy, abs(p.vx)))
    return speed * (1 + DIVE_BONUS * min(1.0, max(0.0, (dive - 45) / 45)))


def display_angle(a):
    """Barrel angle as shown: 0 at the horizon to 90 straight up, negative below, on either side."""
    return round(a if a <= 90 else 180 - a)


def generate_heights(w, h, terrain, rng):
    """Surface height per column in game px."""
    x = np.arange(w) / w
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
        for _ in range(rng.randint(3, 6)):
            c, half = rng.uniform(0.15, 0.85) * w, rng.uniform(0.01, 0.04) * w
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
        self.version = 0
        self.dirty = None    # (x0, x1) columns changed since the last render, or None
        self.quake_phase = None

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

    def support(self, x, lim):
        """Resting height under a tank at x, looking only at rows below `lim`."""
        lim = int(min(self.h, max(0, lim)))
        i = int(x)
        x0, x1 = max(0, i - self.half), min(self.w, i + self.half + 1)
        rows = np.nonzero(self.mat[:lim, x0:x1].any(axis=1))[0]
        return int(rows[-1]) + 1 if len(rows) else 0

    def body_free(self, x, y):
        i, yi = int(x), int(round(y))
        x0, x1 = max(0, i - self.half), min(self.w, i + self.half + 1)
        return not self.mat[max(0, yi):max(0, yi + self.th), x0:x1].any()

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
        if self.solid(p.x, p.y):
            return "ground"
        return None

    def muzzle(self, tank, angle=None):
        a = math.radians(tank.angle if angle is None else angle)
        return tank.x + self.barrel * math.cos(a), tank.y + self.pivot + self.barrel * math.sin(a)

    def launch(self, tank, angle=None, power=None, weapon=WEAPONS[1], spread=0.0):
        a = (tank.angle if angle is None else angle) + spread
        v = (tank.power if power is None else power) * self.v_per_power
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


def keep_off(world, weapon):
    """How far from a tank a shot must land not to hurt it (game px)."""
    if weapon.kind == "quake":
        return weapon.quake[0] / 2 / world.scale     # 0 for the big quake: it hits everyone anyway
    return weapon.radius / world.scale + world.half + 2


def best_shot(world, shooter, target, wind, tanks, weapon=WEAPONS[1], friends=()):
    """Grid search + refinement. Returns (angle, power, miss_distance in game px)."""
    return run(aim_steps(world, shooter, target, wind, tanks, weapon, friends))


def run(steps):
    """Drive a step generator to its end and return its result."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


AIM_CHUNK = 20    # simulated flights per step: a few ms, so planning never stalls a frame


def aim_steps(world, shooter, target, wind, tanks, weapon=WEAPONS[1], friends=()):
    """best_shot as a generator: yields after about AIM_CHUNK simulated flights, returns its result."""
    quake = weapon.kind == "quake"
    keep_off_ = keep_off(world, weapon)
    # a quake only works through the ground: aim just beside the target, never onto its hull
    aim_x = target.x
    if quake:
        step = world.half + weapon.radius / world.scale + 2
        aim_x = target.x + (step if target.x >= shooter.x else -step)
        if not 0 <= aim_x < world.w:
            aim_x = 2 * target.x - aim_x

    side = [(i - (weapon.count - 1) / 2) * weapon.spread for i in range(weapon.count)]
    side = [o for o in side if o]   # outer shells: each must miss the shooter and its teammates too

    def unsafe(x):
        return abs(x - shooter.x) < keep_off_ or any(abs(x - f.x) < keep_off_ for f in friends)

    work = 0      # flights simulated since the last yield

    def flight(a, p, o=0.0):
        nonlocal work
        work += 1
        return world.fly(world.launch(shooter, a, p, weapon, spread=o), wind, tanks)

    def score(a, p):
        imp = flight(a, p)
        if imp is None:
            return 1e9
        if quake and any(t.alive and abs(imp[0] - t.x) <= world.half + 0.5
                         and t.y <= imp[1] <= t.y + world.th for t in tanks):
            return 1e9      # a dud on a hull
        d = abs(imp[0] - aim_x) + 0.3 * abs(imp[1] - target.y)
        if unsafe(imp[0]):
            d += 1e6  # never blow yourself or a teammate up
        elif side and d < 1e5:    # every shell of the volley has to stay clear
            for o in side:
                imp2 = flight(a, p, o)
                if imp2 is not None and unsafe(imp2[0]):
                    return d + 1e6
        return d

    def search(cands):
        nonlocal best, work
        for a, p in cands:
            best = min(best, (score(a, p), a, p))
            if work >= AIM_CHUNK:
                work = 0
                yield

    best = (1e18, 45, 50)
    yield from search([(a, p) for a in range(10, 171, 4) for p in range(20, 101, 5)])
    _, ba, bp = best
    yield from search([(a, p) for a in range(ba - 4, ba + 5) for p in range(bp - 5, bp + 6)
                       if 5 <= a <= 175 and 10 <= p <= 100])
    return best[1], best[2], best[0]


SNOW_FLAKES = {"off": 0, "light": 60, "medium": 160, "heavy": 420}   # flakes per screen megapixel
SNOW_SEED = {"off": 0, "light": 2, "medium": 4, "heavy": 6}           # screen px lying at round start
S_FLAKE_FALL = 34.0      # screen px/s a flake sinks in still air
S_FLAKE_DRIFT = 170.0    # screen px/s sideways in full wind
S_HULL_SNOW = 6.0        # screen px of snow a hull can carry
DIRT_COLORS = (0xFF8A5A2B, 0xFF6B4220)
SNOW_FLUSH = 0.25        # s between terrain updates from settled flakes (one repaint each)


class Snow:
    """Falling flakes and the snow they leave: on the ground as terrain material (it stops shells,
    and craters and collapses take it along) and on the hulls as a cap that is only drawn.
    The game's wind drives it: calm air lets it fall straight, strong wind makes gusts, slanting
    flakes and blows loose snow off the ground."""

    def __init__(self, game):
        self.gm, wd = game, game.world
        self.rng = np.random.default_rng(game.rng.randrange(1 << 30))
        self.x = self.y = self.vx = self.vy = self.ph = np.zeros(0)
        self.pending = {}      # column -> flakes settled there since the last flush
        self.dirty = None      # columns changed outside a flush (soil), repainted with it
        self.flush_t = 0.0
        self.t = 0.0
        self.cap = wd.th       # deepest snow, about one tank height
        self.hull_cap = S_HULL_SNOW / wd.scale
        self.angles = {}
        k = round(SNOW_SEED[game.opts["snow"]] / wd.scale)
        if k:
            solid = wd.mat != AIR
            tops = np.where(solid.any(axis=0), wd.h - np.argmax(solid[::-1], axis=0), 0)
            for c in range(wd.w):
                wd.mat[tops[c]:min(wd.h, tops[c] + k), c] = SNOW
            wd.touch()

    @property
    def level(self):
        return self.gm.opts["snow"]

    def wanted(self):
        return int(SNOW_FLAKES.get(self.level, 0) * self.gm.sw * self.gm.sh / 1e6)

    def add(self, x, y, vx, vy):
        x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
        n = len(x)
        self.x, self.y = np.concatenate((self.x, x)), np.concatenate((self.y, y))
        self.vx = np.concatenate((self.vx, np.broadcast_to(np.asarray(vx, float), n)))
        self.vy = np.concatenate((self.vy, np.broadcast_to(np.asarray(vy, float), n)))
        self.ph = np.concatenate((self.ph, self.rng.uniform(0, 6.3, n)))

    def _target(self):
        """Velocity the air pushes the flakes towards (game px/s), before each flake's wobble."""
        wd, w = self.gm.world, self.gm.wind / S_WIND
        storm = abs(w)
        gust = 1 + storm * (0.5 * math.sin(self.t * 0.8) + 0.35 * math.sin(self.t * 2.3 + 1.7))
        return w * S_FLAKE_DRIFT * gust / wd.scale, -S_FLAKE_FALL * (1 + 0.7 * storm) / wd.scale

    def update(self, dt):
        gm, wd = self.gm, self.gm.world
        self.t += dt
        n, want = len(self.x), self.wanted()
        if n < want:     # the first fill spreads over the sky, later flakes come from the top
            m = want - n
            ys = self.rng.uniform(0, wd.h, m) if self.t <= dt else wd.h + self.rng.uniform(0, 30 / wd.scale, m)
            self.add(self.rng.uniform(0, wd.w, m), ys, *self._target())
        if len(self.x):
            self._move(dt)
        self._hulls()
        self.flush_t += dt
        if self.flush_t >= SNOW_FLUSH:
            self.flush_t = 0.0
            self._flush()

    def _move(self, dt):
        gm, wd = self.gm, self.gm.world
        tx, ty = self._target()
        tx = tx + 9 * np.sin(self.t * 1.7 + self.ph) / wd.scale
        k = min(1.0, 2.0 * dt)
        self.vx += (tx - self.vx) * k
        self.vy += (ty - self.vy) * k
        for p in gm.projectiles:     # a passing shell drags the flakes along
            near = (self.x - p.x) ** 2 + (self.y - p.y) ** 2 < (12 / wd.scale) ** 2
            self.vx[near] += (p.vx * 0.35 - self.vx[near]) * 0.5
            self.vy[near] += (p.vy * 0.35 - self.vy[near]) * 0.5
        self.x = (self.x + self.vx * dt) % wd.w
        self.y += self.vy * dt
        xi = self.x.astype(int).clip(0, wd.w - 1)
        yi = self.y.astype(int)
        inside = (yi >= 0) & (yi < wd.h)
        hit = (yi < 0) | (inside & (wd.mat[yi.clip(0, wd.h - 1), xi] != AIR))
        ground = hit & (yi >= -1)
        for t in gm.tanks:           # hulls catch flakes before the ground does
            on = (np.abs(self.x - t.x) <= wd.half) & (self.y >= t.y) & (self.y <= t.y + wd.th + t.snow) & ~hit
            if on.any():
                t.snow = min(self.hull_cap, t.snow + on.sum() / (2 * wd.half + 1))
                hit |= on
        if not hit.any():
            return
        idx = np.nonzero(hit)[0]
        for c in xi[ground]:
            self.pending[int(c)] = self.pending.get(int(c), 0) + 1
        surplus = len(self.x) - self.wanted()
        drop = idx[:max(0, surplus)]
        keep = idx[max(0, surplus):]
        if len(keep):                # back to the top of the sky
            self.x[keep] = self.rng.uniform(0, wd.w, len(keep))
            self.y[keep] = wd.h + self.rng.uniform(0, 30 / wd.scale, len(keep))
            self.vx[keep], self.vy[keep] = self._target()
        if len(drop):
            m = np.ones(len(self.x), bool)
            m[drop] = False
            self.x, self.y, self.vx, self.vy, self.ph = (a[m] for a in (self.x, self.y, self.vx, self.vy, self.ph))

    def _depth(self, c, top):
        """Snow lying on top of column c (contiguous from the surface down), in game px."""
        col = self.gm.world.mat[max(0, top - self.cap):top, c][::-1]
        sn = np.isin(col, SNOWY)
        return int(np.argmin(sn)) if not sn.all() else len(sn)

    def _flush(self):
        gm, wd = self.gm, self.gm.world
        x0, x1 = (self.dirty or (wd.w, 0))
        self.dirty = None
        for c0, cnt in self.pending.items():
            for _ in range(cnt):
                c, top = c0, wd.surface(c0)
                for _ in range(4):     # a flake rolls into a lower neighbouring column: even layers
                    low = min(((wd.surface(n), n) for n in (c - 1, c + 1) if 0 <= n < wd.w), default=(top, c))
                    # steeper than 45 degrees it slides; one step down it does half the time
                    if low[0] > top - 1 or low[0] == top - 1 and self.rng.random() < 0.5:
                        break
                    top, c = low
                if top >= wd.h or self._depth(c, top) >= self.cap \
                        or any(abs(c - t.x) <= wd.half and t.y - 1 <= top < t.y + wd.th for t in gm.tanks):
                    continue
                wd.mat[top, c] = SNOW
                x0, x1 = min(x0, c), max(x1, c + 1)
        self.pending = {}
        storm = abs(gm.wind) / S_WIND
        if storm > 0.5 and self.level != "off":    # strong wind lifts loose snow off the ground
            lift = []
            for c in self.rng.integers(0, wd.w, int((storm - 0.5) * 2 * 40 * gm.sw / 1e3 * SNOW_FLUSH)):
                top = wd.surface(c)
                ridge = all(top >= wd.surface(n) for n in (c - 1, c + 1) if 0 <= n < wd.w)
                if ridge and 0 < top <= wd.h and wd.mat[top - 1, c] == SNOW:   # wind takes the crests
                    wd.mat[top - 1, c] = AIR
                    lift.append((c + 0.5, top + 1))
                    x0, x1 = min(x0, c), max(x1, c + 1)
            if lift:
                xs, ys = zip(*lift)
                self.add(xs, ys, self._target()[0] * 1.4, 40 / wd.scale)
        if x0 < x1:
            wd.touch(x0, x1)

    def _hulls(self):
        """A swinging barrel wipes the snow off the hull; it drops beside the tank."""
        wd = self.gm.world
        for t in self.gm.tanks:
            last = self.angles.get(id(t), t.angle)
            self.angles[id(t)] = t.angle
            da = t.angle - last
            if t.snow > 0 and da:
                wipe = min(t.snow, self.hull_cap * abs(da) / 25)
                t.snow -= wipe
                n = min(12, int(wipe * (2 * wd.half + 1) / 2) + (self.rng.random() < 0.5))
                if n:
                    side = 1 if da < 0 else -1      # the barrel sweeps the snow ahead of it
                    self.add(t.x + self.rng.uniform(-wd.half, wd.half, n), np.full(n, t.y + wd.th + 1.0),
                             side * self.rng.uniform(20, 50, n) / wd.scale, self.rng.uniform(10, 30, n) / wd.scale)

    def shake_off(self, t):
        wd = self.gm.world
        n = min(20, int(t.snow * (2 * wd.half + 1) / 2))
        if n:
            self.add(t.x + self.rng.uniform(-wd.half, wd.half, n), np.full(n, t.y + wd.th + 1.0),
                     self.rng.uniform(-60, 60, n) / wd.scale, self.rng.uniform(30, 80, n) / wd.scale)
        t.snow = 0.0

    def _clear(self, x, y, r):
        """Remove snow within r of (x, y); returns (count, mask origin, mask)."""
        wd = self.gm.world
        x0, x1 = max(0, int(x - r - 1)), min(wd.w, int(x + r + 2))
        y0, y1 = max(0, int(y - r - 1)), min(wd.h, int(y + r + 2))
        if x0 >= x1 or y0 >= y1:
            return 0, None
        yy, xx = np.mgrid[y0:y1, x0:x1]
        sub = wd.mat[y0:y1, x0:x1]
        m = ((xx - x) ** 2 + (yy - y) ** 2 <= r * r) & np.isin(sub, SNOWY)
        cnt = int(m.sum())
        if cnt:
            sub[m] = AIR
            wd.touch(x0, x1)
        return cnt, (xx[m], yy[m])

    def blow(self, x, y, r):
        """An explosion throws the snow around it into the air; it drifts back down later.
        Returns the radius it cleared (0 without snow), so the caller lets what hung on it fall."""
        wd = self.gm.world
        for t in self.gm.tanks:
            if t.snow and math.hypot(t.x - x, t.y + wd.th / 2 - y) < r + wd.half:
                self.shake_off(t)
        cnt, pts = self._clear(x, y, r)
        if not cnt:
            return 0.0
        pick = self.rng.choice(cnt, min(cnt, 160), replace=False)
        px, py = pts[0][pick] + 0.5, pts[1][pick] + 0.5
        ang = np.arctan2(py - y, px - x)
        v = self.rng.uniform(60, 200, len(px)) / wd.scale
        self.add(px, py + 1, np.cos(ang) * v, np.abs(np.sin(ang)) * v + 60 / wd.scale)
        return r

    def melt(self, x, y, r):
        self._clear(x, y, r)

    def press(self, x, lim):
        """Tracks at x flatten the snow under the hull to a third, packed hard; only snow whose top
        is at or below `lim`, where the tracks actually reach. Returns True if any was pressed."""
        wd = self.gm.world
        i = int(x)
        pressed = False
        for c in range(max(0, i - wd.half), min(wd.w, i + wd.half + 1)):
            top = wd.surface(c)
            if top <= 0 or top > lim or wd.mat[top - 1, c] not in (SNOW, SLUSH):
                continue
            pressed = True
            d = self._depth(c, top)
            keep = max(1, d // 3)
            wd.mat[top - d + keep:top, c] = AIR
            wd.mat[top - d:top - d + keep, c] = np.where(wd.mat[top - d:top - d + keep, c] == SLUSH, SLUSH, PACKED)
            self._mark(c)
        return pressed

    def soil(self, x, y):
        wd = self.gm.world
        xi, yi = int(x), int(y)
        if 0 <= xi < wd.w and 0 <= yi < wd.h and wd.mat[yi, xi] in (SNOW, PACKED):
            wd.mat[yi, xi] = SLUSH
            self._mark(xi)

    def _mark(self, c):
        d = self.dirty
        self.dirty = (c, c + 1) if d is None else (min(d[0], c), max(d[1], c + 1))


class Game:
    def __init__(self, width, height, rng=None, demo=False, settings=None):
        """width/height: playfield size in screen px."""
        self.sw, self.sh = width, height
        self.rng = rng or random.Random()
        self.demo = demo
        self.opts = clean_settings(settings or {})
        self.events = []     # (name, value) sound cues for the frontend, drained by it
        self.driving = False
        self.new_match()

    # --- setup -------------------------------------------------------
    def new_match(self):
        """Player setup changes take effect here, not mid-match."""
        if self.demo:
            self.lineup = [(1, "CPU 1", "normal", ""), (2, "CPU 2", "normal", "")]
        else:
            self.lineup = make_lineup(self.opts["players"], self.opts["teams"])
        self.match_teams = self.opts["teams"]     # how teams start, fixed for the match
        self.score = [0] * len(self.lineup)
        self.round_no = 0
        self.new_round()

    @property
    def humans(self):
        return sum(not t.cpu for t in self.tanks)

    def new_round(self, advance=True):
        """advance=False rerolls the running round (N key): no free step towards the unlocks."""
        r = self.rng
        s = self.opts["pixel"]
        self.round_no += advance
        self.round_opts = {"terrain": self.opts["terrain"], "pixel": s}
        self.world = wd = World(self.sw // s, self.sh // s, s, self.opts["edges"])
        wd.fill(generate_heights(wd.w, wd.h, self.opts["terrain"], r))
        n = len(self.lineup)
        xs = self._spots(r)
        self.tanks = []
        for k, (slot, name, kind, team) in enumerate(self.lineup):
            x = xs[k] * wd.w
            self.tanks.append(Tank(name, x, 45 if x < wd.w / 2 else 135, COLORS[(slot - 1) % len(COLORS)],
                                   cpu=kind != "human", level=kind if kind in LEVELS else "normal", slot=slot,
                                   team=team, fuel=S_FUEL / s))
        for t in self.tanks:
            i, pad = int(t.x), wd.half + 3
            top = int(np.mean([wd.surface(c) for c in range(i - pad, i + pad + 1)]))
            gap = min((abs(o.x - t.x) for o in self.tanks if o is not t), default=wd.w)
            ramp = int(max(0, min(4 * pad, gap / 2 - pad)))    # never reaches into a neighbour's spot
            for c in range(max(0, i - pad - ramp), min(wd.w, i + pad + ramp + 1)):
                # level the spot and ease it into the terrain around, keeping the material layers
                d = max(0, abs(c - i) - pad)
                shift = round((top - wd.surface(c)) * (0.5 + 0.5 * math.cos(math.pi * d / (ramp + 1))))
                col = wd.mat[:, c].copy()
                if shift > 0:
                    wd.mat[shift:, c] = col[:wd.h - shift]
                    wd.mat[:shift, c] = DEEP
                elif shift < 0:
                    wd.mat[:wd.h + shift, c] = col[-shift:]
                    wd.mat[wd.h + shift:, c] = AIR
            t.y = top
        self.snow = Snow(self)
        for t in self.tanks:
            t.y = wd.support(t.x, wd.h)     # on top of the fresh snow
        wd.touch()
        self.wind = r.uniform(-0.5, 0.5) * S_WIND
        self.projectiles, self.effects, self.particles, self.timers = [], [], [], []
        self.collapse = None
        self.quakes = []
        self.dodges = {}
        self.turn = self.cycle_first = r.randrange(n)
        self.message = ""
        self.banner, self.banner_t = "", 0.0
        self.winner, self.winner_team = None, ""
        self.team_last, self.cycle_seen = {}, set()
        self.timer = 0.0
        self.start_turn()

    def _spots(self, r):
        """Starting x of each tank in the lineup, as a fraction of the width."""
        n = len(self.lineup)
        if self.teamed and self.match_teams == "sides":     # team A left, team B right
            xs = [0.0] * n
            for team, start in (("A", 0.06), ("B", 0.53)):
                ks = [k for k, e in enumerate(self.lineup) if e[3] == team]
                seg = 0.41 / len(ks)
                for j, k in enumerate(ks):
                    xs[k] = start + (j + r.uniform(0.2, 0.8)) * seg
            return xs
        order = list(range(n))
        if n > 2:
            r.shuffle(order)      # with two, player 1 keeps the left side as before
        seg = 0.88 / n
        return [0.06 + (order[k] + r.uniform(0.2, 0.8)) * seg for k in range(n)]

    def pending_setup(self, players, teams):
        """True if these player and team settings differ from the running match."""
        lineup = make_lineup(players, teams)
        return lineup != self.lineup or any(e[3] for e in lineup) and teams != self.match_teams

    @property
    def teamed(self):
        return any(e[3] for e in self.lineup)

    @staticmethod
    def allied(a, b):
        return a is b or bool(a.team) and a.team == b.team

    def foes(self, me):
        return [t for t in self.tanks if t.alive and not self.allied(t, me)]

    def friends(self, me):
        return [t for t in self.tanks if t.alive and t is not me and self.allied(t, me)]

    @property
    def cpu_only(self):
        """No live human left: the rest may be fast-forwarded."""
        return not any(t.alive and not t.cpu for t in self.tanks)

    @property
    def active(self):
        return self.tanks[self.turn]

    @property
    def other(self):
        """The CPU's current target, or for a human the next live opponent."""
        foes = self.foes(self.active) or [t for t in self.tanks if not self.allied(t, self.active)] or \
            [t for t in self.tanks if t is not self.active]
        if self.cpu_plan is not None and self.cpu_plan[3] in foes:
            return self.cpu_plan[3]
        return min(foes, key=lambda t: (self.tanks.index(t) - self.turn) % len(self.tanks))

    def unlocked(self, tank, i):
        w, mode = WEAPONS[i], self.opts["unlock"]
        if mode == "all":
            return True
        if mode == "wins":
            return self.score[self.tanks.index(tank)] >= w.unlock // 2
        return self.round_no >= w.unlock

    def usable(self, tank, i):
        return 0 <= i < len(WEAPONS) and tank.ammo[i] != 0 and self.unlocked(tank, i)

    def start_turn(self):
        t = self.active
        t.fuel = max(0.0, S_FUEL / self.world.scale - t.dodged)   # dodging ate into this turn
        t.dodged = 0.0
        t.shield = False
        self.team_last[t.team] = self.turn
        self.cycle_seen.add(id(t))
        if t.armed:
            t.weapon = NUKE
            t.angle, t.power = t.armed
        elif not self.usable(t, t.weapon):
            t.weapon = 1
        self.state = "aim"
        self.cpu_plan = None
        self.planner = self._new_planner()      # advanced a step per update
        self.dodges = {}
        self.timer = 0.7
        if not t.cpu and self.humans > 1:
            self.banner, self.banner_t = f"{t.name}, your turn", 1.6
        if t.armed and not t.cpu:
            self.banner, self.banner_t = f"{t.name}: nuke armed, Fire launches it", 2.2

    def pick_target(self, me):
        foes = self.foes(me) or [t for t in self.tanks if t is not me and t.alive]
        smart = me.level in ("veteran", "ace")
        if smart and any(t.armed for t in foes):
            return next(t for t in foes if t.armed)     # set off the nuke before it flies
        foes.sort(key=lambda e: abs(e.x - me.x) * self.world.scale / self.sw + (e.hp / 100 if smart else 0))
        if len(foes) > 1 and self.rng.random() < 0.25:
            return foes[1]
        return foes[0]

    def laser_angle(self, me, enemy):
        """Barrel angle that lines the laser up with `enemy`, or None without a clear line."""
        dx = enemy.x - me.x
        dy = enemy.y + self.world.th / 2 - (me.y + self.world.pivot)
        a = math.degrees(math.atan2(dy, dx))
        a = min(180 + AIM_DOWN, max(-AIM_DOWN, a + 360 if a < -90 else a))
        if self._laser_hits_friend(me, a):
            return None       # a teammate stands on the line
        _, _, hits = self.world.beam(me, a, self.tanks)
        return a if any(t is enemy and d == 0 for t, d in hits) else None

    def plan_cpu_shot(self, me, enemy=None):
        """(angle, power, weapon, target) for a CPU tank, computed in one go."""
        return run(self._plan_steps(me, enemy))

    def _plan_steps(self, me, enemy=None):
        """plan_cpu_shot as a generator, so the search can be spread over several frames."""
        r, level = self.rng, me.level
        enemy = enemy or self.pick_target(me)
        if me.armed:
            return *me.armed, NUKE, enemy
        if self.usable(me, SHIELD) and any(t.armed for t in self.foes(me)) \
                and r.random() < SHIELD_CHANCE.get(level, 0.5):
            return me.angle, me.power, SHIELD, enemy
        smart = level in ("veteran", "ace")
        ranged = me.ranged.get(enemy.slot, 0)
        lead = me.hp - enemy.hp
        dist = abs(me.x - enemy.x) * self.world.scale
        options = []
        laser = self.laser_angle(me, enemy) if self.usable(me, LASER) else None
        # the nuke only once it has ranged in, so it can't erase you on its first turn
        if self.usable(me, NUKE) and ranged >= 1 and dist > 520 and r.random() < (0.4 if smart else 0.25):
            options.append(NUKE)
        if laser is not None and r.random() < (0.6 if smart else 0.35):
            options.append(LASER)
        if self.usable(me, QUAKE_L) and lead > 25 and r.random() < 0.5:
            options.append(QUAKE_L)
        if smart and ranged >= 1 and r.random() < 0.5:
            options.append(MINI)
        if self.usable(me, QUAKE) and lead > 10 and dist > WEAPONS[QUAKE].quake[0] * 0.75 and r.random() < 0.3:
            options.append(QUAKE)
        if self.usable(me, BERTHA) and enemy.hp > 40 and r.random() < 0.35:
            options.append(BERTHA)
        if self.usable(me, TRIPLE) and r.random() < 0.2:
            options.append(TRIPLE)
        weapon = options[0] if options else SHELL
        start, decay, floor = AIM.get(level, AIM["normal"])
        s = max(floor, start * decay ** ranged)
        if weapon == LASER:
            a = min(180 + AIM_DOWN, max(-AIM_DOWN, laser + r.gauss(0, 3.5 * s)))
            if not self._laser_hits_friend(me, a):
                return a, me.power, weapon, enemy
            weapon = SHELL        # the aim noise swung the beam onto a teammate: a shell instead
        a0, p0, _ = yield from aim_steps(self.world, me, enemy, self.wind, self.tanks, WEAPONS[weapon],
                                         self.friends(me))
        for _ in range(6):        # aim noise, but never one that swings the shot onto a teammate
            a = min(175, max(5, a0 + r.gauss(0, 3.5 * s)))
            p = min(100, max(10, p0 + r.gauss(0, 6 * s)))
            if self._shot_spares_friends(me, a, p, WEAPONS[weapon]):
                return a, p, weapon, enemy
        return a0, p0, weapon, enemy

    def _shot_spares_friends(self, me, a, p, weapon):
        """Every shell of this shot lands clear of the shooter and its teammates."""
        friends = self.friends(me) + [me]
        k = keep_off(self.world, weapon)
        for i in range(weapon.count):
            o = (i - (weapon.count - 1) / 2) * weapon.spread
            imp = self.world.fly(self.world.launch(me, a, p, weapon, spread=o), self.wind, self.tanks)
            if imp is not None and any(abs(imp[0] - f.x) < k for f in friends):
                return False
        return True

    def _laser_hits_friend(self, me, a):
        _, _, hits = self.world.beam(me, a, self.tanks)
        return any(self.allied(t, me) and d <= LASER_GRAZE / self.world.scale for t, d in hits)

    # --- player actions ---------------------------------------------
    def select_weapon(self, i):
        t = self.active
        if self.state == "aim" and not t.cpu and not t.armed and self.usable(t, i):
            t.weapon = i

    def cycle_weapon(self, step=1):
        t = self.active
        for k in range(1, len(WEAPONS) + 1):
            i = (t.weapon + step * k) % len(WEAPONS)
            if self.usable(t, i):
                self.select_weapon(i)
                return

    def fire(self):
        t = self.active
        if self.state != "aim" or not t.alive:
            return
        launch = t.armed is not None
        if launch:
            t.weapon = NUKE
            t.angle, t.power = t.armed
            t.armed = None
        elif not self.usable(t, t.weapon):
            t.weapon = SHELL
        w = WEAPONS[t.weapon]
        if t.ammo[t.weapon] > 0 and not launch:
            t.ammo[t.weapon] -= 1
        if w.kind in ("nuke", "shield") and not launch:   # no shot: arm the nuke or raise the shield
            if w.kind == "nuke":
                t.armed = (t.angle, t.power)
            else:
                t.shield = True
            self.events.append(("arm" if w.kind == "nuke" else "shield", 1.0))
            self.state = "flying"
            self.timers.append([0.8, lambda: None])    # a beat before the next turn
            return
        t.shots += 1
        if t.cpu and self.cpu_plan is not None:
            slot = self.cpu_plan[3].slot
            t.ranged[slot] = t.ranged.get(slot, 0) + 1
        t.ghosts = []
        t.ghost_wind = self.wind
        self.events.append(("fire", t.weapon))
        self.state = "flying"
        if w.kind == "laser":
            self._laser(t)
            return
        offs = [(i - (w.count - 1) / 2) * w.spread for i in range(w.count)]
        self.projectiles = [self.world.launch(t, weapon=w, spread=o) for o in offs]
        mx, my = self.world.muzzle(t)
        self.effects.append(Effect("muzzle", mx, my, 4 / self.world.scale, 0.14, blocking=False))
        for _ in range(8):
            self._particle(mx, my, self.rng.uniform(-12, 12), self.rng.uniform(4, 22), 1.2,
                           0xFF9A9A9A, "smoke", self.rng.uniform(4, 9))
        self._plan_dodges()

    def _laser(self, t):
        wd = self.world
        (x0, y0), (x1, y1), hits = wd.beam(t, t.angle, self.tanks)
        t.ghosts = [[(x0, y0), (x1, y1)]]
        self.effects.append(Effect("laser", x0, y0, 0, 0.7, shake=WEAPONS[LASER].shake, x2=x1, y2=y1))
        for _ in range(14):      # sparks where the beam ends; the ground itself takes no damage
            a = self.rng.uniform(0, math.pi)
            v = self.rng.uniform(20, 90) / wd.scale
            self._particle(x1, y1, v * math.cos(a), v * math.sin(a), 0.5,
                           self.rng.choice((0xFFFFFFFF, 0xFFFF9AF0, 0xFFFF4FD8)), "spark", 1)
        self.snow.melt(x1, y1, 10 / wd.scale)    # the beam melts the snow where it hits the ground
        graze = LASER_GRAZE / wd.scale
        for victim, d in hits:   # it goes through tanks: everyone on the line takes the damage
            if d == 0:
                self.hurt(victim, WEAPONS[LASER].damage)
            elif d <= graze:
                self.hurt(victim, LASER_GRAZE_DMG)
        self.events.append(("laser", 1.0))

    def _plan_dodges(self):
        """CPU tanks see the shot coming and may drive out of the way, depending on their level."""
        wd = self.world
        for o in self.tanks:
            if not o.cpu or o is self.active or not o.alive or o.fuel <= 0 or o.armed:
                continue
            chance, react = DODGE.get(o.level, DODGE["normal"])
            danger = None
            for p in self.projectiles:
                imp = wd.fly(replace(p, trail=[]), self.wind, self.tanks)
                if imp is None:
                    continue
                w = p.weapon
                reach = (w.quake[0] / 2 if w.kind == "quake" and w.quake[0] else w.radius) / wd.scale + wd.half + 4
                if w.kind == "quake" and not w.quake[0]:
                    continue      # nowhere to hide
                if abs(imp[0] - o.x) < reach and (danger is None or abs(imp[0] - o.x) < abs(danger[0] - o.x)):
                    danger = (imp[0], reach)
            if danger is None or self.rng.random() >= chance:
                continue
            away = 1 if o.x >= danger[0] else -1
            if not wd.half + 2 < o.x + away * danger[1] < wd.w - wd.half - 2:
                away = -away      # backed against the edge: run the other way
            self.dodges[id(o)] = {"dir": away, "wait": react, "x": danger[0], "reach": danger[1]}

    def _cpu_dodge(self, o, dt):
        d = self.dodges.get(id(o))
        if d is None:
            return 0
        d["wait"] -= dt
        if d["wait"] > 0:
            return 0
        if abs(o.x - d["x"]) >= d["reach"]:
            del self.dodges[id(o)]
            return 0
        return d["dir"]

    def drive(self, direction, dt, tank=None, dodge=False):
        """Drive the active tank in its turn, or (dodge=True) any other tank while a shot is in the air."""
        t, wd = tank or self.active, self.world
        if (self.state != "aim" and not dodge) or t.fuel <= 0 or t.fall_from is not None or not direction \
                or not t.alive:
            return False
        nx = min(wd.w - wd.half - 1, max(wd.half, t.x + direction * S_DRIVE_SPEED / wd.scale * dt))
        if nx == t.x:
            return False
        lim = int(round(t.y)) + wd.climb
        ny = wd.support(nx, lim)   # highest ground within climbing reach
        if ny < t.y - wd.climb:
            ny = t.y          # rolls over an edge and falls from there
        if not wd.body_free(nx, ny):
            return False      # wall or overhang in the way
        if self.snow.press(nx, lim):    # the tracks flatten the snow they roll onto
            ny = max(min(ny, wd.support(nx, lim)), t.y - wd.climb)
        cost = abs(nx - t.x) + max(0.0, ny - t.y) * 1.5
        t.fuel -= cost
        if dodge:
            t.dodged += cost
        t.x, t.y = nx, ny
        return True

    # --- simulation --------------------------------------------------
    def update(self, dt, ctl=None, think=True):
        """ctl: object with attrs left,right,up,down,fast (bool) and drive (-1, 0, 1).
        think=False skips the CPU's search step: the frontend allows one per frame, also when it
        runs several updates per frame (fast-forward)."""
        self.timer -= dt
        t = self.active
        self.driving = False
        if self.state == "aim":
            if t.cpu:
                if think:
                    self._think()
                self._cpu_aim(t, dt)
            elif ctl is not None and not t.armed:     # an armed nuke only launches
                k = 3 if ctl.fast else 1
                t.angle = min(180 + AIM_DOWN, max(-AIM_DOWN, t.angle + (ctl.left - ctl.right) * TURN_ANGLE_SPEED * k * dt))
                t.power = min(100, max(5, t.power + (ctl.up - ctl.down) * TURN_POWER_SPEED * k * dt))
                self.driving = self.drive(ctl.drive_of(t.slot) if hasattr(ctl, "drive_of")
                                          else getattr(ctl, "drive", 0), dt)
        if self.state == "flying" and self.projectiles:     # dodge window: the shot is in the air
            for o in self.tanks:
                if o is t or not o.alive or o.armed:     # an armed launcher is bolted down
                    continue
                d = self._cpu_dodge(o, dt) if o.cpu else (ctl.drive_of(o.slot) if hasattr(ctl, "drive_of") else 0)
                if self.drive(d, dt, tank=o, dodge=True):
                    self.driving = True
        if self.banner_t > 0:
            self.banner_t -= dt
            if self.banner_t <= 0:
                self.banner = ""
        for tm in list(self.timers):
            tm[0] -= dt
            if tm[0] <= 0:
                self.timers.remove(tm)
                tm[1]()
        self._fly(dt)
        self._quakes(dt)
        self.snow.update(dt)
        for e in list(self.effects):
            e.t += dt
            if e.t >= e.dur:
                self.effects.remove(e)
        self._particles(dt)
        self._collapse()
        settled = self._fall(dt)
        if self.state == "aim" and not t.alive:
            self.state = "flying"     # died while driving (fall damage): end the turn normally
        busy = self.projectiles or self.timers or self.collapse or self.quakes or any(e.blocking for e in self.effects)
        if self.state == "flying" and not busy and settled:
            self._end_turn()
        elif self.state == "over" and self.timer <= 0:
            self.score_round_and_restart()

    def _fly(self, dt):
        wd = self.world
        for p in list(self.projectiles):
            wd.step(p, self.wind, dt)
            if not p.trail or abs(p.trail[-1][0] - p.x) + abs(p.trail[-1][1] - p.y) > 1.5:
                p.trail.append((p.x, p.y))
            if p.weapon.kind == "nuke" or p.weapon.radius >= 28:
                if self.rng.random() < 0.6:
                    self._particle(p.x, p.y, 0, 3, 1.4, 0xFFB0B0B0, "smoke", self.rng.uniform(3, 6))
            guard = next((o for o in self.tanks if o.shield and o.alive
                          and not (p.owner is not None and self.allied(o, p.owner))
                          and math.hypot(o.x - p.x, o.y + wd.th / 2 - p.y) < INTERCEPT_R / wd.scale), None)
            if guard is not None:
                self._intercept(guard, p)
                continue
            hit = wd.collide(p, self.tanks)
            if hit is not None:
                self.projectiles.remove(p)
                if p.owner is not None:
                    p.owner.ghosts.append(p.trail)
                if hit != "out":
                    self.explode(p.x, p.y, p.weapon, hit if isinstance(hit, Tank) else None,
                                 impact_factor(p, wd.scale) if p.weapon.kind == "shell" else 1.0)

    def _intercept(self, o, p):
        """The shielded tank's interceptors shoot `p` down: one shell, then the shield is spent."""
        wd = self.world
        o.shield = False
        self.projectiles.remove(p)
        if p.owner is not None:
            p.owner.ghosts.append(p.trail)
        self.effects.append(Effect("intercept", o.x, o.y + wd.th, 0, 0.5, shake=2, x2=p.x, y2=p.y))
        self.effects.append(Effect("blast", p.x, p.y, 10 / wd.scale, 0.4, shake=2, style="mini"))
        self._debris(p.x, p.y, 16, [0xFFFFFFFF, 0xFFC0C0C0, 0xFFFFC040])
        self.events.append(("intercept", 1.0))

    def _particles(self, dt):
        wd = self.world
        for q in list(self.particles):
            q.life -= dt
            q.age += dt
            if q.kind in ("smoke", "dust"):
                q.vx *= 0.97
                q.vy = q.vy * 0.97 + (6 if q.kind == "smoke" else -2) * dt
                q.vx += self.wind / wd.scale * 0.15 * dt
            elif q.kind == "ash":
                q.vy = -8 / wd.scale
                q.vx = self.wind / wd.scale * 0.4 + math.sin(q.age * 2 + q.size) * 6 / wd.scale
            elif q.kind == "text":
                q.vy -= 20 * dt
            else:
                q.vy -= wd.g * dt
            q.x += q.vx * dt
            q.y += q.vy * dt
            landed = q.kind in ("debris", "spark", "ash") and wd.solid(q.x, q.y)
            if landed and q.kind == "debris" and q.color in DIRT_COLORS:
                self.snow.soil(q.x, q.y)       # earth from a crater stays brown on the snow
            if q.life <= 0 or landed:
                self.particles.remove(q)
        for t in self.tanks:     # burning wrecks
            if not t.alive:
                t.smoke_t -= dt
                if t.smoke_t <= 0:
                    t.smoke_t = 0.07
                    self._particle(t.x + self.rng.uniform(-wd.half, wd.half) * 0.6, t.y + wd.th * 0.8,
                                   self.rng.uniform(-3, 3), self.rng.uniform(8, 16), 1.8, 0xFF555555,
                                   "smoke", self.rng.uniform(4, 8))
                    if self.rng.random() < 0.5:
                        self._particle(t.x + self.rng.uniform(-wd.half, wd.half) * 0.5, t.y + wd.th * 0.6,
                                       self.rng.uniform(-4, 4), self.rng.uniform(10, 25), 0.5,
                                       self.rng.choice((0xFFFFC040, 0xFFFF7020)), "spark", 1)

    def _particle(self, x, y, vx, vy, life, color, kind="debris", size=1.0, text=""):
        if len(self.particles) < MAX_PARTICLES or kind == "text":
            self.particles.append(Particle(x, y, vx, vy, life, color, kind, size, text))

    def loosen(self, x0, x1, dust=False):
        """Let everything in columns x0..x1 that has nothing below it fall down."""
        c = self.collapse
        if c is None:
            self.collapse = {"x0": x0, "x1": x1, "t": 0.0, "dust": dust}
        else:
            c.update(x0=min(c["x0"], x0), x1=max(c["x1"], x1), t=0.0, dust=c["dust"] or dust)

    def _collapse(self):
        c = self.collapse
        if c is None:
            return
        c["t"] += DT
        moved = self.world.settle(c["x0"], c["x1"], self.tanks, passes=2 if self.world.scale == 1 else 1)
        if c["dust"] and c["t"] > 0.2 and self.rng.random() < 0.5:
            x = self.rng.uniform(c["x0"], c["x1"])
            self._particle(x, self.world.surface(x) + 1, self.rng.uniform(-6, 6), self.rng.uniform(2, 10),
                           1.6, 0xFF9A7A55, "dust", self.rng.uniform(6, 12))
        if (not moved and not self.quakes) or c["t"] > 6:
            self.collapse = None
            for t in self.tanks:   # damage for the whole drop, not each little step
                if t.fall_from is not None and t.vy == 0:
                    self._land(t)

    def _new_planner(self):
        t = self.active
        if not t.cpu:
            return None
        self.plan_for = (self.world.edges, self.wind)    # what the search's flights depend on
        return self._plan_steps(t)

    def _think(self):
        """One step of the CPU's shot search; the plan is ready once the generator ends."""
        if self.planner is None:
            return
        if self.plan_for != (self.world.edges, self.wind):
            self.planner = self._new_planner()     # side walls changed in the menu: search again
        try:
            next(self.planner)
        except StopIteration as done:
            self.cpu_plan, self.planner = done.value, None

    def _cpu_aim(self, t, dt):
        if self.timer > 0 or self.cpu_plan is None:
            return
        a, p, w, _ = self.cpu_plan
        t.weapon = w
        da, dp = a - t.angle, p - t.power
        t.angle += max(-60 * dt, min(60 * dt, da))
        t.power += max(-40 * dt, min(40 * dt, dp))
        if abs(da) < 0.5 and abs(dp) < 0.5:
            t.angle, t.power = a, p
            self.fire()

    def _fall(self, dt):
        settled, wd = True, self.world
        for t in self.tanks:
            g = wd.support(t.x, t.y + 0.5)
            if t.y > g + 0.01:
                settled = False
                if t.fall_from is None:
                    t.fall_from = t.y
                t.vy -= wd.g * dt
                t.y += t.vy * dt
                if t.y <= g:
                    t.y, t.vy = g, 0.0
                    if self.collapse is None and not self.quakes:
                        self._land(t)
            elif t.fall_from is not None and self.collapse is None and not self.quakes:
                self._land(t)
        return settled

    def _land(self, t):
        drop = (t.fall_from - t.y) * self.world.scale
        t.fall_from, t.vy = None, 0.0
        if drop > S_FALL_SAFE and t.alive:
            self.hurt(t, (drop - S_FALL_SAFE) * FALL_DMG_PER_S)
            self.events.append(("thud", min(1.0, drop / 120)))

    def hurt(self, t, dmg):
        dmg = int(round(dmg))
        if dmg <= 0 or not t.alive:
            return
        wd = self.world
        t.hp = max(0, t.hp - dmg)
        self.snow.shake_off(t)
        if t.armed:      # a hit sets off the armed nuke where it stands
            t.armed = None
            x, y = t.x, t.y + wd.th / 2
            self.timers.append([0.15, lambda: self.explode(x, y, WEAPONS[NUKE], t)])
        self._particle(t.x, t.y + wd.th + wd.barrel * 0.6, 0, 12, 1.4, 0xFFFFFFFF, "text", text=f"-{dmg}")
        for _ in range(10):
            a = self.rng.uniform(0.2, math.pi - 0.2)
            v = self.rng.uniform(40, 110) / wd.scale
            self._particle(t.x, t.y + wd.th / 2, v * math.cos(a), v * math.sin(a), 0.5,
                           self.rng.choice((0xFFFFF0A0, 0xFFFFC040)), "spark", 1)
        if not t.alive:
            self.effects.append(Effect("blast", t.x, t.y + wd.th / 2, wd.half * 1.8, 0.8, shake=6))
            self._debris(t.x, t.y + wd.th / 2, 50, [0xFFFFD040, 0xFFFF7020, t.color, 0xFF404040])
            self.events.append(("wreck", 1.0))

    def explode(self, x, y, weapon, direct=None, boost=1.0):
        wd = self.world
        r = weapon.radius / wd.scale
        if weapon.kind == "quake":
            if direct is None:
                self._quake(x, y, weapon)
            else:   # a dud on a tank: Quake L still does its damage, no wave
                self.hurt(direct, weapon.damage)
                for _ in range(6):
                    self._particle(x + self.rng.uniform(-r, r) * 0.5, y, self.rng.uniform(-8, 8),
                                   self.rng.uniform(4, 12), 1.2, 0xFF9A8A78, "dust", self.rng.uniform(4, 8))
                self.events.append(("boom", MINI))
            return
        blown = self.snow.blow(x, y, r * 2 + 6 / wd.scale)
        if weapon.kind == "nuke":
            self.effects.append(Effect("nuke", x, y, r, NUKE_LEN, shake=weapon.shake))
            self.effects.append(Effect("shock", x, y, r * 4, 1.2, blocking=False))
            wd.crater(x, y, r, scorch=0.3)
            self.timers.append([1.6, lambda: self._ash(x)])
        else:
            style = "big" if weapon.radius >= 28 else weapon.kind
            self.effects.append(Effect("blast", x, y, r, 0.35 + r * wd.scale / 120, shake=weapon.shake,
                                       style=style))
            wd.crater(x, y, r)
        reach = max(r, blown)
        self.loosen(x - reach - 2, x + reach + 3)
        self.events.append(("nuke", 1.0) if weapon.kind == "nuke" else ("boom", WEAPONS.index(weapon)))
        self._debris(x, y, int(min(120, weapon.radius * 2.2)), [0xFF8A5A2B, 0xFF6B4220, 0xFF4E8F2E, 0xFFFFC040])
        for _ in range(int(min(40, 4 + weapon.radius / 3))):
            self._particle(x + self.rng.uniform(-r, r) * 0.6, y + self.rng.uniform(0, r) * 0.5,
                           self.rng.uniform(-10, 10), self.rng.uniform(6, 20), self.rng.uniform(1.2, 2.2),
                           self.rng.choice((0xFF6E625A, 0xFF8A7C70, 0xFF4E443E)), "smoke",
                           self.rng.uniform(5, 10) + weapon.radius / 6)
        for t in self.tanks:
            d = math.hypot(t.x - x, t.y + wd.th / 2 - y)
            reach = r + wd.half
            if t is direct or d < reach:
                frac = 1.0 if t is direct else 1 - d / reach
                if weapon.kind == "mini" and frac > 0.55:
                    self.hurt(t, 999)      # one-shot kill on a direct or near-direct hit
                else:
                    self.hurt(t, weapon.damage * boost * (0.35 + 0.65 * frac))

    def _quake(self, x, y, weapon):
        """Start a quake: a wave runs outwards from the impact and cracks the ground where it passes."""
        wd = self.world
        width, depth, drop = weapon.quake
        half = (width / 2 / wd.scale) if width else wd.w
        speed = (650 if width else 1300) / wd.scale
        self.snow.blow(x, y, weapon.radius / wd.scale * 2)
        wd.crater(x, y, weapon.radius / wd.scale)
        self.quakes.append({"x": x, "half": half, "depth": depth / wd.scale, "drop": drop / wd.scale,
                            "speed": speed, "t": 0.0, "done": 0, "chunk": max(2, round(10 / wd.scale)),
                            "sinks": []})
        self.effects.append(Effect("quake", x, y, half, min(half, wd.w) / speed + 1.3, shake=weapon.shake,
                                   speed=speed))
        self.events.append(("quake", 1.0 if not width else 0.4))
        self.loosen(x - 4, x + 4, dust=True)

    def _quakes(self, dt):
        wd, rng = self.world, self.rng
        for q in list(self.quakes):
            q["t"] += dt
            reach = min(q["half"], q["t"] * q["speed"])
            ch = q["chunk"]
            n = int(reach // ch) + 1
            for i in range(q["done"], n):
                for c0 in (q["x"] - (i + 1) * ch, q["x"] + i * ch):
                    c1 = c0 + ch
                    if c1 <= 0 or c0 >= wd.w:
                        continue
                    q["sinks"] += wd.shatter(c0, c1, q["depth"], q["drop"], rng, fissure=i % 5 == 0)
                    cx = c0 + ch / 2
                    top = wd.surface(cx)
                    for _ in range(2):     # clods thrown up by the passing wave
                        self._particle(cx + rng.uniform(-ch, ch) / 2, top + 1, rng.uniform(-15, 15) / wd.scale,
                                       rng.uniform(60, 140) / wd.scale, 1.2,
                                       rng.choice((0xFF8A5A2B, 0xFF6B4220, 0xFF4E8F2E)), "debris",
                                       rng.choice((1, 1, 2)))
                    if rng.random() < 0.5:
                        self._particle(cx, top + 2, rng.uniform(-8, 8), rng.uniform(4, 12), 1.8, 0xFF9A7A55,
                                       "dust", rng.uniform(8, 14))
                    for t in self.tanks:  # the wave jolts the tanks
                        if c0 <= t.x < c1 and t.fall_from is None and t.vy == 0:
                            t.y += 1
                            t.vy = 70 / wd.scale
            q["done"] = n
            step = max(1, round(3 / wd.scale))     # ~180 screen px/s
            left = []
            for sk in q["sinks"]:
                if wd.sink(sk, step) > 0:
                    left.append(sk)
                else:
                    self.loosen(sk[0], sk[1], dust=True)   # crumbs from the cracks settle
            q["sinks"] = left
            if reach >= q["half"] and not q["sinks"]:
                self.quakes.remove(q)

    def _ash(self, x):
        wd = self.world
        for _ in range(260):
            self._particle(x + self.rng.uniform(-0.35, 0.35) * wd.w, wd.h * self.rng.uniform(0.5, 1.05),
                           0, 0, self.rng.uniform(3, 7), self.rng.choice((0xFF6A6A6A, 0xFF3A3A3A, 0xFFB08060)),
                           "ash", self.rng.uniform(0, 6))

    def _debris(self, x, y, n, colors):
        r, s = self.rng, self.world.scale
        for _ in range(n):
            a = r.uniform(0.15, math.pi - 0.15)
            v = r.uniform(50, 180) / s
            self._particle(x, y, v * math.cos(a), v * math.sin(a), r.uniform(0.6, 1.6), r.choice(colors),
                           "debris", r.choice((1, 1, 2)))

    def shake(self):
        """Current screen shake amplitude in screen px."""
        amp = 0.0
        for e in self.effects:
            k = e.t / e.dur
            if e.kind == "nuke":
                t = e.t
                if t < 1.4:
                    a = 0.0                               # silence while the cloud builds
                elif t < 1.9:
                    a = ((t - 1.4) / 0.5) ** 2            # fast, progressive onset
                else:
                    a = math.exp(-(t - 1.9) * 1.1)        # long, slow decay
                amp = max(amp, e.shake * a)
            elif e.kind == "quake":
                amp = max(amp, e.shake * min(1, k * 4) * (1 - k))
            elif e.shake:
                amp = max(amp, e.shake * (1 - k) ** 2)
        return amp

    def _round_over(self):
        live = [t for t in self.tanks if t.alive]
        return len(live) < 2 or self.teamed and len({t.team for t in live}) == 1

    def _next_team_turn(self):
        """Teams take turns; within a team its tanks take turns. A team whose tanks are all gone
        is skipped, so the last team keeps shooting until the round ends."""
        cur = self.active.team
        other = "B" if cur == "A" else "A"
        team = other if any(t.alive and t.team == other for t in self.tanks) else cur
        n = len(self.tanks)
        last = self.team_last.get(team, -1)
        return next(i % n for i in range(last + 1, last + n + 1)
                    if self.tanks[i % n].team == team and self.tanks[i % n].alive)

    def _end_turn(self):
        alive = [t.alive for t in self.tanks]
        if not self._round_over() and self.teamed:
            if all(id(t) in self.cycle_seen for t in self.tanks if t.alive):
                self.wind = self.next_wind()     # every tank had a turn: the wind may change now
                self.cycle_seen = set()
            self.turn = self._next_team_turn()
            self.start_turn()
            return
        if not self._round_over():
            n = len(self.tanks)
            nxt = next(i for i in range(self.turn + 1, self.turn + n + 1) if alive[i % n])
            if any(i % n == self.cycle_first for i in range(self.turn + 1, nxt + 1)):
                self.wind = self.next_wind()     # everyone had a turn: the wind may change now
            self.turn = nxt % n
            self.start_turn()
            return
        self.state = "over"
        self.timer = 4.0
        if not any(alive):
            self.message = "DRAW!"
            self.winner = None
        else:
            self.winner = alive.index(True)
            w = self.tanks[self.winner]
            self.winner_team = w.team
            if w.team:
                self.message = f"TEAM {w.team} WINS!"
            else:
                self.message = "YOU WIN!" if w.name == "YOU" else f"{w.name} WINS!"
        self.events.append(("round", self.winner))

    def human_won(self):
        """The round went to a human, or to a team with a human in it."""
        if self.winner is None:
            return False
        w = self.tanks[self.winner]
        return any(not t.cpu and (t is w or self.winner_team and t.team == self.winner_team)
                   for t in self.tanks)

    def next_wind(self):
        return min(S_WIND, max(-S_WIND, self.wind + self.rng.uniform(-1, 1) * WIND_STEP))

    def score_round_and_restart(self):
        if self.state == "over" and self.winner is not None:
            for i, t in enumerate(self.tanks):     # in a team match every member scores
                if i == self.winner or self.winner_team and t.team == self.winner_team:
                    self.score[i] += 1
        self.new_round()


class Controls:
    """Held keys. Each player's drive direction is the most recently pressed of their pair, so a key
    whose release got lost (focus change) can't block driving the other way; reset() clears all."""
    NAMES = ("left", "right", "up", "down", "fast")

    def __init__(self):
        self.reset()

    def reset(self):
        for n in self.NAMES:
            setattr(self, n, False)
        self._drive = {}

    @staticmethod
    def _split(name):
        if name in ("drive_left", "drive_right"):
            name = "p1_" + name[6:]
        if name[:1] == "p" and name[1:2].isdigit() and name[2:] in ("_left", "_right"):
            return int(name[1]), name[3:]
        return None

    def press(self, name):
        d = self._split(name)
        if d:
            held = self._drive.setdefault(d[0], [])
            if d[1] in held:
                held.remove(d[1])
            held.append(d[1])
        else:
            setattr(self, name, True)

    def release(self, name):
        d = self._split(name)
        if d:
            held = self._drive.get(d[0], [])
            if d[1] in held:
                held.remove(d[1])
        else:
            setattr(self, name, False)

    def drive_of(self, slot):
        held = self._drive.get(slot)
        if not held:
            return 0
        return -1 if held[-1] == "left" else 1

    @property
    def drive(self):
        return self.drive_of(1)
