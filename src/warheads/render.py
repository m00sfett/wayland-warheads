"""Drawing the battlefield: tanks, shells, trails, blasts, the nuke, particles and snowflakes."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

from .weapons import NUKE_LEN, WEAPONS
from .world import S_WIND


FIRE = (QColor(255, 255, 240), QColor(255, 236, 128), QColor(255, 176, 56), QColor(230, 90, 30))
MINI_FIRE = (QColor(255, 255, 255), QColor(200, 235, 255), QColor(120, 180, 255), QColor(60, 90, 200))
# per weapon: trail, glow colour, core radius (screen px)
WEAPON_LOOK = ((QColor(190, 225, 255, 170), QColor(150, 210, 255), 3),     # Mini Shell
               (QColor(255, 232, 170, 190), QColor(255, 236, 170), 5),     # Shell
               (QColor(205, 255, 150, 170), QColor(170, 240, 90), 4),      # Triple Shot
               (QColor(255, 170, 90, 200), QColor(255, 120, 40), 8),       # Big Bertha
               (QColor(200, 170, 120, 190), QColor(160, 210, 90), 6),      # Quake
               (QColor(255, 120, 230, 200), QColor(255, 90, 220), 3),      # Laser
               (QColor(200, 170, 120, 190), QColor(160, 210, 90), 8),      # Quake L
               (QColor(255, 90, 70, 210), QColor(255, 60, 40), 8),         # Nuke
               (QColor(154, 208, 255, 200), QColor(154, 208, 255), 3))     # Interceptors (never fly)
TEAM_COLORS = {"A": QColor(120, 190, 255), "B": QColor(255, 140, 110)}
FLAKE = QColor(236, 244, 255, 235)
HULL_SNOW = QColor(244, 247, 251)


class Painting:
    """Part of GameView: paints the game state each frame. Uses the view's height, time, fonts and game."""

    def X(self, x):
        return x * self.game.world.scale

    def Y(self, y):
        return self.height() - y * self.game.world.scale

    def paint_game(self, painter):
        gm = self.game
        if gm is None:
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        cam = self.cam_px(gm)
        painter.save()
        painter.translate(-cam, 0)      # story fields are wider than the screen
        if hasattr(gm, "props"):
            self.draw_story(painter, gm)
        for t in gm.tanks:
            self.draw_tank(painter, gm, t)
        if self._settings["ghost"]:
            for t in gm.tanks:
                if not t.alive:
                    continue          # a knocked-out tank's last shot is no longer of interest
                tint = QColor.fromRgba(t.color)
                tint.setAlpha(190)
                for tr in t.ghosts:   # dark underlay keeps it visible on bright wallpapers
                    self.draw_trail(painter, tr, QColor(0, 0, 0, 70), 3.2, True)
                    self.draw_trail(painter, tr, tint, 1.4, True)
                if t.ghosts and len(t.ghosts[0]) > 2:    # a laser has no wind to show
                    self.draw_ghost_wind(painter, t)
        for e in gm.effects:
            if e.kind == "nuke":
                self.draw_nuke(painter, e)
        for q in gm.particles:
            self.draw_particle(painter, q)
        self.draw_flakes(painter, gm)
        for e in gm.effects:
            if e.kind != "nuke":
                self.draw_effect(painter, e)
        for p in gm.projectiles:
            look = WEAPON_LOOK[WEAPONS.index(p.weapon)]
            self.draw_trail(painter, p.trail, look[0], 2.2 if look[2] >= 7 else 1.6, False)
            self.draw_projectile(painter, p)
        painter.restore()
        if hasattr(gm, "engaged"):
            self.draw_offscreen(painter, gm, cam)

    def cam_px(self, gm):
        """Camera offset in screen px, on whole game pixels so terrain and sprites move together."""
        return int(round(getattr(gm, "cam", 0.0))) * gm.world.scale

    def draw_trail(self, p, trail, color, width, dashed):
        if len(trail) < 2:
            return
        s, base = self.game.world.scale, self.height()
        path = QPainterPath()
        prev = None
        jumps = len(trail) > 2     # a laser is one straight segment, never a wrap
        for x, y in trail:
            pt = QPointF(x * s, base - y * s)
            if prev is None or jumps and abs(pt.x() - prev.x()) > 200:   # wrap jump: start a new segment
                path.moveTo(pt)
            else:
                path.lineTo(pt)
            prev = pt
        pen = QPen(color, width)
        if dashed:
            pen.setDashPattern([4, 4])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    def draw_ghost_wind(self, p, t):
        """Wind of the shot that drew this ghost trail, at the top of its arc."""
        s, base = self.game.world.scale, self.height()
        x, y = max(t.ghosts[0], key=lambda pt: pt[1])
        sx, sy = x * s, max(20.0, base - y * s - 22)
        w = t.ghost_wind / S_WIND
        txt = f"{abs(w) * 10:.1f}"
        p.setFont(self.font)
        tw = p.fontMetrics().horizontalAdvance(txt)
        box = QRectF(sx - (tw + 34) / 2, sy - 11, tw + 34, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(27, 19, 12, 170))
        p.drawRoundedRect(box, 11, 11)
        ax, ay, d = box.left() + 14, sy, 1 if w >= 0 else -1
        tint = QColor.fromRgba(t.color)     # same colour as the tank's trail
        tint.setAlpha(230)
        p.setPen(QPen(tint, 2))
        p.drawLine(QPointF(ax - 6 * d, ay), QPointF(ax + 4 * d, ay))
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        p.drawPolygon(QPolygonF([QPointF(ax + 8 * d, ay), QPointF(ax + 2 * d, ay - 4), QPointF(ax + 2 * d, ay + 4)]))
        p.setPen(tint)
        p.drawText(QRectF(box.left() + 24, box.top(), tw + 6, 22), Qt.AlignVCenter | Qt.AlignLeft, txt)

    def draw_projectile(self, p, pr):
        x, y = self.X(pr.x), self.Y(pr.y)
        kind = pr.weapon.kind
        big = kind == "nuke"
        _, glow, r = WEAPON_LOOK[WEAPONS.index(pr.weapon)]
        if y < 0:      # above the screen: marker on the top edge
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 196, 64) if int(self.time * 6) % 2 else QColor(255, 140, 40))
            p.drawPolygon(QPolygonF([QPointF(x, 3), QPointF(x - 7, 15), QPointF(x + 7, 15)]))
            p.setFont(self.font)
            p.setPen(QColor(255, 230, 190))
            p.drawText(QRectF(x - 40, 17, 80, 18), Qt.AlignCenter, f"{int(-y)}")
            return
        if big:
            r *= 1.25 if int(self.time * 8) % 2 else 0.9
        grad = QRadialGradient(QPointF(x, y), r * 1.6)
        grad.setColorAt(0, QColor(255, 255, 255))
        grad.setColorAt(0.35, glow)
        c = QColor(glow)
        c.setAlpha(0)
        grad.setColorAt(1, c)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(x, y), r * 1.6, r * 1.6)
        if kind == "quake":     # seismic charge: pulsing ring
            k = (self.time * 2.5) % 1
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(200, 240, 120, int(200 * (1 - k))), 2))
            p.drawEllipse(QPointF(x, y), r + 10 * k, r + 10 * k)
        elif pr.weapon.radius >= 28:   # heavy shell: dark casing in the glow
            p.setBrush(QColor(60, 40, 30))
            p.drawEllipse(QPointF(x, y), r * 0.45, r * 0.45)

    def draw_tank(self, p, gm, t):
        wd, s = gm.world, gm.world.scale
        half, th = wd.half, wd.th
        x0 = int(round(t.x))
        base = self.height()
        body = QColor.fromRgba(t.color if t.alive else 0xFF3A3A3A)
        dark, light = body.darker(165), body.lighter(125)

        def blk(gx, gy, gw, gh, col):   # gy: game row from the ground up
            p.fillRect(QRectF(gx * s, base - (gy + gh) * s, gw * s, gh * s), col)

        p.setRenderHint(QPainter.Antialiasing, False)
        y = int(round(t.y))
        if t.kind != "tank":
            self.draw_bunker(p, gm, t, blk, x0, y, body)
            p.setRenderHint(QPainter.Antialiasing, True)
            if t.alive:
                self.draw_tank_marks(p, gm, t, x0, y, body)
            return
        if t.alive:     # barrel first, so the turret overlaps its root
            a = math.radians(t.angle)
            bt = max(1, round(4 / s))
            for i in range(2, wd.barrel + 1):
                bx, by = x0 + i * math.cos(a), y + wd.pivot + i * math.sin(a)
                blk(int(bx) - bt // 2, int(by) - bt // 2, bt, bt, QColor(206, 206, 200))
                blk(int(bx) - bt // 2, int(by) - bt // 2, bt, 1, QColor(140, 140, 136))
        rows = [(0.0, "track"), (0.14, "wheels"), (0.32, "tracktop"), (0.4, "hull_d"),
                (0.5, "hull"), (0.58, "hull_l"), (0.66, "turret"), (0.9, "turret_l")]
        wheel = max(2, round(6 / s))
        for j in range(th):
            f = j / th
            kind = [k for lim, k in rows if f >= lim][-1]
            gy = y + j
            if kind == "track":
                blk(x0 - half + 1, gy, 2 * half - 1, 1, QColor(70, 70, 68))
            elif kind == "wheels":
                for wx in range(x0 - half + 1, x0 + half, wheel):
                    blk(wx, gy, max(1, wheel - 1), 1, QColor(150, 150, 144))
            elif kind == "tracktop":
                blk(x0 - half, gy, 2 * half + 1, 1, QColor(42, 42, 40))
            elif kind == "hull_d":
                blk(x0 - half, gy, 2 * half + 1, 1, dark)
            elif kind == "hull":
                blk(x0 - half + 1, gy, 2 * half - 1, 1, body)
            elif kind == "hull_l":
                blk(x0 - half + 2, gy, 2 * half - 3, 1, light)
            else:
                k = (f - 0.66) / 0.34
                tw = max(2, int(half * (0.55 - 0.25 * k)))
                blk(x0 - tw, gy, 2 * tw + 1, 1, light if kind == "turret_l" else body)
        cap = int(round(t.snow))
        if cap:      # snow on the turret and on the hull beside it
            tw = max(2, int(half * 0.3))
            blk(x0 - tw, y + th, 2 * tw + 1, cap, HULL_SNOW)
            shoulder = y + int(math.ceil(0.66 * th))
            sw = max(1, half - 2 - max(2, int(half * 0.55)))
            blk(x0 - half + 2, shoulder, sw, cap, HULL_SNOW)
            blk(x0 + half - 1 - sw, shoulder, sw, cap, HULL_SNOW)
        p.setRenderHint(QPainter.Antialiasing, True)
        if t.alive:
            self.draw_tank_marks(p, gm, t, x0, y, body)

    def draw_tank_marks(self, p, gm, t, x0, y, body):
        """Health bar, team badge, shield dome, nuke warning and the turn marker above a tank."""
        wd, s = gm.world, gm.world.scale
        half, base = wd.half, self.height()
        cx = x0 * s
        top = base - (y + wd.pivot + wd.barrel) * s - 14
        bw = 2 * half * s
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(QRectF(cx - bw / 2 - 1, top - 1, bw + 2, 6), 3, 3)
        if t.team in TEAM_COLORS:   # team badge left of the health bar
            box = QRectF(cx - bw / 2 - 17, top - 5, 13, 13)
            p.setBrush(TEAM_COLORS[t.team])
            p.drawRoundedRect(box, 3, 3)
            p.setFont(self.badge_font)
            p.setPen(QColor(27, 19, 12))
            p.drawText(box, Qt.AlignCenter, t.team)
            p.setPen(Qt.NoPen)
        hpc = body if t.hp > 30 else QColor(255, 176, 56)
        p.setBrush(hpc)
        p.drawRoundedRect(QRectF(cx - bw / 2, top, max(2.0, bw * min(1.0, t.hp / t.max_hp)), 4), 2, 2)
        if t.armor > 0:  # armor bonus: a steel strip above the health bar
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(QRectF(cx - bw / 2 - 1, top - 5, bw + 2, 4), 2, 2)
            p.setBrush(QColor(196, 206, 218))
            p.drawRoundedRect(QRectF(cx - bw / 2, top - 4, bw * min(1.0, t.armor / 100), 2), 1, 1)
        if t.shield:     # interceptors up: faint dome
            r = (wd.half + 10) * s
            pulse = 0.5 + 0.5 * math.sin(self.time * 4)
            p.setBrush(QColor(154, 208, 255, int(25 + 25 * pulse)))
            dome = QRectF(cx - r, base - y * s - r, 2 * r, 2 * r)
            p.setPen(QPen(QColor(0, 0, 0, 60), 3.5))
            p.drawChord(dome, 0, 180 * 16)
            p.setPen(QPen(QColor(154, 208, 255, int(150 + 80 * pulse)), 1.8, Qt.DashLine))
            p.drawChord(dome, 0, 180 * 16)
            p.setPen(Qt.NoPen)
        if t.armed:      # warning for everyone: something big is coming, from here
            lit = int(self.time * 3) % 2 == 0
            p.setFont(self.font)
            txt = "☢ ARMED"
            tw = p.fontMetrics().horizontalAdvance(txt) + 14
            box = QRectF(cx - tw / 2, top - 40, tw, 20)
            p.setBrush(QColor(200, 30, 20, 220) if lit else QColor(60, 10, 8, 200))
            p.drawRoundedRect(box, 4, 4)
            p.setPen(QColor(255, 236, 200))
            p.drawText(box, Qt.AlignCenter, txt)
            p.setPen(Qt.NoPen)
        if t is gm.active and gm.state == "aim":
            bob = 3 * math.sin(self.time * 5)
            p.setBrush(QColor(255, 210, 90))
            p.drawPolygon(QPolygonF([QPointF(cx, top - 6 + bob), QPointF(cx - 6, top - 14 + bob),
                                     QPointF(cx + 6, top - 14 + bob)]))

    def draw_flakes(self, p, gm):
        sn = gm.snow
        if not len(sn.x):
            return
        s, base = gm.world.scale, self.height()
        sz = max(2, s)
        xs, ys = (sn.x * s).astype(int), (base - sn.y * s).astype(int)
        cam = self.cam_px(gm)
        on = (ys >= 0) & (ys < base) & (xs >= cam - sz) & (xs < cam + self.width())
        rects = [QRect(x, y, sz, sz) for x, y in zip(xs[on].tolist(), ys[on].tolist())]
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setPen(Qt.NoPen)
        p.setBrush(FLAKE)
        p.drawRects(rects)       # one call for all flakes instead of one per flake
        p.setRenderHint(QPainter.Antialiasing, True)

    def draw_particle(self, p, q):
        s = self.game.world.scale
        x, y = q.x * s, self.height() - q.y * s
        if q.kind == "text":
            p.setFont(self.font)
            p.setPen(QColor(0, 0, 0, 170))
            p.drawText(QRectF(x - 39, y - 9, 80, 20), Qt.AlignCenter, q.text)
            p.setPen(QColor(255, 248, 230))
            p.drawText(QRectF(x - 40, y - 10, 80, 20), Qt.AlignCenter, q.text)
        elif q.kind in ("smoke", "dust"):
            life = max(0.0, min(1.0, q.life / 1.6))
            r = q.size * (1 + q.age * 1.4)
            c = QColor.fromRgba(q.color)
            c.setAlpha(int(110 * life))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), r, r)
        elif q.kind == "ash":
            c = QColor.fromRgba(q.color)
            c.setAlpha(int(200 * min(1.0, q.life)))
            p.fillRect(QRectF(x, y, 2, 2), c)
        elif q.kind == "spark":
            p.fillRect(QRectF(x - 1, y - 1, max(2, s), max(2, s)), QColor.fromRgba(q.color))
        else:
            sz = q.size * s
            p.fillRect(QRectF(x, y, sz, sz), QColor.fromRgba(q.color))

    def draw_effect(self, p, e):
        s = self.game.world.scale
        x, y = e.x * s, self.height() - e.y * s
        k = e.t / e.dur
        p.setPen(Qt.NoPen)
        if e.kind == "laser":
            a, b = QPointF(x, y), QPointF(e.x2 * s, self.height() - e.y2 * s)
            fade = (1 - k) ** 1.5
            flick = 0.85 + 0.15 * math.sin(self.time * 90)
            for width, col in ((14, QColor(255, 40, 200)), (7, QColor(255, 110, 230)), (2.5, QColor(255, 255, 255))):
                c = QColor(col)
                c.setAlphaF(min(1.0, (0.25 if width > 10 else 0.9) * fade * flick))
                pen = QPen(c, width * (0.6 + 0.4 * fade))
                pen.setCapStyle(Qt.RoundCap)
                p.setPen(pen)
                p.drawLine(a, b)
            p.setPen(Qt.NoPen)
            for pt, r in ((a, 9), (b, 16)):
                grad = QRadialGradient(pt, r)
                c = QColor(255, 120, 230)
                c.setAlphaF(0.8 * fade)
                grad.setColorAt(0, QColor(255, 255, 255, int(230 * fade)))
                grad.setColorAt(0.4, c)
                grad.setColorAt(1, QColor(255, 40, 200, 0))
                p.setBrush(grad)
                p.drawEllipse(pt, r, r)
            return
        if e.kind == "intercept":    # interceptor streak from the tank to the shell it caught
            a, b = QPointF(x, y), QPointF(e.x2 * s, self.height() - e.y2 * s)
            head = min(1.0, k * 4)
            tip = a + (b - a) * head
            pen = QPen(QColor(220, 235, 255, int(220 * (1 - k))), 2)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(a, tip)
            p.setPen(Qt.NoPen)
            return
        if e.kind == "blast":
            r = e.r * s * (0.35 + 0.65 * (1 - (1 - min(1.0, k * 1.6)) ** 3)) * 1.15
            fade = 1 - k
            grad = QRadialGradient(QPointF(x, y), max(1.0, r))
            colors = MINI_FIRE if e.style == "mini" else FIRE
            if e.style == "big":    # pressure ring racing ahead of the fireball
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(255, 236, 200, int(170 * (1 - k))), 2 + 3 * (1 - k)))
                rr = e.r * s * (0.6 + 1.8 * k)
                p.drawEllipse(QPointF(x, y), rr, rr * 0.7)
                p.setPen(Qt.NoPen)
            for stop, col, a in ((0, colors[0], 1), (0.3, colors[1], 0.95), (0.6, colors[2], 0.8), (1, colors[3], 0)):
                c = QColor(col)
                c.setAlphaF(max(0.0, min(1.0, a * fade * (1.3 if stop < 0.3 else 1))))
                grad.setColorAt(stop, c)
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(x, y), r, r)
        elif e.kind == "muzzle":
            r = 14 * (1 - k)
            grad = QRadialGradient(QPointF(x, y), max(1.0, r))
            grad.setColorAt(0, QColor(255, 255, 230, 240))
            grad.setColorAt(1, QColor(255, 160, 40, 0))
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(x, y), r, r)
        elif e.kind == "quake":
            if e.t < 0.7:   # dust burst where the charge hit
                k = e.t / 0.7
                r = 30 + 90 * (1 - (1 - k) ** 2)
                p.setBrush(QColor(150, 120, 80, int(120 * (1 - k))))
                p.drawEllipse(QPointF(x, y), r, r * 0.45)
            reach = e.t * e.speed
            if reach < e.r:     # the two wave fronts running along the ground
                wd = self.game.world
                for side in (-1, 1):
                    fx = e.x + side * reach
                    if not 0 <= fx < wd.w:
                        continue
                    sx, sy = fx * s, self.height() - wd.surface(fx) * s
                    glow = QRadialGradient(QPointF(sx, sy), 46)
                    glow.setColorAt(0, QColor(230, 250, 160, 150))
                    glow.setColorAt(0.5, QColor(170, 200, 90, 70))
                    glow.setColorAt(1, QColor(120, 150, 60, 0))
                    p.setBrush(QBrush(glow))
                    p.drawEllipse(QPointF(sx, sy), 46, 22)
                    p.setBrush(Qt.NoBrush)
                    for i in range(3):     # ripples trailing the front
                        rx = sx - side * (10 + i * 16)
                        p.setPen(QPen(QColor(220, 240, 150, 160 - i * 45), 2))
                        p.drawArc(QRectF(rx - 9, sy - 14, 18, 28), (90 - side * 70) * 16, side * 140 * 16)
                    p.setPen(Qt.NoPen)
        elif e.kind == "shock":
            r = e.r * s * (1 - (1 - k) ** 2)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 240, 220, int(160 * (1 - k))), 3 + 6 * (1 - k)))
            p.drawEllipse(QPointF(x, y), r, r * 0.22)

    def draw_nuke(self, p, e):
        """Flash, silent growth of the mushroom, cloud turning to fire with the quake, slow fade."""
        s = self.game.world.scale
        H = self.height()
        t = e.t
        cx, gy = e.x * s, H - e.y * s
        R = e.r * s
        fade = max(0.0, min(1.0, (NUKE_LEN - t) / 1.4))
        if t < 1.4:
            fire = 0.18
        elif t < 1.9:
            fire = 0.18 + 0.82 * ((t - 1.4) / 0.5) ** 2
        else:
            fire = math.exp(-(t - 1.9) / 1.3)
        p.setPen(Qt.NoPen)
        # glowing crater
        grad = QRadialGradient(QPointF(cx, gy), R * 1.3)
        grad.setColorAt(0, QColor(255, 210, 120, int(230 * max(fire, 0.4) * fade)))
        grad.setColorAt(0.5, QColor(220, 70, 20, int(150 * fade)))
        grad.setColorAt(1, QColor(120, 20, 10, 0))
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(cx, gy), R * 1.3, R * 0.8)
        # initial fireball hugging the ground
        if t < 1.0:
            k = t / 1.0
            r = R * (0.5 + 0.6 * math.sqrt(k))
            grad = QRadialGradient(QPointF(cx, gy - r * 0.3), r)
            grad.setColorAt(0, QColor(255, 255, 235, int(255 * (1 - k))))
            grad.setColorAt(0.5, QColor(255, 190, 70, int(220 * (1 - k))))
            grad.setColorAt(1, QColor(255, 90, 30, 0))
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(cx, gy - r * 0.3), r, r)
        # the mushroom
        rise = 1 - (1 - min(1.0, max(0.0, (t - 0.1) / 1.7))) ** 3
        top_y = gy - (0.16 + 0.34 * rise) * H - 0.03 * H * max(0.0, t - 1.8)
        cap_w = R * (0.7 + 1.5 * rise)
        cap_h = cap_w * 0.45
        stem_w = R * (0.22 + 0.16 * rise)
        smoke = QColor(70, 56, 48, int(235 * fade))
        smoke2 = QColor(110, 88, 72, int(220 * fade))
        stem = QPainterPath()
        stem.moveTo(cx - stem_w * 1.6, gy)
        stem.cubicTo(cx - stem_w * 0.6, gy - (gy - top_y) * 0.4, cx - stem_w, top_y + cap_h * 0.4,
                     cx - stem_w * 0.8, top_y)
        stem.lineTo(cx + stem_w * 0.8, top_y)
        stem.cubicTo(cx + stem_w, top_y + cap_h * 0.4, cx + stem_w * 0.6, gy - (gy - top_y) * 0.4,
                     cx + stem_w * 1.6, gy)
        stem.closeSubpath()
        p.setBrush(smoke)
        p.drawPath(stem)
        # stem glow, hottest in the middle
        lg = QLinearGradient(cx - stem_w * 0.6, 0, cx + stem_w * 0.6, 0)
        lg.setColorAt(0, QColor(255, 140, 50, 0))
        lg.setColorAt(0.5, QColor(255, 170, 70, int(190 * fire * fade)))
        lg.setColorAt(1, QColor(255, 140, 50, 0))
        p.setBrush(QBrush(lg))
        p.drawRect(QRectF(cx - stem_w * 0.6, top_y + cap_h * 0.2, stem_w * 1.2, gy - top_y - cap_h * 0.2))
        # cap made of puffs; with the quake they catch fire
        rng = np.random.default_rng(int(e.x * 977) & 0xFFFF)
        puffs = rng.uniform(-1, 1, (16, 3))
        for i, (dx, dy, dr) in enumerate(puffs):
            px_, py_ = cx + dx * cap_w * 0.55, top_y + dy * cap_h * 0.35
            pr = cap_h * (0.45 + 0.2 * dr)
            p.setBrush(smoke if i % 2 else smoke2)
            p.drawEllipse(QPointF(px_, py_), pr * 1.1, pr)
        for i, (dx, dy, dr) in enumerate(puffs[:10]):
            px_, py_ = cx + dx * cap_w * 0.42, top_y + dy * cap_h * 0.25
            pr = cap_h * (0.35 + 0.15 * dr) * (0.8 + 0.4 * fire)
            heat = fire * fade * (0.55 + 0.45 * math.sin(t * 9 + i * 1.7))
            grad = QRadialGradient(QPointF(px_, py_), max(1.0, pr))
            grad.setColorAt(0, QColor(255, 250, 200, int(255 * min(1.0, heat * 1.2))))
            grad.setColorAt(0.45, QColor(255, 170, 60, int(230 * heat)))
            grad.setColorAt(1, QColor(220, 60, 20, 0))
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(px_, py_), pr, pr)
        # condensation ring around the stem
        if t > 1.4:
            k = min(1.0, (t - 1.4) / 1.2)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(230, 220, 210, int(150 * fade * (1 - 0.5 * k))), 5))
            ry = top_y + (gy - top_y) * 0.45
            p.drawEllipse(QPointF(cx, ry), stem_w * (2 + 2.5 * k), stem_w * (0.5 + 0.5 * k))
            p.setPen(Qt.NoPen)

    # --- story mode ---------------------------------------------------------
    def draw_bunker(self, p, gm, t, blk, x0, y, body):
        """Bunkers and the fortress: concrete with a gun slit; the fortress gets battlements and a flag."""
        wd, s = gm.world, gm.world.scale
        half, th = wd.half, wd.th
        alive = t.alive
        conc = body if alive else QColor(58, 58, 58)
        if alive:      # a short, thick gun out of the slit
            a = math.radians(t.angle)
            bt = max(2, round(6 / s))
            for i in range(2, int(wd.barrel * 0.8) + 1):
                bx, by = x0 + i * math.cos(a), y + wd.pivot + i * math.sin(a)
                blk(int(bx) - bt // 2, int(by) - bt // 2, bt, bt, QColor(90, 90, 86))
        for j in range(th):
            f = j / th
            w = half if f < 0.75 else half - max(1, round(half * 0.2))
            col = conc.darker(130) if f < 0.12 else conc.lighter(112) if f > 0.88 else conc
            blk(x0 - w, y + j, 2 * w + 1, 1, col)
        slit = y + int(th * 0.62)
        blk(x0 - half + 3, slit, 2 * half - 5, max(1, round(3 / s)), QColor(20, 18, 16))
        if t.kind == "fortress":
            step = max(2, round(8 / s))
            for bx in range(x0 - half, x0 + half, 2 * step):
                blk(bx, y + th, step, max(1, round(5 / s)), conc.lighter(108))
            if alive:
                pole = max(4, round(22 / s))
                blk(x0 + half - 2, y + th, 1, pole, QColor(60, 50, 40))
                blk(x0 + half - 1 - max(3, round(12 / s)), y + th + pole - max(2, round(7 / s)),
                    max(3, round(12 / s)), max(2, round(7 / s)), QColor(200, 40, 30))

    def draw_story(self, p, gm):
        wd, s, H = gm.world, gm.world.scale, self.height()
        p.setPen(Qt.NoPen)
        # the flag at the end of the field and the depot marker
        for x, col, label in ((gm.exit_x, QColor(255, 194, 74), "EXIT"),
                              (gm.depot_x, QColor(120, 200, 255), "DEPOT")):
            if not x:
                continue
            gx, gy = x * s, H - wd.surface(x) * s
            p.fillRect(QRectF(gx - 1.5, gy - 70, 3, 70), QColor(60, 48, 36))
            wave = 3 * math.sin(self.time * 3 + x)
            p.setBrush(col)
            p.drawPolygon(QPolygonF([QPointF(gx + 1.5, gy - 70), QPointF(gx + 34, gy - 62 + wave),
                                     QPointF(gx + 1.5, gy - 52)]))
            p.setFont(self.badge_font)
            p.setPen(QColor(27, 19, 12))
            p.drawText(QRectF(gx + 2, gy - 68, 26, 14), Qt.AlignCenter, label[:4] if label == "EXIT" else "")
            p.setPen(Qt.NoPen)
            if label == "DEPOT":
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(120, 200, 255, 160), 2, Qt.DashLine))
                p.drawLine(QPointF(gx, gy), QPointF(gx + 90, gy))
                p.setPen(Qt.NoPen)
        for pr in gm.props:
            self.draw_prop(p, gm, pr)
        for it in gm.items:
            if it.alive:
                self.draw_item(p, gm, it)

    def draw_prop(self, p, gm, pr):
        s, H = gm.world.scale, self.height()
        bx, by = pr.x * s, H - pr.y * s
        w, h = pr.w * s, pr.h * s
        p.save()
        p.translate(bx, by)
        if pr.fall >= 0:
            p.rotate(pr.dir * 90 * min(1.0, pr.fall) ** 2)
        if pr.kind == "barrel":
            p.setBrush(QColor(196, 52, 36))
            p.drawRoundedRect(QRectF(-w, -h, 2 * w, h), 2, 2)
            p.fillRect(QRectF(-w, -h * 0.72, 2 * w, 2), QColor(240, 200, 60))
            p.fillRect(QRectF(-w, -h * 0.36, 2 * w, 2), QColor(240, 200, 60))
        elif pr.kind == "truck":
            p.setBrush(QColor(104, 112, 72))
            p.drawRect(QRectF(-w, -h, w * 1.35, h * 0.82))                    # cargo box
            p.setBrush(QColor(84, 92, 58))
            p.drawRect(QRectF(w * 0.4, -h * 0.7, w * 0.6, h * 0.52))         # cab
            p.fillRect(QRectF(w * 0.55, -h * 0.64, w * 0.35, h * 0.2), QColor(170, 205, 230))
            p.setBrush(QColor(36, 34, 32))
            r = h * 0.2
            for wx in (-w * 0.65, -w * 0.15, w * 0.7):
                p.drawEllipse(QPointF(wx, -r), r, r)
        elif pr.kind == "tree":
            p.fillRect(QRectF(-w, -h * 0.35, 2 * w, h * 0.35), QColor(96, 64, 38))
            for k in range(4):        # tiers of a fir, snow on each
                y0 = -h * (0.25 + 0.19 * k)
                half = h * (0.2 - 0.04 * k)
                p.setBrush(QColor(38, 92, 52))
                p.drawPolygon(QPolygonF([QPointF(-half, y0), QPointF(half, y0), QPointF(0, y0 - h * 0.24)]))
                p.setBrush(QColor(240, 245, 250))
                p.drawPolygon(QPolygonF([QPointF(-half * 0.45, y0 - h * 0.13), QPointF(half * 0.45, y0 - h * 0.13),
                                         QPointF(0, y0 - h * 0.24)]))
        elif pr.kind == "mast":
            pen = QPen(QColor(170, 170, 176), 1.6)
            p.setPen(pen)
            p.drawLine(QPointF(-w * 2, 0), QPointF(0, -h))
            p.drawLine(QPointF(w * 2, 0), QPointF(0, -h))
            for k in range(1, 8):
                y = -h * k / 8
                half = w * 2 * (1 - k / 8)
                p.drawLine(QPointF(-half, y), QPointF(half, y))
            p.setPen(Qt.NoPen)
            lit = int(self.time * 2) % 2 == 0
            p.setBrush(QColor(255, 60, 40) if lit else QColor(120, 30, 20))
            p.drawEllipse(QPointF(0, -h), 3.5, 3.5)
        p.restore()

    def draw_item(self, p, gm, it):
        s, H = gm.world.scale, self.height()
        x, y = it.x * s, H - it.y * s
        if it.kind == "mine":
            if gm.hidden_mine(it):
                return
            p.setBrush(QColor(52, 50, 46))
            p.drawChord(QRectF(x - 7, y - 5, 14, 10), 0, 180 * 16)
            p.setBrush(QColor(255, 60, 40) if int(self.time * 3) % 2 else QColor(110, 30, 20))
            p.drawEllipse(QPointF(x, y - 4), 1.8, 1.8)
            return
        bob = 2 * math.sin(self.time * 3 + it.x)
        box = QRectF(x - 8, y - 20 + bob, 16, 16)
        look = {"repair": (QColor(240, 240, 236), QColor(210, 40, 40), "+"),
                "ammo": (QColor(110, 118, 70), QColor(255, 210, 90), "A"),
                "plate": (QColor(150, 156, 164), QColor(40, 44, 50), "P"),
                "chains": (QColor(90, 120, 160), QColor(230, 240, 255), "C"),
                "scrap": (QColor(140, 110, 70), QColor(255, 194, 74), "$")}[it.kind]
        p.setPen(QPen(QColor(0, 0, 0, 120), 1))
        p.setBrush(look[0])
        p.drawRoundedRect(box, 3, 3)
        p.setPen(look[1])
        p.setFont(self.badge_font)
        p.drawText(box, Qt.AlignCenter, look[2])
        p.setPen(Qt.NoPen)

    def draw_offscreen(self, p, gm, cam):
        """Arrows on the screen edge towards enemies in the fight you can't see."""
        s, H, W = gm.world.scale, self.height(), self.width()
        p.setFont(self.badge_font)
        for o in gm.engaged:
            x = o.x * s - cam
            if not o.alive or 0 <= x <= W:
                continue
            right = x > W
            ex = W - 14 if right else 14
            ey = min(H - 30, max(30, H - (o.y + gm.world.th) * s))
            d = 1 if right else -1
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 194, 74, 230) if o is gm.active else QColor(243, 231, 211, 200))
            p.drawPolygon(QPolygonF([QPointF(ex + 8 * d, ey), QPointF(ex - 4 * d, ey - 8), QPointF(ex - 4 * d, ey + 8)]))
            p.setPen(QColor(243, 231, 211))
            p.drawText(QRectF(ex - 60 if right else ex + 2, ey + 8, 58, 14),
                       (Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignVCenter, o.name)
