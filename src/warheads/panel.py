"""Follows Plasma's floating panel through a small KWin script that reports back over D-Bus."""
import json
import os

from PySide6.QtCore import ClassInfo, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusInterface

from .paths import CACHE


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
