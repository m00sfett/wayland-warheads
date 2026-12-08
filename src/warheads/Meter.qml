import QtQuick

// HP / fuel bar.

Rectangle {
    property real value: 1
    property color fill: win.ink
    height: 8
    radius: height / 2
    color: "#0e0905"
    border.color: "#3b2a1c"
    Rectangle {
        x: 1; y: 1
        height: parent.height - 2
        radius: height / 2
        width: Math.max(height, (parent.width - 2) * Math.max(0, Math.min(1, parent.value)))
        color: parent.fill
        Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    }
}
