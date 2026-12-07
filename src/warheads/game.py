"""Qt-free game logic: terrain, tanks, ballistics, CPU aiming.

Coordinates are game pixels with y pointing UP (0 = bottom edge of the strip).
"""
import math
import random
from dataclasses import dataclass, field

H = 150            # strip height in game pixels
G = 120.0          # gravity, px/s^2
DT = 1 / 60
V_PER_POWER = 4.2  # power 100 -> 420 px/s, enough to cross a 1536 px wide strip
FUEL = 40.0        # px of driving per turn
TURN_ANGLE_SPEED = 40.0
TURN_POWER_SPEED = 25.0
TANK_HALF = 7      # tank is 2*TANK_HALF+1 px wide
TANK_H = 7         # tank height in px
PIVOT = 5.5        # barrel pivot height above the tank's base
BARREL = 8         # barrel length


@dataclass(frozen=True)
class Weapon:
    name: str
    radius: float
    damage: float
    count: int = 1
    spread: float = 0.0   # degrees between sub-shells
    ammo: int = -1        # -1 = unlimited


WEAPONS = (
    Weapon("Shell", 8, 45),
    Weapon("Big Bertha", 14, 60, ammo=2),
    Weapon("Triple Shot", 6, 28, count=3, spread=5, ammo=3),
)


@dataclass
class Tank:
    name: str
    x: float
    angle: float
    color: int
    cpu: bool = False
    y: float = 0.0
    hp: float = 100.0
    power: float = 60.0
    fuel: float = FUEL
    weapon: int = 0
    vy: float = 0.0
    fall_from: float | None = None
    shots: int = 0
    ammo: list = field(default_factory=lambda: [w.ammo for w in WEAPONS])

    @property
    def alive(self):
        return self.hp > 0

    def muzzle(self):
        a = math.radians(self.angle)
        return self.x + BARREL * math.cos(a), self.y + PIVOT + BARREL * math.sin(a)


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
    text: str = ""


@dataclass
class Explosion:
    x: float
    y: float
    r: float
    t: float = 0.0
    dur: float = 0.45


def generate_terrain(w, rng):
    waves = [(rng.uniform(14, 22), rng.uniform(1, 2.2), rng.uniform(0, 6.3)),
             (rng.uniform(6, 11), rng.uniform(3, 5.5), rng.uniform(0, 6.3)),
             (rng.uniform(2, 4), rng.uniform(9, 14), rng.uniform(0, 6.3))]
    base = rng.uniform(32, 42)
    hs = []
    for x in range(w):
        h = base + sum(a * math.sin(2 * math.pi * f * x / w + p) for a, f, p in waves)
        hs.append(min(85.0, max(8.0, h)))
    return hs


def ground_under(heights, x):
    i = int(x)
    return max(heights[max(0, i - TANK_HALF + 1):i + TANK_HALF])


def step(p, wind, dt=DT):
    p.vx += wind * dt
    p.vy -= G * dt
    p.x += p.vx * dt
    p.y += p.vy * dt
    p.age += dt


def collide(p, heights, tanks):
    """Return 'out', 'ground', a Tank, or None."""
    if p.x < 0 or p.x >= len(heights):
        return "out"
    for t in tanks:
        if t.alive and (t is not p.owner or p.age > 0.25) \
                and abs(p.x - t.x) <= TANK_HALF + 0.5 and t.y <= p.y <= t.y + TANK_H:
            return t
    if p.y <= heights[int(p.x)]:
        return "ground"
    return None


def launch(tank, angle=None, power=None, weapon=WEAPONS[0], spread=0.0):
    a = math.radians((tank.angle if angle is None else angle) + spread)
    v = (tank.power if power is None else power) * V_PER_POWER
    mx, my = tank.x + BARREL * math.cos(a), tank.y + PIVOT + BARREL * math.sin(a)
    return Projectile(mx, my, v * math.cos(a), v * math.sin(a), weapon, tank)


def fly(proj, wind, heights, tanks, max_steps=1500):
    """Simulate to impact; returns (x, y) or None when it leaves sideways."""
    for _ in range(max_steps):
        step(proj, wind)
        hit = collide(proj, heights, tanks)
        if hit == "out":
            return None
        if hit is not None:
            return proj.x, proj.y
    return None


def crater(heights, cx, cy, r):
    for x in range(max(0, int(cx - r)), min(len(heights), int(cx + r) + 1)):
        dx = x - cx
        if abs(dx) > r:
            continue
        dy = math.sqrt(r * r - dx * dx)
        bottom, top = cy - dy, cy + dy
        if heights[x] > bottom:
            # material above the hole collapses down into it
            heights[x] = max(0.0, heights[x] - (min(heights[x], top) - bottom))


def best_shot(shooter, target, wind, heights, tanks, weapon=WEAPONS[0]):
    """Grid search + refinement. Returns (angle, power, miss_distance)."""
    def score(a, p):
        imp = fly(launch(shooter, a, p, weapon), wind, heights, tanks)
        if imp is None:
            return 1e9
        d = abs(imp[0] - target.x) + 0.3 * abs(imp[1] - target.y)
        if abs(imp[0] - shooter.x) < weapon.radius + TANK_HALF + 2:
            d += 1e6  # never blow yourself up
        return d

    best = (1e18, 45, 50)
    for a in range(10, 171, 4):
        for p in range(20, 101, 5):
            best = min(best, (score(a, p), a, p))
    _, ba, bp = best
    for a in range(ba - 4, ba + 5):
        for p in range(bp - 5, bp + 6):
            if 5 <= a <= 175 and 10 <= p <= 100:
                best = min(best, (score(a, p), a, p))
    return best[1], best[2], best[0]


class Game:
    def __init__(self, width, rng=None, demo=False, hard=False):
        self.w = width
        self.rng = rng or random.Random()
        self.demo = demo
        self.hard = hard
        self.score = [0, 0]
        self.new_round()

    # --- setup -------------------------------------------------------
    def new_round(self):
        r = self.rng
        self.heights = generate_terrain(self.w, r)
        xs = [r.uniform(0.06, 0.3) * self.w, r.uniform(0.7, 0.94) * self.w]
        self.tanks = [Tank("YOU" if not self.demo else "CPU 1", xs[0], 45, 0xFF5CE65C, cpu=self.demo),
                      Tank("CPU" if not self.demo else "CPU 2", xs[1], 135, 0xFFF05050, cpu=True)]
        for t in self.tanks:
            i = int(t.x)
            pad = TANK_HALF + 3
            flat = sum(self.heights[i - pad:i + pad + 1]) / (2 * pad + 1)
            for x in range(i - pad, i + pad + 1):
                self.heights[x] = flat
            t.y = flat
        self.terrain_version = getattr(self, "terrain_version", 0) + 1
        self.wind = r.uniform(-20, 20)
        self.projectiles, self.explosions, self.particles = [], [], []
        self.turn = r.randrange(2)
        self.message = ""
        self.round_over = False
        self.timer = 0.0
        self.start_turn()

    @property
    def active(self):
        return self.tanks[self.turn]

    @property
    def other(self):
        return self.tanks[1 - self.turn]

    def start_turn(self):
        t = self.active
        t.fuel = FUEL
        if t.weapon and t.ammo[t.weapon] == 0:
            t.weapon = 0
        self.state = "aim"
        self.cpu_plan = None
        self.timer = 0.7
        if t.cpu:
            self.cpu_plan = self.plan_cpu_shot(t, self.other)

    def plan_cpu_shot(self, me, enemy):
        r = self.rng
        weapon = 0
        if me.ammo[1] and enemy.hp > 40 and r.random() < 0.35:
            weapon = 1
        elif me.ammo[2] and r.random() < 0.25:
            weapon = 2
        a, p, _ = best_shot(me, enemy, self.wind, self.heights, self.tanks, WEAPONS[weapon])
        # aim gets better with every shot this round
        s = max(0.08 if self.hard else 0.22, (0.5 if self.hard else 1.0) * 0.72 ** me.shots)
        a = min(175, max(5, a + r.gauss(0, 3.5 * s)))
        p = min(100, max(10, p + r.gauss(0, 6 * s)))
        return a, p, weapon

    # --- player actions ---------------------------------------------
    def select_weapon(self, i):
        t = self.active
        if self.state == "aim" and not t.cpu and 0 <= i < len(WEAPONS) and t.ammo[i] != 0:
            t.weapon = i

    def fire(self):
        if self.state != "aim":
            return
        t = self.active
        w = WEAPONS[t.weapon]
        if t.ammo[t.weapon] > 0:
            t.ammo[t.weapon] -= 1
        offs = [(k - (w.count - 1) / 2) * w.spread for k in range(w.count)]
        self.projectiles = [launch(t, weapon=w, spread=o) for o in offs]
        t.shots += 1
        self.state = "flying"

    def drive(self, direction, dt):
        t = self.active
        if self.state != "aim" or t.fuel <= 0 or t.vy:
            return
        d = direction * 30 * dt
        nx = min(self.w - TANK_HALF - 1, max(TANK_HALF, t.x + d))
        g0, g1 = ground_under(self.heights, t.x), ground_under(self.heights, nx)
        if g1 - g0 > 3 * abs(d) + 0.5:
            return  # too steep
        t.fuel -= abs(nx - t.x)
        t.x = nx
        if g1 > t.y:
            t.y = g1

    # --- simulation --------------------------------------------------
    def update(self, dt, ctl=None):
        """ctl: object with bool attrs left,right,up,down,fast,drive_left,drive_right."""
        self.timer -= dt
        t = self.active
        if self.state == "aim":
            if t.cpu:
                self._cpu_aim(t, dt)
            elif ctl is not None:
                k = 3 if ctl.fast else 1
                t.angle = min(180, max(0, t.angle + (ctl.left - ctl.right) * TURN_ANGLE_SPEED * k * dt))
                t.power = min(100, max(5, t.power + (ctl.up - ctl.down) * TURN_POWER_SPEED * k * dt))
                if ctl.drive_left != ctl.drive_right:
                    self.drive(-1 if ctl.drive_left else 1, dt)
        for p in list(self.projectiles):
            step(p, self.wind, dt)
            p.trail.append((p.x, p.y))
            del p.trail[:-40]
            hit = collide(p, self.heights, self.tanks)
            if hit is not None:
                self.projectiles.remove(p)
                if hit != "out":
                    self.explode(p.x, p.y, p.weapon, hit if isinstance(hit, Tank) else None)
        for e in list(self.explosions):
            e.t += dt
            if e.t >= e.dur:
                self.explosions.remove(e)
        for q in list(self.particles):
            q.life -= dt
            q.vy -= (20 if q.text else G) * dt
            q.x += q.vx * dt
            q.y += q.vy * dt
            if q.life <= 0 or (not q.text and 0 <= q.x < self.w and q.y < self.heights[int(q.x)]):
                self.particles.remove(q)
        settled = self._fall(dt)
        if self.state == "flying" and not self.projectiles and not self.explosions and settled:
            self._end_turn()
        elif self.state == "over" and self.timer <= 0:
            self.score_round_and_restart()

    def _cpu_aim(self, t, dt):
        if self.timer > 0 or self.cpu_plan is None:
            return
        a, p, w = self.cpu_plan
        t.weapon = w
        da, dp = a - t.angle, p - t.power
        t.angle += max(-60 * dt, min(60 * dt, da))
        t.power += max(-40 * dt, min(40 * dt, dp))
        if abs(da) < 0.5 and abs(dp) < 0.5:
            t.angle, t.power = a, p
            self.fire()

    def _fall(self, dt):
        settled = True
        for t in self.tanks:
            g = ground_under(self.heights, t.x)
            if t.y > g + 0.01:
                settled = False
                if t.fall_from is None:
                    t.fall_from = t.y
                t.vy -= G * dt
                t.y += t.vy * dt
                if t.y <= g:
                    drop = t.fall_from - g
                    t.y, t.vy, t.fall_from = g, 0.0, None
                    if drop > 6 and t.alive:
                        self.hurt(t, (drop - 6) * 1.5)
            else:
                t.y = max(t.y, g)
        return settled

    def hurt(self, t, dmg):
        dmg = int(round(dmg))
        if dmg <= 0 or not t.alive:
            return
        t.hp = max(0, t.hp - dmg)
        self.particles.append(Particle(t.x, t.y + TANK_H + 8, 0, 12, 1.4, 0xFFFFFFFF, f"-{dmg}"))
        if not t.alive:
            self.explosions.append(Explosion(t.x, t.y + TANK_H / 2, 13, dur=0.8))
            self._debris(t.x, t.y + TANK_H / 2, 40, [0xFFFFD040, 0xFFFF7020, t.color, 0xFF404040])

    def explode(self, x, y, weapon, direct=None):
        r = weapon.radius
        self.explosions.append(Explosion(x, y, r))
        crater(self.heights, x, y, r)
        self.terrain_version += 1
        self._debris(x, y, int(r * 2), [0xFF8A5A2B, 0xFF6B4220, 0xFF4E8F2E, 0xFFFFC040])
        for t in self.tanks:
            d = math.hypot(t.x - x, t.y + TANK_H / 2 - y)
            reach = r + TANK_HALF
            if t is direct or d < reach:
                frac = 1.0 if t is direct else 1 - d / reach
                self.hurt(t, weapon.damage * (0.35 + 0.65 * frac))

    def _debris(self, x, y, n, colors):
        r = self.rng
        for _ in range(n):
            a = r.uniform(0.15, math.pi - 0.15)
            v = r.uniform(25, 90)
            self.particles.append(Particle(x, y, v * math.cos(a), v * math.sin(a),
                                           r.uniform(0.6, 1.6), r.choice(colors)))

    def _end_turn(self):
        alive = [t.alive for t in self.tanks]
        if all(alive):
            self.turn ^= 1
            self.wind = min(25, max(-25, self.wind + self.rng.uniform(-5, 5)))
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
            self.message = "YOU WIN!" if w.name == "YOU" else f"{w.name} WINS!"

    def score_round_and_restart(self):
        if self.state == "over" and self.winner is not None:
            self.score[self.winner] += 1
        self.new_round()
