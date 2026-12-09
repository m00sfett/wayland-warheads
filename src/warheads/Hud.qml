import QtQuick

// The bar under the battlefield: own tank, aim, weapons, wind, menu buttons and the other tanks.
// Reads `win` (palette, hud) and `view` (the GameView) from main.qml.

Rectangle {
    id: bar
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    height: hudHeight
    color: Qt.rgba(win.bedrock.r, win.bedrock.g, win.bedrock.b, 0.95)
    Rectangle { width: parent.width; height: 1; color: win.seam }

    // left: you
    Row {
        id: left
        anchors.left: parent.left
        anchors.leftMargin: 20
        anchors.verticalCenter: parent.verticalCenter
        spacing: 26

        Column {
            spacing: 5
            anchors.verticalCenter: parent.verticalCenter
            Row {
                spacing: 8
                Rectangle {
                    width: 7; height: 7; radius: 4
                    anchors.verticalCenter: parent.verticalCenter
                    color: win.hud.meTurn ? win.amber : "transparent"
                    border.color: win.hud.meTurn ? win.amber : win.seam
                }
                Text {
                    text: win.hud.me ? win.hud.me.name : ""
                    color: win.hud.me ? win.hud.me.color : win.ink
                    font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                }
                Text {
                    text: win.hud.me ? win.hud.me.hp + (win.hud.me.armor > 0 ? " +" + win.hud.me.armor : "") : ""
                    color: win.ink
                    font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                    font.features: { "tnum": 1 }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: win.hud.me ? win.hud.me.tag : ""
                    color: win.inkSoft
                    font.family: uiFont; font.pixelSize: 12; font.weight: Font.DemiBold
                }
            }
            Meter {
                width: 150
                value: win.hud.me ? win.hud.me.hp / 100 : 0
                fill: win.hud.me && win.hud.me.hp > 30 ? win.hud.me.color : win.amber
            }
        }

        Column {
            anchors.verticalCenter: parent.verticalCenter
            Label { text: "Angle" }
            Value { text: (win.hud.angle !== undefined ? win.hud.angle : 0) + "°" }
            Last { text: win.hud.last ? "last " + win.hud.last.angle : "" }
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            Label { text: "Power" }
            Value { text: win.hud.power !== undefined ? win.hud.power : 0 }
            Last { text: win.hud.last ? "last " + win.hud.last.power : "" }
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 7
            Label { text: "Fuel" }
            Meter { width: 64; height: 6; value: win.hud.fuel || 0; fill: win.inkSoft }
        }

        // weapon slots
        Row {
            spacing: 6
            anchors.verticalCenter: parent.verticalCenter
            Repeater {
                model: win.hud.weapons || []
                delegate: Rectangle {
                    id: slot
                    required property var modelData
                    required property int index
                    readonly property bool active: win.hud.weapon === index
                    width: 76; height: 38; radius: 6
                    opacity: modelData.locked ? 0.42 : (modelData.empty ? 0.55 : 1)
                    color: active ? Qt.rgba(1, 0.76, 0.29, 0.16)
                                  : (hover.containsMouse && !modelData.locked ? win.wellHover : win.well)
                    border.color: active ? win.amber : "transparent"
                    border.width: 1.5
                    Text {
                        x: 7; y: 4
                        text: slot.modelData.key
                        color: slot.active ? win.amber : win.inkSoft
                        font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                    }
                    Row {
                        anchors.right: parent.right; anchors.rightMargin: 7; y: 4
                        spacing: 4
                        Item {   // padlock
                            visible: slot.modelData.locked
                            width: 7; height: 10
                            Rectangle {
                                width: 6; height: 6; radius: 3; x: 0.5
                                color: "transparent"; border.color: win.inkSoft; border.width: 1.3
                            }
                            Rectangle { y: 3.5; width: 7; height: 6; radius: 1.2; color: win.inkSoft }
                        }
                        Text {
                            text: slot.modelData.locked ? slot.modelData.need : slot.modelData.ammo
                            color: win.inkSoft
                            font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                        }
                    }
                    Text {
                        x: 7; anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                        text: slot.modelData.name
                        color: slot.active ? win.amber : win.ink
                        font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                    }
                    MouseArea {
                        id: hover
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: slot.modelData.locked ? Qt.ArrowCursor : Qt.PointingHandCursor
                        onClicked: view.selectWeapon(slot.index)
                    }
                }
            }
        }
    }

    // center: wind, score, menu
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        // the minimize button hangs off the right end without moving wind and round
        anchors.horizontalCenterOffset: view.canMinimize ? (38 + spacing) / 2 : 0
        anchors.verticalCenter: parent.verticalCenter
        spacing: 30

        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            Label { text: "Wind"; anchors.horizontalCenter: parent.horizontalCenter }
            Row {
                spacing: 8
                anchors.horizontalCenter: parent.horizontalCenter
                Item {   // arrow: length = strength, direction = sign
                    width: 70; height: 14
                    anchors.verticalCenter: parent.verticalCenter
                    readonly property real w: win.hud.wind || 0
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        height: 3; radius: 1.5
                        width: Math.max(4, Math.abs(parent.w) * 52)
                        x: parent.w >= 0 ? parent.width / 2 - 4 : parent.width / 2 + 4 - width
                        color: "#9ad0ff"
                    }
                    Canvas {
                        id: head
                        width: 10; height: 12
                        anchors.verticalCenter: parent.verticalCenter
                        readonly property real w: parent.w
                        x: w >= 0 ? parent.width / 2 - 4 + Math.max(4, Math.abs(w) * 52) - 3
                                  : parent.width / 2 + 4 - Math.max(4, Math.abs(w) * 52) - 7
                        rotation: w >= 0 ? 0 : 180
                        onPaint: {
                            var c = getContext("2d");
                            c.reset();
                            c.fillStyle = "#9ad0ff";
                            c.beginPath(); c.moveTo(0, 0); c.lineTo(10, 6); c.lineTo(0, 12); c.closePath();
                            c.fill();
                        }
                    }
                }
                Text {
                    text: win.hud.windText || "0.0"
                    color: win.ink
                    font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                    font.features: { "tnum": 1 }
                }
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 8
                Text {
                    text: win.hud.windNext || ""
                    color: win.inkSoft
                    font.family: uiFont; font.pixelSize: 10; font.weight: Font.DemiBold
                    font.features: { "tnum": 1 }
                }
                Last { text: win.hud.last ? "last " + win.hud.last.wind : "" }
            }
        }

        Column {
            anchors.verticalCenter: parent.verticalCenter
            Label {
                anchors.horizontalCenter: parent.horizontalCenter
                text: win.hud.roundLabel || "Round"
            }
            Value {
                anchors.horizontalCenter: parent.horizontalCenter
                text: win.hud.round || 1
                font.pixelSize: 22
            }
        }

        Rectangle {   // options button (slider icon)
            id: menuButton
            width: 38; height: 34; radius: 7
            anchors.verticalCenter: parent.verticalCenter
            color: view.menuOpen ? Qt.rgba(1, 0.76, 0.29, 0.16) : (mb.containsMouse ? win.wellHover : win.well)
            border.color: view.menuOpen ? win.amber : "transparent"
            border.width: 1.5
            Repeater {
                model: [0.3, 0.68, 0.45]
                delegate: Item {
                    required property real modelData
                    required property int index
                    x: 9; y: 9 + index * 7; width: 20; height: 2
                    Rectangle { anchors.fill: parent; radius: 1; color: view.menuOpen ? win.amber : win.ink }
                    Rectangle {
                        width: 6; height: 6; radius: 3
                        anchors.verticalCenter: parent.verticalCenter
                        x: parent.width * modelData - 3
                        color: menuButton.color
                        border.color: view.menuOpen ? win.amber : win.ink
                        border.width: 1.5
                    }
                }
            }
            MouseArea {
                id: mb
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: view.toggleMenu()
            }
        }

        Rectangle {   // minimize to the tray
            visible: view.canMinimize
            width: 38; height: 34; radius: 7
            anchors.verticalCenter: parent.verticalCenter
            color: minMouse.containsMouse ? win.wellHover : win.well
            Rectangle {
                x: 11; y: 22; width: 16; height: 3; radius: 1.5
                color: win.ink
            }
            MouseArea {
                id: minMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: view.setMinimized(true)
            }
        }
    }

    // right: everyone else
    Row {
        anchors.right: parent.right
        anchors.rightMargin: 20
        anchors.verticalCenter: parent.verticalCenter
        spacing: 22
        Repeater {
            model: win.hud.tanks || []
            delegate: Column {
                id: foe
                required property var modelData
                spacing: 5
                opacity: modelData.alive ? 1 : 0.45
                Row {
                    spacing: 7
                    anchors.right: parent.right
                    Rectangle {
                        width: 7; height: 7; radius: 4
                        anchors.verticalCenter: parent.verticalCenter
                        color: foe.modelData.active ? win.amber : "transparent"
                        border.color: foe.modelData.active ? win.amber : win.seam
                    }
                    Text {
                        text: foe.modelData.name
                        color: foe.modelData.color
                        font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                    }
                    Text {
                        text: foe.modelData.hp + (foe.modelData.armor > 0 ? " +" + foe.modelData.armor : "")
                        color: win.ink
                        font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                    }
                }
                Row {
                    spacing: 7
                    anchors.right: parent.right
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: foe.modelData.thinking ? "aiming" : (foe.modelData.weapon || foe.modelData.level)
                        color: foe.modelData.thinking || foe.modelData.weapon ? win.amber : win.inkSoft
                        font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                        SequentialAnimation on opacity {
                            running: foe.modelData.thinking
                            loops: Animation.Infinite
                            onRunningChanged: if (!running) foeTag.opacity = 1
                            NumberAnimation { from: 1; to: 0.35; duration: 600; easing.type: Easing.InOutSine }
                            NumberAnimation { from: 0.35; to: 1; duration: 600; easing.type: Easing.InOutSine }
                        }
                        id: foeTag
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: foe.modelData.score >= 0
                        text: foe.modelData.score + "W"
                        color: win.inkSoft
                        font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 3
                        Meter {
                            width: (win.hud.tanks || []).length > 1 ? 70 : 120
                            value: foe.modelData.hp / (foe.modelData.max || 100)
                            fill: foe.modelData.hp > 30 ? foe.modelData.color : win.amber
                        }
                        Meter {     // fuel left: how far it can still drive or dodge
                            width: (win.hud.tanks || []).length > 1 ? 70 : 120
                            height: 5
                            visible: foe.modelData.alive
                            value: foe.modelData.fuel
                            fill: win.inkSoft
                        }
                    }
                }
            }
        }
    }
}
