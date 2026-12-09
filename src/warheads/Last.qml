import QtQuick

// The own last shot's value under the current one in the HUD, in the colour of its trail.

Text {
    color: win.hud.me ? win.hud.me.color : win.inkSoft
    font.family: uiFont
    font.pixelSize: 10
    font.weight: Font.DemiBold
    font.features: { "tnum": 1 }
}
