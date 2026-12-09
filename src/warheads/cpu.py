"""How CPU tanks pick targets and weapons, aim and dodge."""
import math
from dataclasses import replace

from .weapons import BERTHA, LASER, LASER_GRAZE, MINI, NUKE, QUAKE, QUAKE_L, SHELL, SHIELD, TRIPLE, WEAPONS
from .world import AIM_DOWN, S_DRIVE_SPEED


# aim noise: (start, decay per shot, floor); angle sd = 3.5*s deg, power sd = 6*s
AIM = {"rookie": (1.8, 0.92, 0.75), "normal": (1.0, 0.72, 0.22), "hard": (0.5, 0.72, 0.1),
       "veteran": (0.3, 0.6, 0.07), "ace": (0.17, 0.55, 0.05)}
# CPU: chance to raise interceptors while a foe has a nuke armed
SHIELD_CHANCE = {"rookie": 0.2, "normal": 0.5, "hard": 0.7, "veteran": 0.85, "ace": 0.95}
# CPU dodging per level: (chance to react to a shot coming its way, reaction time in s)
DODGE = {"rookie": (0.1, 0.9), "normal": (0.3, 0.6), "hard": (0.5, 0.45), "veteran": (0.7, 0.3),
         "ace": (0.85, 0.2)}
# CPU: a probe that lands this close to the target (screen px) means the range is found; rookies
# settle for less and move on to the warheads too early
PROBE_NEAR = {"rookie": 140, "normal": 80, "hard": 60, "veteran": 45, "ace": 35}
QUAKE_L_FALL = 60     # rough fall damage a whole-field quake does to a tank standing on the ground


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

    side = [o for o in weapon.offsets if o]   # outer shells: each must miss the shooter and its teammates too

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


class CpuPlayer:
    """Part of Game: CPU tanks: choosing a target and a weapon, the ballistic search spread over frames, aiming and dodging."""

    def pick_target(self, me):
        foes = self.foes(me) or [t for t in self.tanks if t is not me and t.alive]
        smart = me.level in ("veteran", "ace")
        if smart and any(t.armed for t in foes):
            return next(t for t in foes if t.armed)     # set off the nuke before it flies
        foes.sort(key=lambda e: abs(e.x - me.x) * self.world.scale / self.sw + ((e.hp + e.armor) / 100 if smart else 0))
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
        ranged = me.ranged.get(enemy.slot, 0)
        weapon = self._pick_weapon(me, enemy)
        laser = self.laser_angle(me, enemy) if weapon == LASER else None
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

    def _pick_weapon(self, me, enemy):
        """Shells first, to find the range; the limited warheads only once a probe has landed, chosen
        by how close it came, the hit points on both sides and the distance."""
        r, level = self.rng, me.level
        miss = me.misses.get(enemy.slot)
        if miss is None:
            return SHELL      # no probe yet at this target: feel it out with the unlimited shell
        smart = level in ("veteran", "ace")
        near = miss * self.world.scale < PROBE_NEAR.get(level, PROBE_NEAR["normal"])
        foe_hp = enemy.hp + enemy.armor
        lead = me.hp + me.armor - foe_hp
        dist = abs(me.x - enemy.x) * self.world.scale
        options = []
        # the nuke for a tough foe at a safe distance, once the range is found
        if self.usable(me, NUKE) and near and dist > 520 and (foe_hp > 60 or lead < -20) \
                and r.random() < (0.6 if smart else 0.35):
            options.append(NUKE)
        if self.usable(me, LASER) and r.random() < (0.6 if smart else 0.35) \
                and self.laser_angle(me, enemy) is not None:
            options.append(LASER)
        if self.usable(me, QUAKE_L) and lead > 25 and near and r.random() < 0.5:
            options.append(QUAKE_L)
        if smart and near and r.random() < 0.5:
            options.append(MINI)
        if self.usable(me, QUAKE) and lead > 10 and dist > WEAPONS[QUAKE].quake[0] * 0.75 and r.random() < 0.3:
            options.append(QUAKE)
        if self.usable(me, BERTHA) and near and foe_hp > 40 and r.random() < 0.5:
            options.append(BERTHA)
        if self.usable(me, TRIPLE) and not near and r.random() < 0.4:
            options.append(TRIPLE)      # the range is still rough: a spread covers more
        return options[0] if options else SHELL

    def _shot_spares_friends(self, me, a, p, weapon):
        """Every shell of this shot lands clear of the shooter and its teammates."""
        friends = self.friends(me) + [me]
        k = keep_off(self.world, weapon)
        for o in weapon.offsets:
            imp = self.world.fly(self.world.launch(me, a, p, weapon, spread=o), self.wind, self.tanks)
            if imp is not None and any(abs(imp[0] - f.x) < k for f in friends):
                return False
        return True

    def _laser_hits_friend(self, me, a):
        _, _, hits = self.world.beam(me, a, self.tanks)
        return any(self.allied(t, me) and d <= LASER_GRAZE / self.world.scale for t, d in hits)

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

    def _plan_dodges(self):
        """CPU tanks see the shot coming and may drive out of the way, depending on their level."""
        wd = self.world
        for o in self.tanks:
            if not o.cpu or o is self.active or not o.alive or self.dodge_left(o) <= 0 or o.armed \
                    or not self.may_dodge(o):
                continue
            chance, react = DODGE.get(o.level, DODGE["normal"])
            danger, catch = None, None
            for p in self.projectiles:
                flight = replace(p, trail=[])
                imp = wd.fly(flight, self.wind, self.tanks)
                if imp is None:
                    continue
                w = p.weapon
                if w.kind == "quake":
                    if abs(imp[0] - o.x) <= wd.half and o.y <= imp[1] <= o.y + wd.th + 1:
                        continue      # lands on this hull anyway: a dud, stay put
                    if self._catch_worth(o, w, imp[0]) and self._can_reach(o, imp[0], flight.age - p.age - react):
                        catch = imp[0]    # drive under it: on the hull a quake does (almost) nothing
                        continue
                    if not w.quake[0]:
                        continue      # nowhere to hide
                reach = keep_off(wd, w) + (wd.half + 4 if w.kind == "quake" else 2)   # a little margin
                if abs(imp[0] - o.x) < reach and (danger is None or abs(imp[0] - o.x) < abs(danger[0] - o.x)):
                    danger = (imp[0], reach)
            if (danger is None and catch is None) or self.rng.random() >= chance:
                continue
            if catch is not None and danger is None:
                self.dodges[id(o)] = {"dir": 1 if catch > o.x else -1, "wait": react, "x": catch, "catch": True}
                continue
            away = 1 if o.x >= danger[0] else -1
            if not wd.half + 2 < o.x + away * danger[1] < wd.w - wd.half - 2:
                away = -away      # backed against the edge: run the other way
            self.dodges[id(o)] = {"dir": away, "wait": react, "x": danger[0], "reach": danger[1]}

    def _catch_worth(self, o, w, x):
        """Drive under this quake? A plain one only if it would hit o or a teammate; Quake L if letting
        the whole field shake costs o's side at least as much as the other side, or o's life."""
        wd = self.world
        if w.quake[0]:
            return any(abs(x - t.x) < keep_off(wd, w) + wd.half for t in [o] + self.friends(o))
        if o.hp + o.armor <= QUAKE_L_FALL + 10:
            return True       # it would not survive the fall

        def cost(side):       # damage dealt; a tank it would finish off counts double
            return sum(min(QUAKE_L_FALL, t.hp + t.armor) + (QUAKE_L_FALL if t.hp + t.armor <= QUAKE_L_FALL else 0)
                       for t in side)
        return cost([o] + self.friends(o)) >= cost(self.foes(o))

    def _can_reach(self, o, x, time):
        """o can drive under x before the shell gets there, with the fuel it may spend on dodging."""
        gap = max(0.0, abs(x - o.x) - self.world.half * 0.5)
        speed = S_DRIVE_SPEED * o.speed / self.world.scale
        return gap <= self.dodge_left(o) and gap <= speed * max(0.0, time - 0.3)   # 0.3 s to get going

    def _cpu_dodge(self, o, dt):
        d = self.dodges.get(id(o))
        if d is None:
            return 0
        d["wait"] -= dt
        if d["wait"] > 0:
            return 0
        if d.get("catch"):
            if abs(o.x - d["x"]) <= self.world.half * 0.5:
                del self.dodges[id(o)]
                o.vx = 0.0     # right under the shell: stop
                return 0
            return d["dir"]
        if abs(o.x - d["x"]) >= d["reach"]:
            del self.dodges[id(o)]
            o.vx = 0.0     # safe: stop here instead of rolling on (maybe off a ledge)
            return 0
        return d["dir"]
