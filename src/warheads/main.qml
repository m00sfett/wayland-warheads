import QtQuick
import QtQuick.Window
import org.kde.layershell 1.0 as LayerShell
import Warheads 1.0

Window {
    id: win
    visible: false
    color: "transparent"
    title: "Wayland Warheads"
    height: stripHeight
    LayerShell.Window.scope: "wayland-warheads"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: 0  // 0 = respect the panel's exclusive zone, i.e. sit on top of the taskbar
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityOnDemand
    GameView { objectName: "view"; anchors.fill: parent; focus: true }
}
