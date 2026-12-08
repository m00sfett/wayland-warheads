"""Falling snow and the snow it leaves on the ground and on the hulls."""
import math

import numpy as np

from .world import AIR, PACKED, S_WIND, SLUSH, SNOW, SNOWY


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
        k = round(SNOW_SEED[game.snow_level()] / wd.scale)
        if k:
            solid = wd.mat != AIR
            tops = np.where(solid.any(axis=0), wd.h - np.argmax(solid[::-1], axis=0), 0)
            for c in range(wd.w):
                wd.mat[tops[c]:min(wd.h, tops[c] + k), c] = SNOW
            wd.touch()

    @property
    def level(self):
        return self.gm.snow_level()

    def wanted(self):
        wd = self.gm.world     # the whole field, also when it is wider than the screen
        return int(SNOW_FLAKES.get(self.level, 0) * wd.w * wd.scale * self.gm.sh / 1e6)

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
            for c in self.rng.integers(0, wd.w, int((storm - 0.5) * 2 * 40 * wd.w * wd.scale / 1e3 * SNOW_FLUSH)):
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
        """Remove snow within r of (x, y); returns (count, (xs, ys) of the cleared pixels or None)."""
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

    def plow(self, t, d):
        """A barrel lowered below the horizon in the driving direction d works as a plow: the snow
        above the barrel line in front of the hull is thrown ahead. Returns False when the barrel
        tip sits in solid ground (dug in), which stops the tank."""
        wd = self.gm.world
        if (t.angle if d > 0 else 180 - t.angle) >= 0:
            return True
        px, py = t.x, t.y + wd.pivot
        mx, my = wd.muzzle(t)
        if wd.solid(mx, my) and (my < 0 or wd.mat[int(my), int(mx)] not in SNOWY):
            return False
        lo, hi = sorted((px + d * wd.half, mx))
        c0, c1 = math.ceil(lo - 0.5), math.floor(hi - 0.5)     # columns whose centre lies under the blade
        k = (my - py) / (mx - px)
        cnt = 0
        for c in range(max(0, c0), min(wd.w, c1 + 1)):
            col = wd.mat[max(0, int(py + (c + 0.5 - px) * k)):, c]
            m = np.isin(col, SNOWY)
            if m.any():
                cnt += int(m.sum())
                col[m] = AIR
        if cnt:
            wd.touch(c0, c1 + 1)
            n = min(6, cnt // 4 + 1)
            self.add(np.full(n, mx), np.full(n, my + 1.0), d * self.rng.uniform(60, 160, n) / wd.scale,
                     self.rng.uniform(40, 120, n) / wd.scale)
        return True

    def dig(self, c0, c1, lim):
        """Tracks blocked by snow shove all of it off columns c0..c1-1, if its top is at or below
        `lim`. Returns True if any was moved."""
        wd = self.gm.world
        dug = False
        for c in range(max(0, c0), min(wd.w, c1)):
            top = wd.surface(c)
            if 0 < top <= lim and wd.mat[top - 1, c] in SNOWY:
                wd.mat[top - self._depth(c, top):top, c] = AIR
                self._mark(c)
                dug = True
        return dug

    def press(self, c0, c1, lim):
        """Tracks rolling onto columns c0..c1-1 flatten their snow to a third, packed hard; only snow
        whose top is at or below `lim`, where the tracks reach. Returns True if any was pressed."""
        wd = self.gm.world
        pressed = False
        for c in range(max(0, c0), min(wd.w, c1)):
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
