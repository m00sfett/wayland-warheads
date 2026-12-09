"""Wayland layer-shell overlay (KDE layer-shell-qt via QML) that runs the game.

GameView is the QML item: settings and menu state, input, the game loop, sound cues and the HUD.
Drawing lives in render.py, sounds in sound.py, the floating-panel follower in panel.py.
"""
import json
import math
import os
import signal
import sys
from pathlib import Path

import numpy as np

# must be set before QGuiApplication exists: every window becomes a layer surface
os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

from PySide6.QtCore import Property, QElapsedTimer, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QImage, QKeySequence,  # noqa: E402
                           QPainter, QRegion)
from PySide6.QtQml import QmlElement, QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickPaintedItem  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from .controls import (DEFAULT_KEYS, KEY_ACTIONS, KEY_LIMIT, MAX_PLAYERS, MODIFIER_KEYS,  # noqa: E402
                       RESERVED_KEYS, Controls, bind_key)
from .game import WIND_STEP, Game  # noqa: E402
from .panel import PanelTracker  # noqa: E402
from .paths import CONFIG, ROOT  # noqa: E402
from .render import Painting  # noqa: E402
from .settings import CHOICES, COLORS, DEFAULTS, KINDS, NAME_LEN, clean_settings  # noqa: E402
from .sound import BOOM_SFX, FIRE_SFX, FLY, Sound  # noqa: E402
from .story import Story  # noqa: E402
from .weapons import NUKE, WEAPONS  # noqa: E402
from .world import AIR, DT, S_WIND, display_angle  # noqa: E402

QML_IMPORT_NAME = "Warheads"
QML_IMPORT_MAJOR_VERSION = 1
OPTIONS = {"demo": False, "screen": ""}
HUD_H = 52
UI_FONT = "Fira Sans Condensed"
FF_SPEED = 6
FF_THINK = 3      # fast-forward: CPU search steps per frame, so turns speed up without long frames

# terrain palette: two shades per material for a light checker dither
PALETTE = np.array([0x00000000, 0x00000000,          # air
                    0xFF8A5A2B, 0xFF7A4D22,          # dirt
                    0xFF4E9A2E, 0xFF3F8325,          # grass
                    0xFF5E3A1C, 0xFF52321A,          # deep dirt
                    0xFF2A2420, 0xFF1E1A17,          # scorched
                    0xFFF4F7FB, 0xFFE6EDF5,          # snow
                    0xFFC8D2DD, 0xFFBAC5D1,          # snow packed by tracks
                    0xFFA8927E, 0xFF9B8470,          # snow with earth on it
                    0xFF9C6B3A, 0xFF8A5C30,          # wood (crates, fences, felled trees)
                    0xFF8E8E8A, 0xFF7E7E7A],         # stone (rocks, walls, toppled masts)
                   np.uint32)
WEAPON_SHORT = ("Mini", "Shell", "Triple", "Bertha", "Quake", "Laser", "Quake L", "Nuke", "Intercept")
KIND_LABELS = {"human": "Human", "rookie": "Rookie", "normal": "Normal", "hard": "Hard", "veteran": "Veteran",
               "ace": "Ace", "off": "Off"}
LABELS = {
          "terrain": {"flat": "Flat", "hills": "Hills", "mountains": "Mountains", "insane": "Insane"},
          "pixel": {1: "Fine", 2: "Retro", 3: "Chunky"},
          "unlock": {"rounds": "By rounds", "wins": "By wins", "all": "All open"},
          "edges": {"vanish": "Vanish", "bounce": "Bounce", "wrap": "Wrap"},
          "ghost": {True: "On", False: "Off"},
          "dodge_cpu": {True: "On", False: "Off"},
          "dodge_human": {True: "On", False: "Off"},
          "armor": {"off": "Off", "50nuke": "+50, keep Nuke", "50shield": "+50, keep Intercept",
                    "100": "+100"},
          "drive": {"off": "Off", "short": "Short", "medium": "Medium", "long": "Long"},
          "dodge": {"turn": "Turn fuel", "off": "Off", "short": "Short", "medium": "Medium", "long": "Long"},
          "effects": {"full": "Full", "reduced": "Reduced"},
          "teams": {"off": "Off", "sides": "Sides", "random": "Mixed"},
          "snow": {"off": "Off", "light": "Light", "medium": "Medium", "heavy": "Heavy"},
          "mode": {"battle": "Battle", "story": "Story"},
          "story_level": {"easy": "Easy", "medium": "Medium", "hard": "Hard"}}
MENU = (("mode", "Mode"), ("story_level", "Story level"), ("players", "Players"), ("teams", "Teams"), ("terrain", "Terrain"), ("pixel", "Pixels"),
        ("unlock", "Unlocks"), ("edges", "Side walls"), ("drive", "Driving"),
        ("dodge", "Dodging"), ("dodge_cpu", "CPU dodging"), ("dodge_human", "Player dodging"), ("armor", "Armor"), ("ghost", "Ghost trail"), ("effects", "Effects"),
        ("snow", "Snow"), ("volume", "Volume"),
        ("controls", "Controls"), ("new", "New match"), ("quit", "Quit game"))
NEXT_ROUND = ("terrain", "pixel")   # options that only take effect with the next round
# key-held actions -> Controls
HOLD = {"aim_left": "left", "aim_right": "right", "power_up": "up", "power_down": "down",
        **{f"p{n}_{d}": f"p{n}_{d}" for n in range(1, MAX_PLAYERS + 1) for d in ("left", "right")}}
MENU_KEYS = {Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space,
             Qt.Key_Backspace, Qt.Key_Delete}


def wind_range(lo, hi):
    """Possible wind next turn cycle, in the HUD's 0-10 scale with arrows for the direction."""
    a, b = (f"{abs(w) / S_WIND * 10:.1f}" for w in (lo, hi))
    if lo >= 0:
        return f"next {a}–{b} →"
    if hi <= 0:
        return f"next ← {b}–{a}"
    return f"next ←{a} … {b}→"


def key_name(code):
    names = {Qt.Key_Return: "Enter", Qt.Key_Enter: "Keypad Enter", Qt.Key_Backtab: "Shift+Tab",
             Qt.Key_Space: "Space"}
    if code in names:
        return names[code]
    return QKeySequence(code).toString(QKeySequence.PortableText) or f"0x{code:x}"


def load_settings():
    try:
        return clean_settings(json.loads(CONFIG.read_text()))
    except (OSError, ValueError, RecursionError):
        return dict(DEFAULTS)


def save_settings(s):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, indent=1))
        tmp.replace(CONFIG)
    except OSError as e:
        print(f"Could not save settings: {e}", file=sys.stderr)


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

    def sync(self, world, cam=0):
        if cam != getattr(self, "cam", 0):
            self.cam = cam
            self.update()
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
        s, cam = wd.scale, getattr(self, "cam", 0)
        vw = min(wd.w - cam, int(self.width() / s) + 1)     # only the part on screen
        painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
        painter.drawImage(QRectF(0, self.height() - wd.h * s, vw * s, wd.h * s), self.img,
                          QRectF(cam, 0, vw, wd.h))


@QmlElement
class GameView(QQuickPaintedItem, Painting):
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
        self.ctl = Controls()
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
            choices = [{"value": v, "text": LABELS[key][v]} for v in CHOICES.get(key, [])] \
                if key in LABELS else []
            rows.append({"key": key, "label": label, "choices": choices,
                         "nextRound": key in NEXT_ROUND or key in ("teams", "armor"),
                         "pendingText": "next match" if key in ("teams", "armor") else "next round"})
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
                for a, label in KEY_ACTIONS]
    controlsModel = Property("QVariantList", _get_controls, notify=settingsChanged)

    def _get_players(self):
        ps = self._settings["players"]
        on = sum(p["kind"] != "off" for p in ps)
        rows = []
        for i, p in enumerate(ps):
            name = self._name_buf if i == self._renaming else p["name"]
            rows.append({"slot": i + 1, "name": name, "kind": p["kind"], "team": p["team"],
                         "teams": self._settings["teams"] != "off",
                         "color": QColor.fromRgba(COLORS[i]),
                         "keys": " ".join(key_name(k) for k in self._settings["keys"][f"p{i + 1}_left"][:1]
                                          + self._settings["keys"][f"p{i + 1}_right"][:1]),
                         "kinds": [{"value": k, "text": KIND_LABELS[k],
                                    "disabled": k == "off" and p["kind"] != "off" and on <= 2}
                                   for k in KINDS]})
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
        self._player_row = max(0, min(MAX_PLAYERS + 1, i))   # slots, new match, back
        self.menuChanged.emit()

    @Slot(int, str)
    def setPlayerKind(self, i, kind):
        ps = [dict(p) for p in self._settings["players"]]
        if not 0 <= i < len(ps) or kind not in KINDS:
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
        self._hush()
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
        elif e.text() and e.text().isprintable() and len(self._name_buf) < NAME_LEN:
            self._name_buf += e.text()
        self.menuChanged.emit()

    def _hush(self):
        """The game stops (menu, quit question, minimised): drop held keys and stop the loops."""
        self.ctl.reset()
        for n in set(FLY):
            self.sound.loop(n, False)
        self.sound.loop("engine", False)

    def _rebuild_keys(self):
        self.key_map = {k: a for a, ks in self._settings["keys"].items() for k in ks}

    @Slot()
    def toggleMenu(self):
        self._finish_rename(True)
        self._menu_open = not self._menu_open
        self._page, self._capturing, self._key_note = "main", "", ""
        self._hush()
        self.sound.play("click", 0.6)
        self.menuChanged.emit()
        self.forceActiveFocus()

    @Slot(int)
    def setMenuRow(self, i):
        self._menu_row = max(0, min(len(MENU) - 1, i))
        self.menuChanged.emit()

    @Slot(int)
    def setControlsRow(self, i):
        self._ctrl_row = max(0, min(len(KEY_ACTIONS) + 1, i))   # actions, reset, back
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
        self.setOption("keys", DEFAULT_KEYS)

    def _capture(self, k):
        if k in MODIFIER_KEYS or not 0 < k < KEY_LIMIT:
            return                        # wait for a real key (Key_unknown is 0x01FFFFFF)
        if k == Qt.Key_Escape:
            self._capturing = ""
        elif k in RESERVED_KEYS:
            self._key_note = f"1–{len(WEAPONS)} are the weapon keys and can't be bound"
        else:
            taken = self.key_map.get(k)
            self.setOption("keys", bind_key(self._settings["keys"], self._capturing, k))
            label = dict(KEY_ACTIONS)
            self._key_note = (f"{key_name(k)} moved from {label[taken]}" if taken and taken != self._capturing
                              else "")
            self._capturing = ""
        self.menuChanged.emit()

    @Slot(str, "QVariant")
    def setOption(self, key, value):
        if key == "volume" and isinstance(value, (int, float)):
            value = int(round(value))
        new = clean_settings({**self._settings, key: value})
        if new == self._settings:
            return
        self._settings.update(new)
        self._rebuild_keys()
        if key == "mode" and self.game is not None:
            self.game = None          # the next frame starts the other mode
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

    @Slot()
    def cardConfirm(self):
        if getattr(self.game, "card", None) is not None:
            self.game.card_confirm()
        self.forceActiveFocus()

    @Slot(int)
    def buyUpgrade(self, i):
        if getattr(self.game, "card", None) is not None:
            self.game.buy(i)
        self.forceActiveFocus()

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
        self._hush()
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
        elif key in CHOICES:
            ch = CHOICES[key]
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
        if getattr(gm, "card", None) is not None:      # story: a chapter card waits for Enter
            if not rep and (k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) or action == "fire"):
                gm.card_confirm()
            elif not rep and Qt.Key_1 <= k <= Qt.Key_4:
                gm.buy(k - Qt.Key_1)
            return
        if Qt.Key_1 <= k < Qt.Key_1 + len(WEAPONS):
            gm.select_weapon(k - Qt.Key_1)
        elif action == "fire" and not rep:
            if not gm.active.cpu:
                gm.fire()
        elif action == "next_weapon" and not rep:     # a held Tab must not spin through the list
            gm.cycle_weapon(1)
        elif action == "prev_weapon" and not rep:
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
            n = MAX_PLAYERS
            r = self._player_row
            if k in (Qt.Key_Up, Qt.Key_Down):
                self.setPlayersRow(r + (1 if k == Qt.Key_Down else -1))
            elif k in (Qt.Key_Left, Qt.Key_Right) and r < n:
                ks = KINDS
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
            n = len(KEY_ACTIONS)
            if k == Qt.Key_Up:
                self.setControlsRow(self._ctrl_row - 1)
            elif k == Qt.Key_Down:
                self.setControlsRow(self._ctrl_row + 1)
            elif confirm:
                if self._ctrl_row < n:
                    self.startCapture(KEY_ACTIONS[self._ctrl_row][0])
                elif self._ctrl_row == n:
                    self.resetKeys()
                else:
                    self.closeControls()
            elif k in (Qt.Key_Backspace, Qt.Key_Delete) and self._ctrl_row < n:
                action = KEY_ACTIONS[self._ctrl_row][0]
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

    def paint(self, painter):      # QQuickPaintedItem's hook; the drawing itself is in render.py
        self.paint_game(painter)

    # --- loop --------------------------------------------------------
    def tick(self):
        elapsed = min(0.1, self.clock.restart() / 1000)
        if self.game is None:
            if self.width() < 200 or self.height() < 200:
                return
            if self._settings["mode"] == "story" and not OPTIONS["demo"]:
                self.game = Story(int(self.width()), int(self.height()), settings=self._settings)
            else:
                self.game = Game(int(self.width()), int(self.height()), demo=OPTIONS["demo"],
                                 settings=self._settings)
        gm = self.game
        self.time += elapsed
        self.ff = self.ff and gm.cpu_only
        if not self._menu_open and not self._minimized and not self._ask_quit:
            self.acc += elapsed * (FF_SPEED if self.ff else 1)
            steps = FF_THINK if self.ff else 1      # CPU search steps per frame: a few ms each
            while self.acc >= DT:
                gm.update(DT, self.ctl, think=steps > 0)
                self.acc -= DT
                steps -= 1
            self._sounds(gm)
        else:
            self.acc = 0.0
        if self.terrain is not None:
            self.terrain.sync(gm.world, int(round(getattr(gm, "cam", 0.0))))
        self.frame += 1
        if self.frame % 6 == 0:
            self._update_mask(gm)
        self._update_hud(gm)
        self.update()

    @staticmethod
    def _fuel_share(gm, t):
        """Share of a full tank of fuel t has left, 0..1 (0 with driving off)."""
        full = gm.fuel_full(t)
        return min(1.0, max(0.0, t.fuel / full)) if full else 0.0

    @staticmethod
    def _last_shot(gm, me):
        """Angle, power and wind of the own tank's last shot for the HUD; dashes before the first."""
        last = gm.last_shot.get((me.slot, me.name))
        if last is None:
            return {"angle": "–", "power": "–", "wind": "–"}
        a, p, w = last
        return {"angle": f"{display_angle(a)}°", "power": str(int(round(p))),
                "wind": f"{'→' if w >= 0 else '←'}{abs(w) / S_WIND * 10:.1f}"}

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
            elif name == "chapter":
                self.sound.play("win" if val else "lose", 0.7)
            elif name in ("pickup", "buy"):
                self.sound.play("shield", 0.5)
            elif name == "save":          # story progress, kept in the config
                self._settings["story"] = dict(val)
                save_settings(self._settings)
        gm.events.clear()
        flying = FLY[max(WEAPONS.index(p.weapon) for p in gm.projectiles)] if gm.projectiles else None
        for n in set(FLY):
            self.sound.loop(n, n == flying, 0.6)
        self.sound.loop("engine", gm.driving, 0.6)

    def _update_mask(self, gm):
        """Input region: battlefield ground, tanks and HUD. The sky stays click-through."""
        win = self.window()
        if win is None:
            return
        if self._menu_open or self._ask_quit or getattr(gm, "card", None) is not None:
            key = "menu"
            region = QRegion(0, 0, win.width(), win.height())
        else:
            wd, s = gm.world, gm.world.scale
            stage = self.parentItem()
            origin = self.mapToScene(QPointF(0, 0)) - QPointF(stage.x(), stage.y())   # without shake
            # keyed on the world object itself: id() of a freed world can come back for a new one
            if self.tops_ver is None or self.tops_ver[0] is not wd or self.tops_ver[1] != wd.version:
                solid = wd.mat != AIR
                self.tops = np.where(solid.any(axis=0), wd.h - np.argmax(solid[::-1], axis=0), 0)
                self.tops_ver = (wd, wd.version)
            base = origin.y() + self.height()
            step = max(8, 48 // s)
            rects = []
            cam = int(round(getattr(gm, "cam", 0.0)))
            ox = origin.x() - cam * s
            for c in range(max(0, cam - cam % step), min(wd.w, cam + int(self.width() / s) + step), step):
                top = int(self.tops[c:c + step].max())
                rects.append((int(ox + c * s), int(base - top * s - 24), step * s + 1))
            for t in gm.tanks:
                rects.append((int(ox + (t.x - wd.half) * s - 8),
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
        story = isinstance(gm, Story)
        if not act.cpu:
            self._hud_slot = act.slot
        me = next((t for t in gm.tanks if t.slot == self._hud_slot and not t.cpu), None) \
            or next((t for t in gm.tanks if not t.cpu), act)
        weapons = []
        for i, w in enumerate(WEAPONS):
            ammo = me.ammo[i]
            locked = not gm.unlocked(me, i)
            if story:
                need = f"Chapter {w.unlock}"
            elif gm.opts["unlock"] == "wins":
                need = f"{w.unlock // 2} win" + ("s" if w.unlock // 2 > 1 else "")
            else:
                need = f"Round {w.unlock}"
            armed = i == NUKE and me.armed is not None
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
        pending = [k for k in NEXT_ROUND if self._settings[k] != gm.round_opts[k] and not (story and k == "terrain")]
        if not gm.demo and gm.pending_setup(self._settings["players"], self._settings["teams"]):
            pending.append("teams")
        if not gm.demo and not story and self._settings["armor"] != gm.match_armor:
            pending.append("armor")
        thinking = bool(act.cpu and gm.state == "aim" and (gm.timer > 0 or gm.planner) and not gm.message)
        shown = gm.engaged if story else gm.tanks     # story: only the enemies in the fight
        tanks = [{"name": t.name, "hp": int(t.hp), "armor": int(t.armor), "max": t.max_hp,
                  "color": QColor.fromRgba(t.color), "fuel": self._fuel_share(gm, t),
                  "alive": t.alive,
                  "level": t.role.title() if story else
                  (f"{t.team} · " if t.team else "") + (KIND_LABELS[t.level] if t.cpu else f"P{t.slot}"),
                  "team": t.team,
                  "score": -1 if story else gm.score[i], "active": t is act and gm.state != "over",
                  "thinking": thinking and t is act,
                  "weapon": WEAPON_SHORT[t.weapon] if t is act and t.cpu and gm.state != "over" else ""}
                 for i, t in enumerate(shown) if t is not me]
        if gm.teamed:     # own team first, then the other one
            tanks.sort(key=lambda d: (d["team"] != me.team, d["team"]))
        score = gm.score[gm.tanks.index(me)]
        tag = f"{gm.scrap} scrap" if story else \
            (f"Team {me.team} · " if me.team else "") + f"{score} win" + ("" if score == 1 else "s")
        hud = {
            "me": {"name": me.name, "hp": int(me.hp), "armor": int(me.armor), "color": QColor.fromRgba(me.color),
                   "score": score, "team": me.team, "tag": tag},
            "meTurn": me is act and gm.state != "over",
            "tanks": tanks,
            "angle": display_angle(me.angle), "power": int(round(me.power)),
            "last": self._last_shot(gm, me),
            "fuel": self._fuel_share(gm, me),
            "weapon": me.weapon, "weapons": weapons,
            "wind": gm.wind / S_WIND, "windText": f"{abs(gm.wind) / S_WIND * 10:.1f}",
            "windNext": wind_range(max(-S_WIND, gm.wind - WIND_STEP), min(S_WIND, gm.wind + WIND_STEP)),
            "round": gm.chapter + 1 if story else gm.round_no,
            "roundLabel": "Chapter" if story else "Round",
            "objective": gm.objective if story and gm.state != "card" else "",
            "card": gm.card if story and gm.card else {},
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
