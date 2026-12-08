import QtQuick
import QtQuick.Effects

// The options sheet over the sky with its pages: main, players and controls.
// Reads `win` (palette, settings) and `view` (the GameView) from main.qml.

Item {
    id: panel
    width: view.menuPage === "players" ? 780 : 620
    height: sheet.height
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottomMargin: 14 - (1 - opacity) * 16
    transformOrigin: Item.Bottom
    opacity: view.menuOpen ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }

    MultiEffect {
        source: sheet
        anchors.fill: sheet
        shadowEnabled: true
        shadowColor: "#c0000000"
        shadowBlur: 0.9
        shadowVerticalOffset: 10
    }
    Rectangle {
        id: sheet
        width: parent.width
        height: col.height + 36
        radius: 12
        color: win.bedrock
        border.color: win.seam

        Column {
            id: col
            x: 22; y: 18
            width: parent.width - 44
            spacing: 4

            Item {
                width: parent.width; height: 34
                Text {
                    text: view.menuPage === "controls" ? "Controls" : (view.menuPage === "players" ? "Players" : "Options")
                    color: win.ink
                    font.family: uiFont; font.pixelSize: 22; font.weight: Font.DemiBold
                }
                Text {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Game paused · Esc closes"
                    color: win.inkSoft
                    font.family: uiFont; font.pixelSize: 13
                }
            }

            MainPage {}

            // ------------------------------------------------ players page
            PlayersPage {}

            // ------------------------------------------------ controls page
            ControlsPage {}

            Text {
                topPadding: 10
                text: view.menuPage === "controls"
                      ? "↑ ↓ choose   Enter add key   Backspace remove last   Esc back   Shift aims faster   Esc and 1–9 are fixed"
                      : view.menuPage === "players"
                      ? "↑ ↓ choose   ← → Human, CPU skill or Off   T team   Enter rename   Changes start with a new match   Esc back"
                      : "↑ ↓ choose   ← → change   Enter confirm   1–9 or Tab weapons   Esc close"
                color: win.inkSoft
                font.family: uiFont; font.pixelSize: 12
            }
        }
    }
}
