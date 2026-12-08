import QtQuick

// Big tabular number in the HUD.

Text {
    color: win.ink
    font.family: uiFont
    font.pixelSize: 20
    font.weight: Font.DemiBold
    font.features: { "tnum": 1 }
}
