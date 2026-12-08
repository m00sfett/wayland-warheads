"""Wayland layer-shell overlay (KDE layer-shell-qt via QML) that renders the game."""
import json
import math
import os
import signal
import sys
from pathlib import Path

import numpy as np

# must be set before QGuiApplication exists: every window becomes a layer surface
os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

from PySide6.QtCore import (ClassInfo, Property, QElapsedTimer, QObject, QPointF, QRect,  # noqa: E402
                            QRectF, Qt, QTimer, QUrl, Signal, Slot)
from PySide6.QtDBus import QDBusConnection, QDBusInterface  # noqa: E402
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QImage, QKeySequence,
                           QLinearGradient,  # noqa: E402
                           QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QRegion)
from PySide6.QtQml import QmlElement, QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickPaintedItem  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from . import game as g  # noqa: E402
from . import sfx  # noqa: E402

QML_IMPORT_NAME = "Warheads"
QML_IMPORT_MAJOR_VERSION = 1
ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "wayland-warheads" / "settings.json"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "wayland-warheads"
OPTIONS = {"demo": False, "screen": ""}
HUD_H = 52
UI_FONT = "Fira Sans Condensed"

# terrain palette: two shades per material for a light checker dither
PALETTE = np.array([0x00000000, 0x00000000,          # air
                    0xFF8A5A2B, 0xFF7A4D22,          # dirt
                    0xFF4E9A2E, 0xFF3F8325,          # grass
                    0xFF5E3A1C, 0xFF52321A,          # deep dirt
                    0xFF2A2420, 0xFF1E1A17,          # scorched
                    0xFFF4F7FB, 0xFFE6EDF5,          # snow
                    0xFFC8D2DD, 0xFFBAC5D1,          # snow packed by tracks
                    0xFFA8927E, 0xFF9B8470],         # snow with earth on it
                   np.uint32)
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
FIRE_SFX = ("fire_mini", "fire_shell", "fire_triple", "fire_heavy", "fire_quake", "fire_laser", "fire_quake",
            "fire_nuke", "shield")
BOOM_SFX = ("boom_mini", "boom_m", "boom_s", "boom_l", "boom_m", "boom_mini", "boom_m", "boom_l", "boom_mini")
FLY = ("fly_mini", "fly_shell", "fly_triple", "fly_heavy", "fly_quake", "fly_mini", "fly_quake", "fly_nuke",
       "fly_mini")
WEAPON_SHORT = ("Mini", "Shell", "Triple", "Bertha", "Quake", "Laser", "Quake L", "Nuke", "Intercept")
def wind_range(lo, hi):
    """Possible wind next turn cycle, in the HUD's 0-10 scale with arrows for the direction."""
    a, b = (f"{abs(w) / g.S_WIND * 10:.1f}" for w in (lo, hi))
    if lo >= 0:
        return f"next {a}–{b} →"
    if hi <= 0:
        return f"next ← {b}–{a}"
    return f"next ←{a} … {b}→"


KIND_LABELS = {"human": "Human", "rookie": "Rookie", "normal": "Normal", "hard": "Hard", "veteran": "Veteran",
               "ace": "Ace", "off": "Off"}
LABELS = {
          "terrain": {"flat": "Flat", "hills": "Hills", "mountains": "Mountains", "insane": "Insane"},
          "pixel": {1: "Fine", 2: "Retro", 3: "Chunky"},
          "unlock": {"rounds": "By rounds", "wins": "By wins", "all": "All open"},
          "edges": {"vanish": "Vanish", "bounce": "Bounce", "wrap": "Wrap"},
          "ghost": {True: "On", False: "Off"},
          "effects": {"full": "Full", "reduced": "Reduced"},
          "teams": {"off": "Off", "sides": "Sides", "random": "Mixed"},
          "snow": {"off": "Off", "light": "Light", "medium": "Medium", "heavy": "Heavy"}}
MENU = (("players", "Players"), ("teams", "Teams"), ("terrain", "Terrain"), ("pixel", "Pixels"),
        ("unlock", "Unlocks"), ("edges", "Side walls"), ("ghost", "Ghost trail"), ("effects", "Effects"),
        ("snow", "Snow"), ("volume", "Volume"),
        ("controls", "Controls"), ("new", "New match"), ("quit", "Quit game"))
HOLD = {"aim_left": "left", "aim_right": "right", "power_up": "up", "power_down": "down",
        **{f"p{n}_{d}": f"p{n}_{d}" for n in range(1, g.MAX_PLAYERS + 1) for d in ("left", "right")}}
# key-held actions -> Controls


MENU_KEYS = {Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space,
             Qt.Key_Backspace, Qt.Key_Delete}


def key_name(code):
    names = {Qt.Key_Return: "Enter", Qt.Key_Enter: "Keypad Enter", Qt.Key_Backtab: "Shift+Tab",
             Qt.Key_Space: "Space"}
    if code in names:
        return names[code]
    return QKeySequence(code).toString(QKeySequence.PortableText) or f"0x{code:x}"
NEXT_ROUND = ("terrain", "pixel")
TEAM_COLORS = {"A": QColor(120, 190, 255), "B": QColor(255, 140, 110)}
FLAKE = QColor(236, 244, 255, 235)
HULL_SNOW = QColor(244, 247, 251)
FF_SPEED = 6
FF_THINK = 3      # fast-forward: CPU search steps per frame, so turns speed up without long frames


def load_settings():
    try:
        return g.clean_settings(json.loads(CONFIG.read_text()))
    except (OSError, ValueError, RecursionError):
        return dict(g.DEFAULTS)


def save_settings(s):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, indent=1))
        tmp.replace(CONFIG)
    except OSError as e:
        print(f"Could not save settings: {e}", file=sys.stderr)


class Sound:
    POOL = {"boom_s": 3, "boom_m": 3, "boom_l": 2, "thud": 2, "click": 2, "fire_shell": 2}

    def __init__(self, settings):
        self.settings = settings
        self.fx = {}
        self.turn = {}
        try:
            from PySide6.QtMultimedia import QSoundEffect
            paths = sfx.build(CACHE / "sfx")
        except Exception as e:   # no audio stack: play silently
            print(f"Sound disabled: {e}", file=sys.stderr)
            return
        for name, path in paths.items():
            pool = []
            for _ in range(self.POOL.get(name, 1)):
                fx = QSoundEffect()
                fx.setSource(QUrl.fromLocalFile(str(path)))
                if name == "engine" or name.startswith("fly_"):
                    fx.setLoopCount(QSoundEffect.Loop.Infinite.value)
                pool.append(fx)
            self.fx[name] = pool
            self.turn[name] = 0

    def volume(self):
        return 0.0 if self.settings["mute"] else self.settings["volume"] / 100

    def play(self, name, gain=1.0):
        pool = self.fx.get(name)
        if not pool or self.volume() == 0:
            return
        fx = pool[self.turn[name] % len(pool)]
        self.turn[name] += 1
        fx.setVolume(self.volume() * gain)
        fx.play()

    def loop(self, name, on, gain=1.0):
        pool = self.fx.get(name)
        if not pool:
            return
        fx = pool[0]
        if on and self.volume() > 0:
            fx.setVolume(self.volume() * gain)
            if not fx.isPlaying():
                fx.play()
        elif fx.isPlaying():
            fx.stop()

    def stop_all(self):
        for pool in self.fx.values():
            for fx in pool:
                fx.stop()


KWIN_SCRIPT = """
// Reports to Wayland Warheads whether a window touches the bottom panel on its screen
// (Plasma un-floats the panel then) and how far the floating panel is inset.
var screenName = %(screen)s, ownPid = %(pid)d, last = null;
function out() { return workspace.screens.filter(function (s) { return s.name == screenName; })[0]; }
function onDesk(w) {
    if (w.onAllDesktops) return true;
    var cur = workspace.currentDesktop;
    return w.desktops.some(function (d) { return d.id == cur.id; });
}
function update() {
    var o = out();
    if (!o) return;
    var area = workspace.clientArea(KWin.MaximizeArea, o, workspace.currentDesktop);
    var bottom = area.y + area.height, excl = o.geometry.y + o.geometry.height - bottom;
    var touching = false, margin = 0;
    workspace.windowList().forEach(function (w) {
        if (w.output != o || w.pid == ownPid) return;   // our own full-screen overlay
        var gm = w.frameGeometry;
        if (w.dock && gm.y + gm.height >= o.geometry.y + o.geometry.height - 1)
            margin = Math.max(margin, Math.round((gm.height - excl) / 2));
        if (!w.normalWindow || w.minimized || !onDesk(w)) return;
        if (gm.y + gm.height >= bottom - 1 && gm.x < area.x + area.width && gm.x + gm.width > area.x)
            touching = true;
    });
    var key = touching + ":" + margin;
    if (key === last) return;
    last = key;
    callDBus("io.github.m00sfett.WaylandWarheads", "/", "io.github.m00sfett.WaylandWarheads",
             "panel", touching, margin);
}
function watch(w) {
    ["frameGeometryChanged", "minimizedChanged", "desktopsChanged", "outputChanged", "maximizedChanged"]
        .forEach(function (s) { if (w[s]) w[s].connect(update); });
}
workspace.windowList().forEach(watch);
workspace.windowAdded.connect(function (w) { watch(w); update(); });
workspace.windowRemoved.connect(update);
workspace.currentDesktopChanged.connect(update);
update();
"""


@ClassInfo({"D-Bus Interface": "io.github.m00sfett.WaylandWarheads"})
class PanelTracker(QObject):
    """Follows Plasma's floating panel: lifts the game by the panel's inset while it floats."""
    SERVICE = "io.github.m00sfett.WaylandWarheads"
    PLUGIN = "wayland-warheads-panel"
    changed = Signal()

    def __init__(self, screen_name, parent=None):
        super().__init__(parent)
        self.offset = 0
        self.loaded = False
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected() or not bus.registerService(self.SERVICE):
            return
        bus.registerObject("/", self, QDBusConnection.ExportAllSlots)
        scripting = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
        if not scripting.isValid():
            return       # not KWin: no floating panels to follow
        scripting.call("unloadScript", self.PLUGIN)      # leftover from a crash
        path = CACHE / "panel-tracker.js"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(KWIN_SCRIPT % {"screen": json.dumps(screen_name), "pid": os.getpid()})
        except OSError:
            return
        reply = scripting.call("loadScript", str(path), self.PLUGIN)
        args = reply.arguments()
        if not args or not isinstance(args[0], int) or args[0] < 0:
            return
        QDBusInterface("org.kde.KWin", f"/Scripting/Script{args[0]}", "org.kde.kwin.Script", bus).call("run")
        self.loaded = True

    @Slot(bool, int)
    def panel(self, touching, margin):
        off = 0 if touching else max(0, min(40, int(margin)))
        if off != self.offset:
            self.offset = off
            self.changed.emit()

    def stop(self):
        if self.loaded:
            QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting",
                           QDBusConnection.sessionBus()).call("unloadScript", self.PLUGIN)
            self.loaded = False


@QmlElement
class TerrainView(QQuickPaintedItem):
    """The terrain bitmap; repainted only when the terrain changes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFillColor(Qt.transparent)
        self.world = None
        self.version = -1
        self.buf = None
        self.img = None

    def sync(self, world):
        if world is not self.world:
            self.world, self.version = world, -1
            self.buf = np.zeros((world.h, world.w), np.uint32)
            self.img = QImage(self.buf.data, world.w, world.h, 4 * world.w, QImage.Format_ARGB32)
            self.chk = (np.arange(world.h, dtype=np.uint8)[:, None]
                        ^ np.arange(world.w, dtype=np.uint8)[None, :]) & 1
            world.dirty = (0, world.w)
        if world.version != self.version:
            x0, x1 = world.dirty or (0, world.w)
            world.dirty = None
            mat = world.mat[::-1, x0:x1]
            self.buf[:, x0:x1] = PALETTE[mat * 2 + self.chk[:, x0:x1]]
            self.version = world.version
            self.update()

    def paint(self, painter):
        wd = self.world
        if wd is None:
            return
        s = wd.scale
        painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
        painter.drawImage(QRectF(0, self.height() - wd.h * s, wd.w * s, wd.h * s), self.img)


@QmlElement
class GameView(QQuickPaintedItem):
    hudChanged = Signal()
    settingsChanged = Signal()
    menuChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFlag(QQuickPaintedItem.ItemAcceptsInputMethod, False)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFillColor(Qt.transparent)
        self.game = None
        self.terrain = None
        self.ctl = g.Controls()
        self._settings = load_settings()
        self.sound = Sound(self._settings)
        self.tracker = None
        self._hud = {}
        self._menu_open = False
        self._menu_row = 0
        self._minimized = False
        self._ask_quit = False
        self.can_minimize = False   # only with a tray icon to bring it back
        self._page, self._ctrl_row, self._capturing, self._key_note = "main", 0, "", ""
        self._player_row, self._renaming, self._name_buf = 0, -1, ""
        self._hud_slot = 1        # whose stats the left of the HUD shows
        self._rebuild_keys()
        self.mask_key = None
        self.tops, self.tops_ver = None, None
        self.frame = 0
        self.font = QFont(UI_FONT)
        self.badge_font = QFont(UI_FONT)
        self.badge_font.setPixelSize(10)
        self.badge_font.setBold(True)
        self.font.setPixelSize(15)
        self.font.setWeight(QFont.DemiBold)
        self.clock = QElapsedTimer()
        self.acc = 0.0
        self.ff = False          # fast-forward, only while no human is left alive
        self.time = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.clock.start()

    # --- QML properties ----------------------------------------------
    def _get_hud(self):
        return self._hud
    hud = Property("QVariantMap", _get_hud, notify=hudChanged)

    def _get_settings(self):
        return self._settings
    settings = Property("QVariantMap", _get_settings, notify=settingsChanged)

    def _get_menu_open(self):
        return self._menu_open
    menuOpen = Property(bool, _get_menu_open, notify=menuChanged)

    def _get_can_minimize(self):
        return self.can_minimize
    canMinimize = Property(bool, _get_can_minimize, notify=menuChanged)

    def _get_menu_row(self):
        return self._menu_row
    menuRow = Property(int, _get_menu_row, notify=menuChanged)

    def _get_menu_model(self):
        rows = []
        for key, label in MENU:
            choices = [{"value": v, "text": LABELS[key][v]} for v in g.CHOICES.get(key, [])] \
                if key in LABELS else []
            rows.append({"key": key, "label": label, "choices": choices,
                         "nextRound": key in NEXT_ROUND or key == "teams",
                         "pendingText": "next match" if key == "teams" else "next round"})
        return rows
    menuModel = Property("QVariantList", _get_menu_model, constant=True)

    def _get_menu_page(self):
        return self._page
    menuPage = Property(str, _get_menu_page, notify=menuChanged)

    def _get_ctrl_row(self):
        return self._ctrl_row
    controlsRow = Property(int, _get_ctrl_row, notify=menuChanged)

    def _get_capturing(self):
        return self._capturing
    capturing = Property(str, _get_capturing, notify=menuChanged)

    def _get_key_note(self):
        return self._key_note
    keyNote = Property(str, _get_key_note, notify=menuChanged)

    def _get_controls(self):
        keys = self._settings["keys"]
        return [{"action": a, "label": label, "keys": [{"code": k, "name": key_name(k)} for k in keys[a]]}
                for a, label in g.KEY_ACTIONS]
    controlsModel = Property("QVariantList", _get_controls, notify=settingsChanged)

    def _get_players(self):
        ps = self._settings["players"]
        on = sum(p["kind"] != "off" for p in ps)
        rows = []
        for i, p in enumerate(ps):
            name = self._name_buf if i == self._renaming else p["name"]
            rows.append({"slot": i + 1, "name": name, "kind": p["kind"], "team": p["team"],
                         "teams": self._settings["teams"] != "off",
                         "color": QColor.fromRgba(g.COLORS[i]),
                         "keys": " ".join(key_name(k) for k in self._settings["keys"][f"p{i + 1}_left"][:1]
                                          + self._settings["keys"][f"p{i + 1}_right"][:1]),
                         "kinds": [{"value": k, "text": KIND_LABELS[k],
                                    "disabled": k == "off" and p["kind"] != "off" and on <= 2}
                                   for k in g.KINDS]})
        return rows
    playersModel = Property("QVariantList", _get_players, notify=menuChanged)

    def _get_player_row(self):
        return self._player_row
    playersRow = Property(int, _get_player_row, notify=menuChanged)

    def _get_renaming(self):
        return self._renaming
    renaming = Property(int, _get_renaming, notify=menuChanged)

    def _get_players_pending(self):
        if self.game is None or self.game.demo:
            return False
        return self.game.pending_setup(self._settings["players"], self._settings["teams"])
    playersPending = Property(bool, _get_players_pending, notify=menuChanged)

    @Slot()
    def openPlayers(self):
        self._page, self._player_row, self._renaming = "players", 0, -1
        self.sound.play("click", 0.6)
        self.menuChanged.emit()

    @Slot()
    def closePage(self):
        self._finish_rename(False)
        self._page, self._capturing, self._key_note = "main", "", ""
        self.menuChanged.emit()

    @Slot(int)
    def setPlayersRow(self, i):
        self._player_row = max(0, min(g.MAX_PLAYERS + 1, i))   # slots, new match, back
        self.menuChanged.emit()

    @Slot(int, str)
    def setPlayerKind(self, i, kind):
        ps = [dict(p) for p in self._settings["players"]]
        if not 0 <= i < len(ps) or kind not in g.KINDS:
            return
        if kind == "off" and ps[i]["kind"] != "off" and sum(p["kind"] != "off" for p in ps) <= 2:
            return                # two tanks at least
        ps[i]["kind"] = kind
        self.setOption("players", ps)
        self.menuChanged.emit()

    @Slot(int)
    def toggleTeam(self, i):
        ps = [dict(p) for p in self._settings["players"]]
        if 0 <= i < len(ps):
            ps[i]["team"] = "B" if ps[i]["team"] == "A" else "A"
            self.setOption("players", ps)
            self.menuChanged.emit()

    def _get_ask_quit(self):
        return self._ask_quit
    askQuit = Property(bool, _get_ask_quit, notify=menuChanged)

    @Slot()
    def requestQuit(self):
        """Q and the menu ask first: quitting by accident throws the match away."""
        self._finish_rename(True)
        self._ask_quit = True
        self.ctl.reset()
        for n in set(FLY):
            self.sound.loop(n, False)
        self.sound.loop("engine", False)
        self.sound.play("click", 0.6)
        self.menuChanged.emit()
        self.forceActiveFocus()

    @Slot()
    def cancelQuit(self):
        self._ask_quit = False
        self.menuChanged.emit()
        self.forceActiveFocus()

    @Slot(int)
    def startRename(self, i):
        self._finish_rename(True)
        self._renaming, self._name_buf = i, self._settings["players"][i]["name"]
        self.menuChanged.emit()
        self.forceActiveFocus()

    def _finish_rename(self, keep):
        i = self._renaming
        if i < 0:
            return
        self._renaming = -1
        if keep:
            ps = [dict(p) for p in self._settings["players"]]
            ps[i]["name"] = self._name_buf
            self.setOption("players", ps)
        self.menuChanged.emit()

    def _rename_key(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self._finish_rename(True)
        elif k == Qt.Key_Escape:
            self._finish_rename(False)
        elif k == Qt.Key_Backspace:
            self._name_buf = self._name_buf[:-1]
        elif e.text() and e.text().isprintable() and len(self._name_buf) < g.NAME_LEN:
            self._name_buf += e.text()
        self.menuChanged.emit()

    def _rebuild_keys(self):
        self.key_map = {k: a for a, ks in self._settings["keys"].items() for k in ks}

    @Slot()
    def toggleMenu(self):
        self._finish_rename(True)
        self._menu_open = not self._menu_open
        self._page, self._capturing, self._key_note = "main", "", ""
        self.ctl.reset()
        for n in set(FLY):
            self.sound.loop(n, False)
        self.sound.loop("engine", False)
        self.sound.play("click", 0.6)
        self.menuChanged.emit()
        self.forceActiveFocus()

    @Slot(int)
    def setMenuRow(self, i):
        self._menu_row = max(0, min(len(MENU) - 1, i))
        self.menuChanged.emit()

    @Slot(int)
    def setControlsRow(self, i):
        self._ctrl_row = max(0, min(len(g.KEY_ACTIONS) + 1, i))   # actions, reset, back
        self.menuChanged.emit()

    @Slot()
    def openControls(self):
        self._page, self._ctrl_row, self._capturing, self._key_note = "controls", 0, "", ""
        self.sound.play("click", 0.6)
        self.menuChanged.emit()

    @Slot()
    def closeControls(self):
        self.closePage()

    @Slot(str)
    def startCapture(self, action):
        self._capturing, self._key_note = action, ""
        self.menuChanged.emit()
        self.forceActiveFocus()

    @Slot(str, int)
    def removeKey(self, action, code):
        keys = {a: [k for k in ks if not (a == action and k == code)] for a, ks in self._settings["keys"].items()}
        self.setOption("keys", keys)

    @Slot()
    def resetKeys(self):
        self.setOption("keys", g.DEFAULT_KEYS)

    def _capture(self, k):
        if k in g.MODIFIER_KEYS or not 0 < k < g.KEY_LIMIT:
            return                        # wait for a real key (Key_unknown is 0x01FFFFFF)
        if k == Qt.Key_Escape:
            self._capturing = ""
        elif k in g.RESERVED_KEYS:
            self._key_note = f"1–{len(g.WEAPONS)} are the weapon keys and can't be bound"
        else:
            taken = self.key_map.get(k)
            self.setOption("keys", g.bind_key(self._settings["keys"], self._capturing, k))
            label = dict(g.KEY_ACTIONS)
            self._key_note = (f"{key_name(k)} moved from {label[taken]}" if taken and taken != self._capturing
                              else "")
            self._capturing = ""
        self.menuChanged.emit()

    @Slot(str, "QVariant")
    def setOption(self, key, value):
        if key == "volume" and isinstance(value, (int, float)):
            value = int(round(value))
        new = g.clean_settings({**self._settings, key: value})
        if new == self._settings:
            return
        self._settings.update(new)
        self._rebuild_keys()
        if self.game is not None:
            self.game.opts.update(new)
            self.game.world.edges = new["edges"]
        save_settings(self._settings)
        self.sound.play("click", 0.6)
        self.settingsChanged.emit()

    @Slot()
    def newMatch(self):
        if self.game is not None:
            self.game.new_match()
        if self._menu_open:
            self.toggleMenu()

    @Slot(int)
    def selectWeapon(self, i):
        if self.game is not None and not self._menu_open:
            self.game.select_weapon(i)
            self.forceActiveFocus()

    @Slot()
    def quit(self):
        QGuiApplication.quit()

    @Slot(bool)
    def setMinimized(self, on):
        """Hide the overlay (the game pauses) or bring it back; the tray icon toggles it."""
        if on == self._minimized or (on and not self.can_minimize):
            return
        self._minimized = on
        self.ctl.reset()
        for n in set(FLY):
            self.sound.loop(n, False)
        self.sound.loop("engine", False)
        w = self.window()
        w.setVisible(not on)
        if not on:
            w.requestActivate()
            self.forceActiveFocus()

    def _activate_row(self):
        key = MENU[self._menu_row][0]
        if key == "new":
            self.newMatch()
        elif key == "quit":
            self.requestQuit()
        elif key == "controls":
            self.openControls()
        elif key == "players":
            self.openPlayers()

    def _step_option(self, d):
        key = MENU[self._menu_row][0]
        if key == "volume":
            self.setOption(key, self._settings["volume"] + 10 * d)
        elif key in g.CHOICES:
            ch = g.CHOICES[key]
            i = ch.index(self._settings[key])
            self.setOption(key, ch[max(0, min(len(ch) - 1, i + d))])

    # --- input -------------------------------------------------------
    def mousePressEvent(self, e):
        self.forceActiveFocus()
        if self._ask_quit:
            self.cancelQuit()
        elif self._menu_open:
            self.toggleMenu()     # a click on the battlefield closes the menu

    def focusOutEvent(self, e):
        self.ctl.reset()          # key releases get lost while another window has focus
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        k = e.key()
        self.ctl.fast = bool(e.modifiers() & Qt.ShiftModifier)
        if self._capturing:
            if not e.isAutoRepeat():
                self._capture(k)
            return
        if self._renaming >= 0:
            self._rename_key(e)
            return
        rep = e.isAutoRepeat()
        if self._ask_quit:
            if rep:
                return
            if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Y) or self.key_map.get(k) == "quit":
                self.quit()
            else:                       # Esc, N or anything else: keep playing
                self.cancelQuit()
            return
        if self._menu_open and k in MENU_KEYS:
            self._menu_key(k, rep)      # navigation wins over whatever these keys are bound to
            return
        action = self.key_map.get(k)
        if k == Qt.Key_Escape or action == "menu":
            if rep:
                return
            if self._menu_open and self._page != "main" and k == Qt.Key_Escape:
                self.closePage()
            else:
                self.toggleMenu()
            return
        if action == "mute" and not rep:
            self.setOption("mute", not self._settings["mute"])
            return
        if action == "quit" and not rep:
            self.requestQuit()
            return
        if action == "minimize" and not rep:
            self.setMinimized(True)
            return
        if self._menu_open:
            self._menu_key(k, rep)
            return
        if action in HOLD:
            if not rep:
                self.ctl.press(HOLD[action])
            return
        gm = self.game
        if gm is None:
            return
        if Qt.Key_1 <= k < Qt.Key_1 + len(g.WEAPONS):
            gm.select_weapon(k - Qt.Key_1)
        elif action == "fire" and not rep:
            if not gm.active.cpu:
                gm.fire()
        elif action == "next_weapon":
            gm.cycle_weapon(1)
        elif action == "prev_weapon":
            gm.cycle_weapon(-1)
        elif action == "fast_forward" and not rep:
            self.ff = gm.cpu_only and not self.ff
        elif action == "new_round" and not rep:
            if gm.state == "over":
                gm.score_round_and_restart()   # skip the wait, keep the point
            else:
                gm.new_round(advance=False)

    def _menu_key(self, k, rep):
        """Menu navigation always uses the arrows, Enter and Backspace, whatever is bound."""
        confirm = k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and not rep
        if self._page == "players":
            n = g.MAX_PLAYERS
            r = self._player_row
            if k in (Qt.Key_Up, Qt.Key_Down):
                self.setPlayersRow(r + (1 if k == Qt.Key_Down else -1))
            elif k in (Qt.Key_Left, Qt.Key_Right) and r < n:
                ks = g.KINDS
                i = ks.index(self._settings["players"][r]["kind"])
                self.setPlayerKind(r, ks[max(0, min(len(ks) - 1, i + (1 if k == Qt.Key_Right else -1)))])
            elif k == Qt.Key_T and r < n and not rep:
                self.toggleTeam(r)
            elif confirm:
                if r < n:
                    self.startRename(r)
                elif r == n:
                    self.newMatch()
                else:
                    self.closePage()
            return
        if self._page == "controls":
            n = len(g.KEY_ACTIONS)
            if k == Qt.Key_Up:
                self.setControlsRow(self._ctrl_row - 1)
            elif k == Qt.Key_Down:
                self.setControlsRow(self._ctrl_row + 1)
            elif confirm:
                if self._ctrl_row < n:
                    self.startCapture(g.KEY_ACTIONS[self._ctrl_row][0])
                elif self._ctrl_row == n:
                    self.resetKeys()
                else:
                    self.closeControls()
            elif k in (Qt.Key_Backspace, Qt.Key_Delete) and self._ctrl_row < n:
                action = g.KEY_ACTIONS[self._ctrl_row][0]
                if self._settings["keys"][action]:
                    self.removeKey(action, self._settings["keys"][action][-1])
            return
        if k == Qt.Key_Up:
            self.setMenuRow(self._menu_row - 1)
        elif k == Qt.Key_Down:
            self.setMenuRow(self._menu_row + 1)
        elif k in (Qt.Key_Left, Qt.Key_Right):
            self._step_option(-1 if k == Qt.Key_Left else 1)
        elif confirm:
            self._activate_row()

    def keyReleaseEvent(self, e):
        self.ctl.fast = bool(e.modifiers() & Qt.ShiftModifier)
        action = self.key_map.get(e.key())
        if action in HOLD and not e.isAutoRepeat():
            self.ctl.release(HOLD[action])

    def event(self, e):
        if e.type() == e.Type.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            self.keyPressEvent(e)   # keep Tab for the game instead of the focus chain
            return True
        return super().event(e)

    # --- loop --------------------------------------------------------
    def tick(self):
        elapsed = min(0.1, self.clock.restart() / 1000)
        if self.game is None:
            if self.width() < 200 or self.height() < 200:
                return
            self.game = g.Game(int(self.width()), int(self.height()), demo=OPTIONS["demo"],
                               settings=self._settings)
        gm = self.game
        self.time += elapsed
        self.ff = self.ff and gm.cpu_only
        if not self._menu_open and not self._minimized and not self._ask_quit:
            self.acc += elapsed * (FF_SPEED if self.ff else 1)
            steps = FF_THINK if self.ff else 1      # CPU search steps per frame: a few ms each
            while self.acc >= g.DT:
                gm.update(g.DT, self.ctl, think=steps > 0)
                self.acc -= g.DT
                steps -= 1
            self._sounds(gm)
        else:
            self.acc = 0.0
        if self.terrain is not None:
            self.terrain.sync(gm.world)
        self.frame += 1
        if self.frame % 6 == 0:
            self._update_mask(gm)
        self._update_hud(gm)
        self.update()

    def _ff_hint(self, gm):
        keys = self._settings["keys"]["fast_forward"]
        if gm.demo or not gm.cpu_only or gm.state == "over" or not keys:
            return ""
        key = key_name(keys[0])
        return f"Fast-forward ×{FF_SPEED} · {key} for normal speed" if self.ff else f"Only CPUs left · {key} to fast-forward"

    def _sounds(self, gm):
        for name, val in gm.events:
            if name == "fire":
                self.sound.play(FIRE_SFX[val])
            elif name == "boom":
                self.sound.play(BOOM_SFX[val])
            elif name == "nuke":
                self.sound.play("nuke")
            elif name in ("arm", "shield", "intercept"):
                self.sound.play(name)
            elif name == "quake":
                self.sound.play("quake_l" if val >= 0.6 else "quake_s")
            elif name == "thud":
                self.sound.play("thud", 0.5 + 0.5 * val)
            elif name == "wreck":
                self.sound.play("wreck")
            elif name == "round":
                won = gm.human_won()
                self.sound.play("win" if won else "lose", 0.7)
        gm.events.clear()
        flying = FLY[max(g.WEAPONS.index(p.weapon) for p in gm.projectiles)] if gm.projectiles else None
        for n in set(FLY):
            self.sound.loop(n, n == flying, 0.6)
        self.sound.loop("engine", gm.driving, 0.6)

    def _update_mask(self, gm):
        """Input region: battlefield ground, tanks and HUD. The sky stays click-through."""
        win = self.window()
        if win is None:
            return
        if self._menu_open or self._ask_quit:
            key = "menu"
            region = QRegion(0, 0, win.width(), win.height())
        else:
            wd, s = gm.world, gm.world.scale
            stage = self.parentItem()
            origin = self.mapToScene(QPointF(0, 0)) - QPointF(stage.x(), stage.y())   # without shake
            if self.tops_ver != (id(wd), wd.version):
                solid = wd.mat != g.AIR
                self.tops = np.where(solid.any(axis=0), wd.h - np.argmax(solid[::-1], axis=0), 0)
                self.tops_ver = (id(wd), wd.version)
            base = origin.y() + self.height()
            step = max(8, 48 // s)
            rects = []
            for c in range(0, wd.w, step):
                top = int(self.tops[c:c + step].max())
                rects.append((int(origin.x() + c * s), int(base - top * s - 24), step * s + 1))
            for t in gm.tanks:
                rects.append((int(origin.x() + (t.x - wd.half) * s - 8),
                              int(base - (t.y + wd.pivot + wd.barrel) * s - 34), wd.half * 2 * s + 16))
            key = tuple(rects) + (win.width(), win.height())
            if key == self.mask_key:
                return
            region = QRegion()
            for x, y, w in rects:
                region = region.united(QRegion(QRect(x, max(0, y), w, win.height() - max(0, y))))
        if key != self.mask_key:
            self.mask_key = key
            win.setMask(region)

    def _update_hud(self, gm):
        wd = gm.world
        act = gm.active
        if not act.cpu:
            self._hud_slot = act.slot
        me = next((t for t in gm.tanks if t.slot == self._hud_slot and not t.cpu), None) \
            or next((t for t in gm.tanks if not t.cpu), act)
        weapons = []
        for i, w in enumerate(g.WEAPONS):
            ammo = me.ammo[i]
            locked = not gm.unlocked(me, i)
            if gm.opts["unlock"] == "wins":
                need = f"{w.unlock // 2} win" + ("s" if w.unlock // 2 > 1 else "")
            else:
                need = f"Round {w.unlock}"
            armed = i == g.NUKE and me.armed is not None
            weapons.append({"key": str(i + 1), "name": "Launch" if armed else WEAPON_SHORT[i], "locked": locked,
                            "need": need, "ammo": "armed" if armed else "∞" if ammo < 0 else str(ammo),
                            "empty": ammo == 0 and not armed})
        full = self._settings["effects"] == "full"
        amp = gm.shake() if full else 0.0
        flash = 0.0
        for e in gm.effects:
            if e.kind == "nuke" and e.t < 0.45 and full:
                flash = max(flash, 1 - e.t / 0.45)
        t = self.time
        pending = [k for k in NEXT_ROUND if self._settings[k] != gm.round_opts[k]]
        if not gm.demo and gm.pending_setup(self._settings["players"], self._settings["teams"]):
            pending.append("teams")
        thinking = bool(act.cpu and gm.state == "aim" and (gm.timer > 0 or gm.planner) and not gm.message)
        tanks = [{"name": t.name, "hp": int(t.hp), "color": QColor.fromRgba(t.color), "alive": t.alive,
                  "level": (f"{t.team} · " if t.team else "") + (KIND_LABELS[t.level] if t.cpu else f"P{t.slot}"),
                  "team": t.team,
                  "score": gm.score[i], "active": t is act and gm.state != "over",
                  "thinking": thinking and t is act,
                  "weapon": WEAPON_SHORT[t.weapon] if t is act and t.cpu and gm.state != "over" else ""}
                 for i, t in enumerate(gm.tanks) if t is not me]
        if gm.teamed:     # own team first, then the other one
            tanks.sort(key=lambda d: (d["team"] != me.team, d["team"]))
        hud = {
            "me": {"name": me.name, "hp": int(me.hp), "color": QColor.fromRgba(me.color),
                   "score": gm.score[gm.tanks.index(me)], "team": me.team},
            "meTurn": me is act and gm.state != "over",
            "tanks": tanks,
            "angle": g.display_angle(me.angle), "power": int(round(me.power)),
            "fuel": max(0.0, me.fuel / (g.S_FUEL / wd.scale)),
            "weapon": me.weapon, "weapons": weapons,
            "wind": gm.wind / g.S_WIND, "windText": f"{abs(gm.wind) / g.S_WIND * 10:.1f}",
            "windNext": wind_range(max(-g.S_WIND, gm.wind - g.WIND_STEP), min(g.S_WIND, gm.wind + g.WIND_STEP)),
            "round": gm.round_no,
            "message": gm.message or gm.banner,
            "ffHint": self._ff_hint(gm),
            "over": gm.state == "over",
            "thinking": thinking,
            "shakeX": amp * math.sin(t * 57.0) * (0.6 + 0.4 * math.sin(t * 13.0)),
            "shakeY": amp * math.cos(t * 61.0) * (0.6 + 0.4 * math.cos(t * 17.0)),
            "flash": flash,
            "panelOffset": self.tracker.offset if self.tracker else 0,
            "pending": pending,
        }
        if hud != self._hud:
            self._hud = hud
            self.hudChanged.emit()

    # --- drawing -----------------------------------------------------
    def X(self, x):
        return x * self.game.world.scale

    def Y(self, y):
        return self.height() - y * self.game.world.scale

    def paint(self, painter):
        gm = self.game
        if gm is None:
            return
        painter.setRenderHint(QPainter.Antialiasing, True)
        for t in gm.tanks:
            self.draw_tank(painter, gm, t)
        if self._settings["ghost"]:
            for t in gm.tanks:
                if not t.alive:
                    continue          # a knocked-out tank's last shot is no longer of interest
                for tr in t.ghosts:   # dark underlay keeps it visible on bright wallpapers
                    self.draw_trail(painter, tr, QColor(0, 0, 0, 45), 3.0, True)
                    self.draw_trail(painter, tr, QColor(255, 255, 255, 80), 1.2, True)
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
            look = WEAPON_LOOK[g.WEAPONS.index(p.weapon)]
            self.draw_trail(painter, p.trail, look[0], 2.2 if look[2] >= 7 else 1.6, False)
            self.draw_projectile(painter, p)

    def draw_trail(self, p, trail, color, width, dashed):
        if len(trail) < 2:
            return
        s, base = self.game.world.scale, self.height()
        path = QPainterPath()
        prev = None
        for x, y in trail:
            pt = QPointF(x * s, base - y * s)
            if prev is None or abs(pt.x() - prev.x()) > 200:   # wrap jump: start a new segment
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
        w = t.ghost_wind / g.S_WIND
        txt = f"{abs(w) * 10:.1f}"
        p.setFont(self.font)
        tw = p.fontMetrics().horizontalAdvance(txt)
        box = QRectF(sx - (tw + 34) / 2, sy - 11, tw + 34, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(27, 19, 12, 170))
        p.drawRoundedRect(box, 11, 11)
        ax, ay, d = box.left() + 14, sy, 1 if w >= 0 else -1
        p.setPen(QPen(QColor(154, 208, 255, 220), 2))
        p.drawLine(QPointF(ax - 6 * d, ay), QPointF(ax + 4 * d, ay))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(154, 208, 255, 220))
        p.drawPolygon(QPolygonF([QPointF(ax + 8 * d, ay), QPointF(ax + 2 * d, ay - 4), QPointF(ax + 2 * d, ay + 4)]))
        p.setPen(QColor(243, 231, 211, 210))
        p.drawText(QRectF(box.left() + 24, box.top(), tw + 6, 22), Qt.AlignVCenter | Qt.AlignLeft, txt)

    def draw_projectile(self, p, pr):
        x, y = self.X(pr.x), self.Y(pr.y)
        kind = pr.weapon.kind
        big = kind == "nuke"
        _, glow, r = WEAPON_LOOK[g.WEAPONS.index(pr.weapon)]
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
        if not t.alive:
            return
        cx = x0 * s
        top = base - (y + wd.pivot + wd.barrel) * s - 14
        bw = 2 * half * s
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(QRectF(cx - bw / 2 - 1, top - 1, bw + 2, 6), 3, 3)
        if t.team:   # team badge left of the health bar
            box = QRectF(cx - bw / 2 - 17, top - 5, 13, 13)
            p.setBrush(TEAM_COLORS[t.team])
            p.drawRoundedRect(box, 3, 3)
            p.setFont(self.badge_font)
            p.setPen(QColor(27, 19, 12))
            p.drawText(box, Qt.AlignCenter, t.team)
            p.setPen(Qt.NoPen)
        hpc = body if t.hp > 30 else QColor(255, 176, 56)
        p.setBrush(hpc)
        p.drawRoundedRect(QRectF(cx - bw / 2, top, max(2.0, bw * t.hp / 100), 4), 2, 2)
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
        p.setRenderHint(QPainter.Antialiasing, False)
        for x, y in zip((sn.x * s).astype(int).tolist(), (base - sn.y * s).astype(int).tolist()):
            if 0 <= y < base:
                p.fillRect(x, y, sz, sz, FLAKE)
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
        fade = max(0.0, min(1.0, (g.NUKE_LEN - t) / 1.4))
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


def main(argv=None):
    argv = sys.argv if argv is None else argv
    OPTIONS["demo"] = "--demo" in argv
    app = QApplication(argv)   # widgets only for the tray icon
    app.setApplicationName("wayland-warheads")
    for f in sorted((ROOT / "assets" / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    screens = QGuiApplication.screens()
    wanted = argv[argv.index("--screen") + 1] if "--screen" in argv[:-1] else None
    by_name = [s for s in screens if s.name() == wanted]
    if wanted and not by_name:
        print(f"Unknown screen {wanted!r}, available: {[s.name() for s in screens]}", file=sys.stderr)
    # default: the biggest screen, Qt's "primary" is often the small side monitor
    scr = by_name[0] if by_name else max(screens, key=lambda s: s.size().width() * s.size().height())
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("hudHeight", HUD_H)
    engine.rootContext().setContextProperty("uiFont", UI_FONT)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("main.qml"))))
    if not engine.rootObjects():
        print("Could not load QML (is layer-shell-qt installed?)", file=sys.stderr)
        return 1
    win = engine.rootObjects()[0]
    view = win.findChild(GameView, "view")
    view.terrain = win.findChild(TerrainView, "terrain")
    tracker = PanelTracker(scr.name())
    view.tracker = tracker
    win.setScreen(scr)
    win.show()
    win.requestActivate()
    view.forceActiveFocus()
    if QSystemTrayIcon.isSystemTrayAvailable():   # no tray: no way back, so no minimizing
        tray = QSystemTrayIcon(QIcon(str(ROOT / "assets" / "wayland-warheads.png")), app)
        tray.setToolTip("Wayland Warheads: click to hide or show")
        tray.activated.connect(lambda reason: view.setMinimized(not view._minimized)
                               if reason == QSystemTrayIcon.Trigger else None)
        tray.show()
        view.can_minimize = True
        view.menuChanged.emit()
    for sig in (signal.SIGTERM, signal.SIGINT):   # quit cleanly so the KWin script gets unloaded
        signal.signal(sig, lambda *_: app.quit())
    app.aboutToQuit.connect(tracker.stop)
    app.aboutToQuit.connect(view.sound.stop_all)
    return app.exec()
