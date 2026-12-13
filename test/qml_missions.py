"""Actual Omarchy Missions UI with synthetic socket responses. No devices or Gateway."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading

source = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='missions-') as tmp:
    root = Path(tmp)
    for module in ('Commons', 'Ui', 'services'):
        (root / module).symlink_to(Path('/usr/share/omarchy/shell') / module, target_is_directory=True)
    for name in ['VoiceControls.qml','VoiceButton.qml','SetupWizard.qml','DestinationPicker.qml','ActionCards.qml','Instance.js']:
        shutil.copyfile(source / name, root / name)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(root / 'fixture.sock'))
    server.listen()
    received = []

    def simulate():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn, conn.makefile('rb') as stream:
                data = json.loads(stream.readline())
                op = data['command']
                received.append(op)
                token = data.get('missionToken')
                if op == 'mission-list':
                    cards = [dict(id=1, title='Fixture', token='local', phase='reply', elapsed=64,
                                  text='Reply received', answer='<b>Example</b>' if token == 'local' else '')]
                    result = dict(ok=True, cards=cards)
                else:
                    assert token == 'local'
                    if op == 'mission-dismiss':
                        result = dict(ok=True, cards=[])
                    elif op == 'mission-speak':
                        conn.sendall(b'{"phase":"speaking","destination":"Fixture"}\n')
                        assert not stream.readline()
                        continue
                    else:
                        assert op == 'mission-follow'
                        conn.sendall(b'{"phase":"editing","destination":"Fixture","text":""}\n')
                        assert json.loads(stream.readline()) == {'action':'send','text':'Next question'}
                        result = dict(ok=True, outcome='accepted')
                conn.sendall((json.dumps(result)+'\n').encode())

    threading.Thread(target=simulate,daemon=True).start()
    (root / 'shell.qml').write_text('''import QtQuick
import Quickshell
ShellRoot {
  VoiceControls {
    id: panel
    configured: true; current: true; reviewPath: PATH
    voiceState: ({status:"idle",companionVersion:"0.7.0",review:{local:true,typed:true,missions:[{id:1,phase:"reply"}]}})
  }
  function find(item, name) {
    if (item.objectName === name || item.label === name) return item
    for (let child of item.children) {
      const result = find(child,name)
      if (result) return result
    }
    return null
  }
  property int step: 0
  Timer {interval: 300; repeat: true; running: true; onTriggered: {
    const get = name => find(panel.contentItem,name)
    const click = name => {const btn=get(name); if(!btn || !btn.enabled || !btn.visible) throw Error(name); btn.pressed()}
    console.log("STAGE",step,panel.cards.length,panel.draftPhase)
    if (step === 0) panel.visible=true
    else if (step === 1) {
      if (!panel.cards.length) return
      if (panel.elapsed(panel.cards[0]) !== "1m 4s") throw Error("elapsed")
      click("Read reply")
    } else if (step === 2) {
      if (get("missionAnswer").text !== "<b>Example</b>") return
      click("Speak reply")
    } else if (step === 3) {
      if (panel.draftPhase !== "speaking") return
      panel.discard()
    } else if (step === 4) {
      if (!panel.cards.length) return
      click("Follow up")
    } else if (step === 5) {
      if (panel.draftPhase !== "editing") return
      if (!get("inlineText").text.includes("Fixture") || panel.validText) throw Error("follow-up reference")
      get("inlineText").text="Next question"; panel.advance()
    } else if (step === 6) {
      if (!panel.cards.length || panel.drafting) return
      click("Dismiss")
    } else if (step === 7) {
      if (panel.cards.length) return
      panel.visible=false; console.log("MISSIONS_PASS");Qt.quit()
    }
    step++
  }}
}'''.replace('PATH', json.dumps(str(root / 'fixture.sock'))))
    try:
        run = subprocess.run(['quickshell','--path',str(root / 'shell.qml'),'--no-color'],
                             capture_output=True, text=True, timeout=8)
    except subprocess.TimeoutExpired as error:
        print(error.stdout, error.stderr)
        raise
    finally:
        server.close()
    assert 'MISSIONS_PASS' in run.stdout + run.stderr, run.stdout + run.stderr
    assert [v for v in received if v != 'mission-list'] == ['mission-speak','mission-follow','mission-dismiss']
    print('PASS inline Missions: elapsed time, literal answer, speech/close, follow-up Send and Dismiss.')
