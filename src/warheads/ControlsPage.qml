import QtQuick

// The controls page: key bindings per action.
// Reads `win` and `view` from main.qml.

Column {
    id: page
    width: parent.width
    spacing: 4
    visible: view.menuPage === "controls"

    Repeater {
        model: view.menuPage === "controls" ? view.controlsModel : []
        delegate: Rectangle {
            id: crow
            required property var modelData
            required property int index
            readonly property bool current: view.controlsRow === index
            readonly property bool grabbing: view.capturing === modelData.action
            width: page.width
            height: 36
            radius: 7
            color: current ? win.well : "transparent"
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                onEntered: view.setControlsRow(crow.index)
            }
            Text {
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                text: crow.modelData.label
                color: crow.current ? win.amber : win.inkSoft
                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
            }
            Row {
                anchors.right: parent.right
                anchors.rightMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Repeater {
                    model: crow.modelData.keys
                    delegate: Rectangle {
                        id: chip
                        required property var modelData
                        height: 28; radius: 6
                        width: chipText.implicitWidth + 40
                        color: chipMouse.containsMouse ? win.wellHover : "#22180f"
                        border.color: win.seam
                        Text {
                            id: chipText
                            x: 11
                            anchors.verticalCenter: parent.verticalCenter
                            text: chip.modelData.name
                            color: win.ink
                            font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        Item {   // remove cross
                            anchors.right: parent.right; anchors.rightMargin: 9
                            anchors.verticalCenter: parent.verticalCenter
                            width: 10; height: 10
                            opacity: chipMouse.containsMouse ? 1 : 0.55
                            Rectangle { anchors.centerIn: parent; width: 12; height: 1.6; radius: 1; rotation: 45; color: win.inkSoft }
                            Rectangle { anchors.centerIn: parent; width: 12; height: 1.6; radius: 1; rotation: -45; color: win.inkSoft }
                        }
                        MouseArea {
                            id: chipMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: view.setControlsRow(crow.index)
                            onClicked: view.removeKey(crow.modelData.action, chip.modelData.code)
                        }
                    }
                }
                Rectangle {   // add / waiting for a key
                    id: addBtn
                    height: 28; radius: 6
                    width: addText.implicitWidth + 22
                    color: crow.grabbing ? win.amber : (addMouse.containsMouse ? win.wellHover : "transparent")
                    border.color: crow.grabbing ? win.amber : win.seam
                    Text {
                        id: addText
                        anchors.centerIn: parent
                        text: crow.grabbing ? "Press a key · Esc cancels" : "Add key"
                        color: crow.grabbing ? win.bedrock : win.inkSoft
                        font.family: uiFont; font.pixelSize: 14; font.weight: Font.DemiBold
                    }
                    SequentialAnimation on opacity {
                        running: crow.grabbing
                        loops: Animation.Infinite
                        onRunningChanged: if (!running) addBtn.opacity = 1
                        NumberAnimation { from: 1; to: 0.6; duration: 500; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 0.6; to: 1; duration: 500; easing.type: Easing.InOutSine }
                    }
                    MouseArea {
                        id: addMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onEntered: view.setControlsRow(crow.index)
                        onClicked: view.startCapture(crow.modelData.action)
                    }
                }
            }
        }
    }
    Repeater {
        model: view.menuPage === "controls" ? [{ label: "Reset to defaults", act: "reset" },
                                               { label: "Back", act: "back" }] : []
        delegate: Rectangle {
            id: arow
            required property var modelData
            required property int index
            readonly property int rowIndex: view.controlsModel.length + index
            readonly property bool current: view.controlsRow === rowIndex
            width: page.width
            height: 36
            radius: 7
            color: current ? win.well : "transparent"
            Text {
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                text: arow.modelData.label
                color: arow.current ? win.amber : win.ink
                font.family: uiFont; font.pixelSize: 15; font.weight: Font.DemiBold
            }
            Text {
                anchors.right: parent.right; anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                visible: arow.current
                text: "Enter"
                color: win.inkSoft
                font.family: uiFont; font.pixelSize: 13
            }
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onEntered: view.setControlsRow(arow.rowIndex)
                onClicked: arow.modelData.act === "reset" ? view.resetKeys() : view.closeControls()
            }
        }
    }
    Text {
        visible: view.menuPage === "controls" && view.keyNote !== ""
        topPadding: 6
        text: view.keyNote
        color: win.amber
        font.family: uiFont; font.pixelSize: 13; font.weight: Font.DemiBold
    }
}
