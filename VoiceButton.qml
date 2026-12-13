import QtQuick
import qs.Commons as Commons

Rectangle {
  id: root
  property string label
  signal pressed()
  implicitHeight: 44
  implicitWidth: 154
  radius: 8
  activeFocusOnTab: true
  opacity: enabled ? 1 : 0.5
  color: Commons.Color.notifications.background
  border.color: activeFocus || hit.containsMouse ? Commons.Color.notifications.text : Commons.Color.notifications.border
  border.width: activeFocus ? 2 : 1
  Accessible.role: Accessible.Button
  Accessible.name: label
  Accessible.onPressAction: if (enabled) pressed()
  Keys.onReturnPressed: event => { if (!event.isAutoRepeat) pressed() }
  Keys.onSpacePressed: event => { if (!event.isAutoRepeat) pressed() }
  Text {
    anchors.centerIn: parent
    width: parent.width - 10
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    text: root.label
    elide: Text.ElideRight
    font.pixelSize: 13
    color: Commons.Color.notifications.text
  }
  MouseArea {
    id: hit
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.pressed()
  }
}
