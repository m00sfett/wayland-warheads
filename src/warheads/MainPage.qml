import QtQuick

// The main options page: one row per option or action.
// Reads `win` and `view` from main.qml.

Column {
    id: page
    width: parent.width
    spacing: 4
    visible: view.menuPage === "main"

    Repeater {
        model: view.menuPage === "main" ? view.menuModel : []
        delegate: Rectangle {
            id: row
            required property var modelData
            required property int index
            readonly property bool current: view.menuRow === index
            readonly property bool isAction: ["new", "quit", "controls", "players"].indexOf(modelData.key) >= 0
            width: page.width
            height: 40
            radius: 7
            color: current ? win.well : "transparent"

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                onEntered: view.setMenuRow(row.index)
                onClicked: {
                    if (row.modelData.key === "new") view.newMatch()
                    else if (row.modelData.key === "quit") view.requestQuit()
                    else if (row.modelData.key === "controls") view.openControls()
                    else if (row.modelData.key === "players") view.openPlayers()
                }
                cursorShape: row.isAction ? Qt.PointingHandCursor : Qt.ArrowCursor
            }

            Text {
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                text: row.modelData.label
                color: row.current ? win.amber : (row.isAction ? win.ink : win.inkSoft)
                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
            }
            Text {
                x: 112
                anchors.verticalCenter: parent.verticalCenter
                visible: row.modelData.nextRound && (win.hud.pending || []).indexOf(row.modelData.key) >= 0
                text: row.modelData.pendingText
                color: win.amber
                font.family: uiFont; font.pixelSize: 11; font.weight: Font.DemiBold
                font.letterSpacing: 1; font.capitalization: Font.AllUppercase
            }

            // segmented choices
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                visible: row.modelData.choices.length > 0
                Repeater {
                    model: row.modelData.choices
                    delegate: Rectangle {
                        id: seg
                        required property var modelData
                        readonly property bool on: win.opts[row.modelData.key] === modelData.value
                        width: Math.max(62, segText.implicitWidth + 22)
                        height: 30; radius: 6
                        color: on ? win.amber : (segMouse.containsMouse ? win.wellHover : "#22180f")
                        Text {
                            id: segText
                            anchors.centerIn: parent
                            text: seg.modelData.text
                            color: seg.on ? win.bedrock : win.ink
                            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        MouseArea {
                            id: segMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: view.setMenuRow(row.index)
                            onClicked: view.setOption(row.modelData.key, seg.modelData.value)
                        }
                    }
                }
            }

            // volume
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                spacing: 12
                visible: row.modelData.key === "volume"
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: win.opts.mute ? "Muted" : win.opts.volume + "%"
                    color: win.ink
                    font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                    font.features: { "tnum": 1 }
                }
                Item {
                    id: track
                    width: 220; height: 30
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width; height: 6; radius: 3
                        color: "#0e0905"; border.color: "#3b2a1c"
                        Rectangle {
                            height: parent.height; radius: 3
                            width: parent.width * win.opts.volume / 100
                            color: win.opts.mute ? win.inkSoft : win.amber
                        }
                    }
                    Rectangle {
                        width: 16; height: 16; radius: 8
                        anchors.verticalCenter: parent.verticalCenter
                        x: (parent.width - width) * win.opts.volume / 100
                        color: win.ink
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        function setFrom(mx) {
                            view.setOption("volume", Math.round(Math.max(0, Math.min(1, mx / width)) * 100))
                        }
                        onPressed: (m) => setFrom(m.x)
                        onPositionChanged: (m) => { if (pressed) setFrom(m.x) }
                        onEntered: view.setMenuRow(row.index)
                    }
                }
                Rectangle {
                    width: muteText.implicitWidth + 22; height: 30; radius: 6
                    color: win.opts.mute ? win.amber : (muteMouse.containsMouse ? win.wellHover : "#22180f")
                    Text {
                        id: muteText
                        anchors.centerIn: parent
                        text: "Mute  M"
                        color: win.opts.mute ? win.bedrock : win.ink
                        font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                    }
                    MouseArea {
                        id: muteMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: view.setOption("mute", !win.opts.mute)
                    }
                }
            }

            Text {
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                visible: row.isAction && row.current
                text: "Enter"
                color: win.inkSoft
                font.family: uiFont; font.pixelSize: 13
            }
        }
    }
}
