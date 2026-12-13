"""Exercise the real picker in Standby, with no network, service or audio."""
from pathlib import Path
import shutil
import subprocess
import tempfile

with tempfile.TemporaryDirectory(prefix='voice-picker-') as tmp:
    root = Path(tmp)
    for module in ('Commons', 'Ui', 'services'):
        (root / module).symlink_to(Path('/usr/share/omarchy/shell') / module, target_is_directory=True)
    shutil.copyfile(Path(__file__).resolve().parents[1] / 'AudioPanel.qml', root / 'AudioPanel.qml')
    (root / 'native').mkdir()
    (root / 'native/voices.py').write_text("""
import sys,json
action,name=sys.argv[1:]
assert (action,name) in [('list','default'),('download','cori'),('select','cori')]
print(json.dumps(dict(ok=True, active=name if action=='select' else 'default',
                      installed=['default'] if action=='list' else ['default','cori'])))
""")
    (root / 'shell.qml').write_text('''import QtQuick
import Quickshell
ShellRoot {
  AudioPanel {
    id: panel
    configured: true; current: true
    voiceState: ({status:"standby", review:{local:true}, audio:{canSelect:false}})
  }
  function find(item, name) {
    if (item.objectName === name) return item
    for (let child of item.children) {
      const result = find(child,name)
      if (result) return result
    }
    return null
  }
  property int step: 0
  Timer { interval: 250; repeat: true; running: true; onTriggered: {
    if (step === 0) { panel.visible = true; step++; return }
    const button = find(panel.contentItem, "voice-cori")
    const original = find(panel.contentItem, "voice-default")
    if (!panel.voices.ok) return
    if (step < 5 && (panel.inputSelector.enabled || panel.outputSelector.enabled)) throw Error("Device controls unlocked")
    if (step === 1 && button.enabled && !original.enabled && button.text.includes("Download")) {
      button.clicked(); step++
    } else if (step === 2 && button.enabled && button.text.includes("Use")) {
      button.clicked(); step++
    } else if (step === 3 && !button.enabled && original.enabled && panel.voices.active === "cori") {
      panel.voiceState = ({status:"listening",review:{local:true},audio:{canSelect:false}})
      step++
    } else if (step === 4 && !original.enabled) {
      panel.voiceState = ({status:"idle",review:{local:true},audio:{canSelect:true}})
      step++
    } else if (step === 5 && original.enabled && panel.inputSelector.enabled) {
      console.log("PICKER_PASS"); Qt.quit()
    }
  } }
}''')
    run = subprocess.run(['quickshell','--path',str(root / 'shell.qml'),'--no-color'],
                         capture_output=True, text=True, timeout=9)
    assert 'PICKER_PASS' in run.stdout + run.stderr, run.stdout + run.stderr
    print('PASS Standby download/select, device lock, active call exclusion and idle recovery.')
