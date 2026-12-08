import QtQuick

// Story mode: the chapter card (intro, chapter won, workshop, wrecked, campaign end).
// Reads `win` and `view` from main.qml.

Rectangle {
    id: card
    readonly property var c: win.hud.card || ({})
    visible: !!c.kind && !view.menuOpen
    anchors.horizontalCenter: parent.horizontalCenter
    y: Math.max(20, parent.height * 0.22)
    width: 560
    height: body.implicitHeight + 44
    radius: 12
    color: Qt.rgba(win.bedrock.r, win.bedrock.g, win.bedrock.b, 0.96)
    border.color: win.seam

    MouseArea { anchors.fill: parent; onClicked: view.cardConfirm() }

    Column {
        id: body
        x: 28; y: 22
        width: parent.width - 56
        spacing: 10
        Text {
            text: card.c.title || ""
            color: win.amber
            font.family: uiFont; font.pixelSize: 26; font.weight: Font.DemiBold
        }
        Repeater {
            model: card.c.lines || []
            delegate: Text {
                required property var modelData
                width: body.width
                wrapMode: Text.WordWrap
                text: modelData
                color: win.ink
                font.family: uiFont; font.pixelSize: 16
            }
        }
        Repeater {      // workshop upgrades
            model: card.c.rows || []
            delegate: Rectangle {
                id: up
                required property var modelData
                required property int index
                width: body.width; height: 38; radius: 7
                color: upMouse.containsMouse ? win.wellHover : win.well
                opacity: up.modelData.affordable || up.modelData.cost === null ? 1 : 0.55
                Text {
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    text: up.modelData.key + "  " + up.modelData.name
                    color: win.ink
                    font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
                }
                Text {
                    x: 150; anchors.verticalCenter: parent.verticalCenter
                    text: up.modelData.what
                    color: win.inkSoft
                    font.family: uiFont; font.pixelSize: 13
                }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Row {
                        spacing: 3
                        anchors.verticalCenter: parent.verticalCenter
                        Repeater {
                            model: up.modelData.max
                            delegate: Rectangle {
                                required property int index
                                width: 9; height: 9; radius: 2
                                color: index < up.modelData.level ? win.amber : "transparent"
                                border.color: win.amber
                            }
                        }
                    }
                    Text {
                        width: 64
                        horizontalAlignment: Text.AlignRight
                        text: up.modelData.cost === null ? "max" : up.modelData.cost + " scrap"
                        color: up.modelData.affordable ? win.amber : win.inkSoft
                        font.family: uiFont; font.pixelSize: 13; font.weight: Font.DemiBold
                    }
                }
                MouseArea {
                    id: upMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: view.buyUpgrade(up.index)
                }
            }
        }
        Text {
            visible: !!card.c.hint
            width: body.width
            wrapMode: Text.WordWrap
            text: card.c.hint || ""
            color: win.inkSoft
            font.family: uiFont; font.pixelSize: 13; font.italic: true
        }
        Text {
            text: card.c.prompt || ""
            color: win.amber
            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
            font.letterSpacing: 1; font.capitalization: Font.AllUppercase
        }
    }
}
