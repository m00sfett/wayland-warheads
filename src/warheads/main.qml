import QtQuick
import QtQuick.Window
import QtQuick.Effects
import org.kde.layershell 1.0 as LayerShell
import Warheads 1.0

Window {
    id: win
    visible: false
    color: "transparent"
    title: "Wayland Warheads"
    LayerShell.Window.scope: "wayland-warheads"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                               | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: 0  // 0 = respect the panel's reserved space: sit on top of the taskbar
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityOnDemand

    readonly property var hud: view.hud
    readonly property var opts: view.settings

    // Palette: the HUD is the bedrock under the dirt; amber is the fire of the shells.
    readonly property color bedrock: "#1b130c"
    readonly property color seam: "#4a3524"
    readonly property color well: "#2e2217"
    readonly property color wellHover: "#3d2d1f"
    readonly property color ink: "#f3e7d3"
    readonly property color inkSoft: "#bba78b"
    readonly property color amber: "#ffc24a"


    Item {
        id: content
        anchors.fill: parent
        property real lift: win.hud.panelOffset || 0
        Behavior on lift { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        anchors.bottomMargin: lift

        Item {
            id: stage
            x: win.hud.shakeX || 0
            y: win.hud.shakeY || 0
            width: parent.width
            height: parent.height - hudHeight
            TerrainView { objectName: "terrain"; anchors.fill: parent }
            GameView { id: view; objectName: "view"; anchors.fill: parent; focus: true }
        }

        Text {   // fast-forward offer once only CPUs are left
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.3 - height - 8
            visible: !!win.hud.ffHint
            text: win.hud.ffHint || ""
            color: win.amber
            font.family: uiFont
            font.pixelSize: 20
            font.weight: Font.DemiBold
            style: Text.Raised
            styleColor: "#5a3a10"
        }

        // round result, centered in the sky
        Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.3
            spacing: 6
            visible: !!win.hud.message
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: win.hud.message || ""
                color: win.amber
                font.family: uiFont
                font.pixelSize: win.hud.over ? 64 : 44
                font.weight: Font.DemiBold
                style: Text.Raised
                styleColor: "#5a3a10"
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !!win.hud.over
                text: "Next round starts in a moment · N skips"
                color: win.ink
                font.family: uiFont
                font.pixelSize: 16
                style: Text.Outline
                styleColor: "#80000000"
            }
        }

        Text {   // story: the current objective
            anchors.horizontalCenter: parent.horizontalCenter
            y: 18
            visible: !!win.hud.objective && !view.menuOpen
            text: "Objective · " + (win.hud.objective || "")
            color: win.ink
            font.family: uiFont
            font.pixelSize: 17
            font.weight: Font.DemiBold
            style: Text.Outline
            styleColor: "#a0000000"
        }

        StoryCard {}

        Hud { id: bar }

        OptionsPanel {
            anchors.bottom: bar.top
            // shrinks to fit on short screens instead of reaching above the top edge
            scale: Math.min(1, (bar.y - 24) / Math.max(1, height))
        }
    }

    QuitDialog { z: 10 }   // above the nuke flash, which the pause freezes

    Rectangle {   // nuke flash over the whole screen
        anchors.fill: parent
        color: "#fffbe8"
        opacity: win.hud.flash || 0
        visible: opacity > 0
    }
}
