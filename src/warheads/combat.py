"""What happens once a tank fires: shells, blasts, quakes, damage and the debris."""
import math
from dataclasses import dataclass

from .snow import DIRT_COLORS
from .weapons import (INTERCEPT_R, LASER, LASER_GRAZE, LASER_GRAZE_DMG, MINI, MINI_DIRECT, NUKE, NUKE_LEN,
                      SHELL, WEAPONS, impact_factor)
from .world import DT, Tank


S_FALL_SAFE = 12.0
FALL_DMG_PER_S = 0.75    # damage per screen px fallen beyond the safe height
MAX_PARTICLES = 1800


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


class Combat:
    """Part of Game: Shots in flight, explosions, quakes, damage, falling tanks, particles and screen shake."""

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
        self.last_shot[(t.slot, t.name)] = (t.angle, t.power, self.wind)   # kept across rounds for the HUD
        t.aim_at = None
        if t.cpu and self.cpu_plan is not None:
            t.aim_at = self.cpu_plan[3]
            slot = t.aim_at.slot
            t.ranged[slot] = t.ranged.get(slot, 0) + 1
            if w.kind != "laser":
                t.misses.pop(slot, None)   # filled in again by this volley's best shell
        t.ghosts = []
        t.ghost_wind = self.wind
        self.events.append(("fire", t.weapon))
        self.state = "flying"
        if w.kind == "laser":
            self._laser(t)
            return
        self.projectiles = [self.world.launch(t, weapon=w, spread=o) for o in w.offsets]
        mx, my = self.world.muzzle(t)
        self.effects.append(Effect("muzzle", mx, my, 4 / self.world.scale, 0.14, blocking=False))
        for _ in range(8):
            self._particle(mx, my, self.rng.uniform(-12, 12), self.rng.uniform(4, 22), 1.2,
                           0xFF9A9A9A, "smoke", self.rng.uniform(4, 9))
        budget = self.dodge_budget()
        for o in self.tanks:      # an own dodge budget is filled anew for every shot
            o.dodge_fuel = 0.0 if o is t or budget is None else budget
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
                self.hurt(victim, WEAPONS[LASER].damage * t.punch)
            elif d <= graze:
                self.hurt(victim, LASER_GRAZE_DMG * t.punch)
        self.events.append(("laser", 1.0))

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
                    self._note_miss(p.owner, p.x if hit != "out" else None)
                if hit != "out":
                    self.explode(p.x, p.y, p.weapon, hit if isinstance(hit, Tank) else None,
                                 impact_factor(p, wd.scale) if p.weapon.kind == "shell" else 1.0)

    def _note_miss(self, o, x):
        """A CPU remembers how far its best shell of the volley landed from the target ("out": far off)."""
        tgt = o.aim_at
        if tgt is None:
            return
        d = abs(x - tgt.x) if x is not None else self.world.w
        if self.world.edges == "wrap":
            d = min(d, self.world.w - d)     # across the edge it was close
        o.misses[tgt.slot] = min(d, o.misses.get(tgt.slot, d))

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
                    self.hurt(t, MINI_DIRECT)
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

    def hurt(self, t, dmg):
        dmg = int(round(dmg))
        if dmg <= 0 or not t.alive:
            return
        wd = self.world
        soak = min(t.armor, dmg)       # the armor bonus takes the hit first
        t.armor -= soak
        t.hp = max(0, t.hp - (dmg - soak))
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
