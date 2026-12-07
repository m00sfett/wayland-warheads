"""Wayland layer-shell overlay (KDE layer-shell-qt via QML) that renders the game."""
import math
import os
import sys
from pathlib import Path

import numpy as np

# must be set before QGuiApplication exists: every window becomes a layer surface
os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen  # noqa: E402
from PySide6.QtQml import QmlElement, QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickPaintedItem  # noqa: E402

from . import game as g  # noqa: E402

SCALE = 2  # logical pixels per game pixel -> retro look, not too chunky
QML_IMPORT_NAME = "Warheads"
QML_IMPORT_MAJOR_VERSION = 1
OPTIONS = {"demo": False, "hard": False}

GRASS, GRASS2 = 0xFF4E9A2E, 0xFF3C7A22
DIRT, DIRT2, DEEP = 0xFF8A5A2B, 0xFF74481F, 0xFF5A3518
FIRE = [0xFFFFFFFF, 0xFFFFF080, 0xFFFFC040, 0xFFFF7020, 0xFFC02010]


class Ctl:
    left = right = up = down = fast = drive_left = drive_right = False


KEYMAP = {Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down",
          Qt.Key_A: "drive_left", Qt.Key_D: "drive_right", Qt.Key_Shift: "fast"}


def render_terrain(heights):
    w = len(heights)
    hts = np.asarray(heights).astype(int)[None, :]
    rows = np.arange(g.H)[:, None]
    depth = hts - 1 - (g.H - 1 - rows)          # 0 = surface pixel, <0 = air
    checker = ((np.arange(w)[None, :] + rows) & 1).astype(bool)
    img = np.zeros((g.H, w), np.uint32)
    img[depth >= 0] = DIRT
    img[(depth >= 0) & checker & (depth % 4 < 2)] = DIRT2
    img[(depth > 16) & checker] = DEEP
    img[(depth >= 0) & (depth < 2)] = GRASS
    img[(depth == 2) & checker] = GRASS2
    return QImage(img.tobytes(), w, g.H, 4 * w, QImage.Format_ARGB32).copy()


@QmlElement
class GameView(QQuickPaintedItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFlag(QQuickPaintedItem.ItemAcceptsInputMethod, False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFillColor(Qt.transparent)
        self.game = None
        self.ctl = Ctl()
        self.terrain_img = None
        self.terrain_ver = -1
        self.font = QFont("Monospace")
        self.font.setPixelSize(10)
        self.font.setStyleStrategy(QFont.NoAntialias)
        self.clock = QElapsedTimer()
        self.acc = 0.0
        self.blink = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.clock.start()

    # --- input -------------------------------------------------------
    def mousePressEvent(self, e):
        self.forceActiveFocus()

    def keyPressEvent(self, e):
        k = e.key()
        if k in KEYMAP:
            if not e.isAutoRepeat():
                setattr(self.ctl, KEYMAP[k], True)
        elif k in (Qt.Key_Escape, Qt.Key_Q):
            QGuiApplication.quit()
        elif self.game is None:
            return
        elif k == Qt.Key_Space and not e.isAutoRepeat():
            if not self.game.active.cpu:
                self.game.fire()
        elif Qt.Key_1 <= k <= Qt.Key_3:
            self.game.select_weapon(k - Qt.Key_1)
        elif k == Qt.Key_N:
            self.game.new_round()
        self.ctl.fast = bool(e.modifiers() & Qt.ShiftModifier)

    def keyReleaseEvent(self, e):
        if e.key() in KEYMAP and not e.isAutoRepeat():
            setattr(self.ctl, KEYMAP[e.key()], False)
        self.ctl.fast = bool(e.modifiers() & Qt.ShiftModifier)

    # --- loop --------------------------------------------------------
    def tick(self):
        elapsed = min(0.1, self.clock.restart() / 1000)
        if self.game is None:
            if self.width() < 100:
                return
            self.game = g.Game(int(self.width()) // SCALE, demo=OPTIONS["demo"], hard=OPTIONS["hard"])
        self.acc += elapsed
        self.blink += elapsed
        while self.acc >= g.DT:
            self.game.update(g.DT, self.ctl)
            self.acc -= g.DT
        self.update()

    # --- drawing -----------------------------------------------------
    def paint(self, painter):
        gm = self.game
        if gm is None:
            return
        if gm.terrain_version != self.terrain_ver:
            self.terrain_img = render_terrain(gm.heights)
            self.terrain_ver = gm.terrain_version
        frame = QImage(gm.w, g.H, QImage.Format_ARGB32_Premultiplied)
        frame.fill(Qt.transparent)
        p = QPainter(frame)
        p.drawImage(0, 0, self.terrain_img)
        self.draw_world(p, gm)
        self.draw_hud(p, gm)
        p.end()
        painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
        painter.drawImage(QRectF(0, 0, gm.w * SCALE, g.H * SCALE), frame)

    @staticmethod
    def sy(y):
        return g.H - 1 - int(round(y))

    def px(self, p, x, y, color):
        p.fillRect(int(x), self.sy(y), 1, 1, QColor.fromRgba(color))

    def draw_world(self, p, gm):
        for t in gm.tanks:
            self.draw_tank(p, gm, t)
        for pr in gm.projectiles:
            for i, (tx, ty) in enumerate(pr.trail[::2]):
                if ty < g.H:
                    self.px(p, tx, ty, 0x50FFFFFF if i % 2 else 0x90FFE080)
            if pr.y < g.H:
                p.fillRect(int(pr.x) - 1, self.sy(pr.y) - 1, 2, 2, QColor(255, 255, 255))
            else:  # off the top: blinking marker
                if int(self.blink * 8) % 2:
                    p.fillRect(int(pr.x) - 1, 0, 3, 2, QColor(255, 220, 64))
        for e in gm.explosions:
            k = e.t / e.dur
            r = e.r * (0.4 + 0.6 * math.sin(min(1, k * 1.6) * math.pi / 2))
            col = QColor.fromRgba(FIRE[min(len(FIRE) - 1, int(k * len(FIRE)))])
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QRectF(e.x - r, self.sy(e.y) - r, 2 * r, 2 * r))
            if k < 0.3:
                p.setBrush(QColor(255, 255, 255))
                p.drawEllipse(QRectF(e.x - r / 2, self.sy(e.y) - r / 2, r, r))
        for q in gm.particles:
            if q.text:
                self.text(p, int(q.x) - 6, self.sy(q.y), q.text, 0xFFFFFFFF)
            else:
                self.px(p, q.x, q.y, q.color)

    def draw_tank(self, p, gm, t):
        x, y = int(round(t.x)), t.y
        body = QColor.fromRgba(t.color if t.alive else 0xFF404040)
        dark, light = body.darker(170), body.lighter(130)
        b = self.sy(y)
        if t.alive:  # 2 px thick barrel, drawn first so the turret overlaps its root
            a = math.radians(t.angle)
            for i in range(2, g.BARREL + 1):
                bx, by = x + i * math.cos(a), y + g.PIVOT + i * math.sin(a)
                self.px(p, bx, by, 0xFFD8D8D8)
                self.px(p, bx, by - 1, 0xFF9A9A9A)
        p.fillRect(x - 6, b, 13, 1, QColor(75, 75, 75))              # track bottom
        for wx in range(x - 6, x + 7, 3):
            p.fillRect(wx, b - 1, 2, 1, QColor(140, 140, 140))       # wheels
        p.fillRect(x - 7, b - 2, 15, 1, QColor(45, 45, 45))          # track top
        p.fillRect(x - 7, b - 3, 15, 1, dark)                        # hull
        p.fillRect(x - 6, b - 4, 13, 1, body)
        p.fillRect(x - 5, b - 5, 11, 1, light)
        p.fillRect(x - 3, b - 6, 7, 1, body)                         # turret
        p.fillRect(x - 2, b - 7, 5, 1, light)
        if not t.alive:
            if int(self.blink * 6 + x) % 3 == 0:
                self.px(p, x, y + g.TANK_H + (self.blink * 3 % 5), 0xA0808080)  # smoke
            return
        hp_y = b - int(g.PIVOT + g.BARREL) - 3  # above the barrel even when it points straight up
        p.fillRect(x - 7, hp_y, 15, 2, QColor(0, 0, 0, 160))
        p.fillRect(x - 7, hp_y, max(1, int(15 * t.hp / 100)), 2,
                   QColor(80, 220, 80) if t.hp > 50 else QColor(240, 200, 40) if t.hp > 25 else QColor(240, 60, 60))
        if t is gm.active and gm.state == "aim" and int(self.blink * 3) % 2:
            p.fillRect(x, hp_y - 6, 1, 3, QColor(255, 255, 255))     # turn marker
            p.fillRect(x - 1, hp_y - 4, 3, 1, QColor(255, 255, 255))
            p.fillRect(x - 2, hp_y - 5, 5, 1, QColor(255, 255, 255))

    def text(self, p, x, y, s, color=0xFFFFFFFF):
        p.setFont(self.font)
        p.setPen(QColor(0, 0, 0, 200))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.drawText(x + dx, y + dy, s)
        p.setPen(QColor.fromRgba(color))
        p.drawText(x, y, s)

    def draw_hud(self, p, gm):
        me, cpu = gm.tanks
        t = gm.active
        w = g.WEAPONS[t.weapon]
        ammo = "" if t.ammo[t.weapon] < 0 else f" x{t.ammo[t.weapon]}"
        self.text(p, 3, 10, f"{me.name} {int(me.hp):3d}%", me.color)
        self.text(p, gm.w - 70, 10, f"{cpu.name} {int(cpu.hp):3d}%", cpu.color)
        info = f"{t.name}: ANGLE {int(round(t.angle)):3d}  POWER {int(round(t.power)):3d}  " \
               f"[{t.weapon + 1}] {w.name.upper()}{ammo}  FUEL {int(t.fuel):2d}"
        self.text(p, 3, 21, info, 0xFFE0E0E0)
        arrows = ">" * min(5, int(abs(gm.wind) / 5) + 1) if gm.wind > 0 else "<" * min(5, int(abs(gm.wind) / 5) + 1)
        mid = gm.w // 2
        self.text(p, mid - 36, 10, f"WIND {arrows} {abs(gm.wind):4.1f}", 0xFF9AD0FF)
        self.text(p, mid - 12, 21, f"{gm.score[0]} : {gm.score[1]}", 0xFFFFFFFF)
        if t.cpu and gm.state == "aim" and gm.timer > 0:
            self.text(p, mid - 40, 32, "CPU THINKING ...", 0xFFFFD060)
        if gm.message:
            self.text(p, mid - len(gm.message) * 3, 46, gm.message, 0xFFFFE040)
            self.text(p, mid - 55, 58, "N = new round now", 0xFFC0C0C0)

def main(argv=None):
    argv = sys.argv if argv is None else argv
    OPTIONS["demo"] = "--demo" in argv
    OPTIONS["hard"] = "--hard" in argv
    app = QGuiApplication(argv)
    app.setApplicationName("wayland-warheads")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("stripHeight", g.H * SCALE)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("main.qml"))))
    if not engine.rootObjects():
        print("Could not load QML (is layer-shell-qt installed?)", file=sys.stderr)
        return 1
    win = engine.rootObjects()[0]
    screens = QGuiApplication.screens()
    wanted = argv[argv.index("--screen") + 1] if "--screen" in argv[:-1] else None
    by_name = [s for s in screens if s.name() == wanted]
    if wanted and not by_name:
        print(f"Unknown screen {wanted!r}, available: {[s.name() for s in screens]}", file=sys.stderr)
    # default: the biggest screen, Qt's "primary" is often the small side monitor
    scr = by_name[0] if by_name else max(screens, key=lambda s: s.size().width() * s.size().height())
    win.setScreen(scr)
    win.setWidth(scr.size().width())
    win.show()
    win.requestActivate()
    win.findChild(GameView, "view").forceActiveFocus()
    return app.exec()
