"""Qt-free game rules: rounds, turns, teams, driving and the update loop.

The pieces live in their own modules: world (terrain, tanks, ballistics), weapons, snow,
cpu (CPU players), combat (shots and damage), controls and settings.
"""
import math
import random

import numpy as np

from .combat import Combat
from .cpu import CpuPlayer
from .settings import ARMOR, COLORS, LEVELS, clean_settings, make_lineup
from .snow import Snow
from .weapons import NUKE, WEAPONS
from .world import AIM_DOWN, AIR, DEEP, S_DRIVE_SPEED, S_WIND, SNOWY, WOOD, Tank, World, generate_heights


S_FUEL = 80.0
DRIVE_RANGE = {"off": 0.0, "short": 40.0, "medium": S_FUEL, "long": 160.0}   # screen px of fuel
S_DRIVE_ACCEL = 200.0       # px/s²: full speed after 0.3 s
S_DRIVE_BRAKE = 600.0
HEAVE_AFTER = 0.35           # story: seconds pushing into a wall before the tracks bite over it
TURN_ANGLE_SPEED = 40.0
TURN_POWER_SPEED = 25.0
WIND_STEP = 0.2 * S_WIND     # max wind change between turn cycles (2 on the HUD's 0-10 scale)


class Game(CpuPlayer, Combat):
    def __init__(self, width, height, rng=None, demo=False, settings=None):
        """width/height: playfield size in screen px."""
        self.sw, self.sh = width, height
        self.rng = rng or random.Random()
        self.demo = demo
        self.opts = clean_settings(settings or {})
        self.events = []     # (name, value) sound cues for the frontend, drained by it
        self.driving = False
        self.last_shot = {}  # (slot, name) -> angle, power and wind of that tank's last shot
        self.new_match()

    # --- setup -------------------------------------------------------
    def new_match(self):
        """Player setup changes take effect here, not mid-match."""
        if self.demo:
            self.lineup = [(1, "CPU 1", "normal", ""), (2, "CPU 2", "normal", "")]
        else:
            self.lineup = make_lineup(self.opts["players"], self.opts["teams"])
        self.match_teams = self.opts["teams"]     # how teams start, fixed for the match
        self.match_armor = self.opts["armor"]     # the armor bonus too
        self.tanks = []                           # no armor carried over from the last match
        self.score = [0] * len(self.lineup)
        self.last_shot = {}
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
        armor, given_up = ARMOR[self.match_armor]
        left = {(t.slot, t.name): t.armor for t in self.tanks}    # armor lasts the whole match
        self.tanks = []
        for k, (slot, name, kind, team) in enumerate(self.lineup):
            x = xs[k] * wd.w
            t = Tank(name, x, 45 if x < wd.w / 2 else 135, COLORS[(slot - 1) % len(COLORS)],
                     cpu=kind != "human", level=kind if kind in LEVELS else "normal", slot=slot,
                     team=team, fuel=DRIVE_RANGE[self.drive_rules()[0]] / s, armor=left.get((slot, name), armor))
            for w in given_up:
                t.ammo[[w2.name for w2 in WEAPONS].index(w)] = 0
            self.tanks.append(t)
        for t in self.tanks:
            self._level(t)
        self.snow = Snow(self)
        for t in self.tanks:
            t.y = wd.support(t.x, wd.h)     # on top of the fresh snow
        wd.touch()
        self.wind = r.uniform(-0.5, 0.5) * S_WIND
        self._clear_air()
        self.turn = self.cycle_first = r.randrange(n)
        self.message = ""
        self.banner, self.banner_t = "", 0.0
        self.winner, self.winner_team = None, ""
        self.team_last, self.cycle_seen = {}, set()
        self.timer = 0.0
        self.start_turn()

    def _level(self, t):
        """Level the ground under tank t and ease it into the terrain around, keeping the material layers."""
        wd = self.world
        i, pad = int(t.x), wd.half + 3
        top = int(np.mean([wd.surface(c) for c in range(i - pad, i + pad + 1)]))
        gap = min((abs(o.x - t.x) for o in self.tanks if o is not t), default=wd.w)
        ramp = int(max(0, min(4 * pad, gap / 2 - pad)))    # never reaches into a neighbour's spot
        for c in range(max(0, i - pad - ramp), min(wd.w, i + pad + ramp + 1)):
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

    def _clear_air(self):
        """Nothing flying, burning or crumbling: the state at the start of a round."""
        self.projectiles, self.effects, self.particles, self.timers = [], [], [], []
        self.collapse = None
        self.quakes = []
        self.dodges = {}

    def snow_level(self):
        return self.opts["snow"]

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

    def drive_rules(self):
        """(drive, dodge) options: how far a tank drives in its turn and while a foe's shot flies."""
        return self.opts["drive"], self.opts["dodge"]

    def fuel_full(self, t):
        """Fuel a tank starts its turn with."""
        return DRIVE_RANGE[self.drive_rules()[0]] / self.world.scale

    def dodge_budget(self):
        """Own dodge budget per enemy shot in game px, or None: dodging uses the fuel left from the turn."""
        drive, dodge = self.drive_rules()
        if drive == "off" or dodge == "off":
            return 0.0
        return None if dodge == "turn" else DRIVE_RANGE[dodge] / self.world.scale

    def may_dodge(self, t):
        """Whether this tank may drive while another tank's shot is in the air (CPU / player dodging options)."""
        return self.opts["dodge_cpu" if t.cpu else "dodge_human"]

    def dodge_left(self, t):
        b = self.dodge_budget()
        return t.fuel if b is None else min(b, t.dodge_fuel)

    def start_turn(self):
        t = self.active
        t.fuel = max(0.0, self.fuel_full(t) - t.dodged)   # dodging ate into this turn
        t.dodged = 0.0
        t.shield = False
        for o in self.tanks:
            o.vx, o.bogged = 0.0, False     # nobody rolls on into the new turn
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

    def drive(self, direction, dt, tank=None, dodge=False):
        """Drive the active tank in its turn, or (dodge=True) any other tank while a shot is in the air."""
        t, wd = tank or self.active, self.world
        pool = "dodge_fuel" if dodge and self.dodge_budget() is not None else "fuel"
        if (self.state not in ("aim", "roam") and not dodge) or (self.dodge_left(t) if dodge else t.fuel) <= 0 \
                or t.fall_from is not None or not t.alive:
            t.vx, t.stall = 0.0, 0.0
            return False
        vmax = S_DRIVE_SPEED * t.speed / wd.scale
        top = vmax * t.grip if t.bogged else vmax
        if direction:
            if t.vx * direction < 0:
                t.vx, t.stall = 0.0, 0.0    # reversing stops first, and the push starts over
            t.vx = direction * min(top, abs(t.vx) + S_DRIVE_ACCEL / wd.scale * dt)
        else:
            t.stall = 0.0
            t.vx = math.copysign(max(0.0, abs(t.vx) - S_DRIVE_BRAKE / wd.scale * dt), t.vx)
        if not t.vx:
            return False
        d, left, moved = (1 if t.vx > 0 else -1), abs(t.vx) * dt, False
        while left > 1e-9 and getattr(t, pool) > 0:     # one pixel at a time, so no step gets skipped
            step = min(1.0, left)
            left -= step
            nx = min(wd.w - wd.half - 1, max(wd.half, t.x + d * step))
            if nx == t.x:     # map edge
                t.vx = 0.0
                break
            if not self.snow.plow(t, d):     # the lowered barrel dug into a rise
                if not t.lift:
                    t.vx = 0.0
                    break
                t.angle = 0.0 if d > 0 else 180.0    # story: the barrel rides up over it
            # the tracks only work the new ground ahead, never the ground under the hull or another tank
            front = (int(t.x) + wd.half + 1, int(nx) + wd.half + 1) if d > 0 else \
                    (int(nx) - wd.half, int(t.x) - wd.half)
            free = front[0] < front[1] and not any(
                o is not t and o.alive and abs(int(o.x) - c) <= wd.half for o in self.tanks for c in front)
            hull = int(round(t.y)) + wd.th
            snowy = free and self.snow.press(*front, hull)   # tracks push into snow up to the hull top
            reach = wd.climb + (wd.climb_run - wd.climb) * abs(t.vx) / vmax   # a run-up gets over more
            if t.heave and t.stall >= HEAVE_AFTER and not wd.stone_in_body(nx, t.y):
                reach = wd.th    # stalled against dirt: the tracks bite over a wall as high as the hull
            ny = self._rest(t, nx, reach)
            if not wd.body_free(nx, ny):
                dug = free and self.snow.dig(*front, hull)    # snow up to the hull top never blocks
                if (free and self._crush(*front, int(round(t.y)), hull)) or dug:   # nor do crates and fences
                    snowy, ny = snowy or dug, self._rest(t, nx, reach)
                if not wd.body_free(nx, ny):
                    t.vx = 0.0    # wall, overhang or snow above the hull in the way
                    t.stall += dt
                    break
            if self._obstacle(t, nx, ny, d):
                t.vx = 0.0
                break
            dist = abs(nx - t.x)
            cost = dist + max(0.0, ny - t.y) * 1.5 + (dist * 0.5 if snowy else 0.0)
            setattr(t, pool, getattr(t, pool) - cost)
            if dodge and pool == "fuel":
                t.dodged += cost
            if ny - t.y > wd.climb:
                t.vx *= 0.5   # the bump ate the run-up
            t.bogged = snowy or (t.bogged and front[0] >= front[1])   # still on the same columns
            if snowy and abs(t.vx) > vmax * t.grip:
                left *= vmax * t.grip / abs(t.vx)
                t.vx = d * vmax * t.grip
            t.x, t.y, moved = nx, ny, True
            t.stall = 0.0
        return moved

    def _crush(self, c0, c1, y0, lim):
        """Tracks break the wood in columns c0..c1-1 between rows y0 and lim, unless it reaches higher."""
        wd, done = self.world, False
        y0 = max(0, y0)
        for c in range(max(0, c0), min(wd.w, c1)):
            col = wd.mat[:, c]
            if (col[lim:lim + wd.th] == WOOD).any():
                continue        # taller than the tank: a wall of wood stops it
            hit = np.nonzero(col[y0:lim] == WOOD)[0]
            if len(hit):
                col[y0 + hit] = AIR
                top = col[y0:lim + wd.th]
                top[np.isin(top, SNOWY)] = AIR     # the snow on it goes too
                done = True
                for _ in range(2):
                    self._particle(c + 0.5, y0 + hit[-1], self.rng.uniform(-12, 12) / wd.scale,
                                   self.rng.uniform(10, 30) / wd.scale, 0.8, 0xFF9C6B3A)
        if done:
            wd.touch(c0, c1)
        return done

    def _obstacle(self, t, nx, ny, d):
        """Something besides the terrain in the way of tank t at (nx, ny)? The story's props are."""
        return False

    def _rest(self, t, nx, reach):
        ny = self.world.support(nx, int(round(t.y + reach)))
        return t.y if ny < t.y - self.world.climb else ny     # over an edge: falls from there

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
                if o is t or not o.alive or o.armed or not self.may_dodge(o):     # an armed launcher is bolted down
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
