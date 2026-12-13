#!/usr/bin/env python3
"""Default-instance onboarding. Never forward subprocess output to the panel."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .install_files import fingerprint, validate_path
else:
    from install_files import fingerprint, validate_path

ROOT = Path(__file__).resolve().parents[1]
UNIT = 'openclaw-voice.service'
SDK = 'dist/plugin-sdk/gateway-runtime.js'
MODES = {'live': 'Live Talk', 'dictate': 'Dictate & Review (Superwhisper Offline Lite)',
         'assistant': 'Local Voice Assistant (Superwhisper Offline Lite + Piper)'}
USAGE = 'Choose preview, apply or start and live, dictate or assistant. Apply needs the preview digest.'


class Refusal(Exception):
    """Only fixed, non-sensitive messages may reach the UI."""


def check(argv, message, timeout=12):
    try:
        subprocess.run(argv, cwd=ROOT, check=True, umask=0o077, timeout=timeout, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    except (OSError, subprocess.SubprocessError):
        raise Refusal(message) from None


def safe(path):
    if not path.is_absolute() or path == Path('/') or '..' in path.parts or not str(path).isprintable() or any(
            c in str(path) for c in '"\\$%`'):
        raise Refusal('Use normal absolute paths without control or launcher expansion characters.')
    return path


def private_json(path):
    validate_path(path)
    if path.parent.exists():
        parent = path.parent.stat()
        if parent.st_uid != os.getuid() or parent.st_mode & 0o022:
            raise Refusal('Use user-owned companion config and state directories without shared write access.')
    if not path.exists():
        return None, None
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o777 != 0o600 or info.st_size > 1024 * 1024:
        raise Refusal('Check ownership and mode 0600 on companion config and installation receipt.')
    data = path.read_bytes()
    value = json.loads(data)
    if not isinstance(value, dict):
        raise Refusal('Review companion config and installation receipt JSON.')
    return value, fingerprint(data)


def provision(path, content):
    # Publish a complete 0600 file, never replace even a concurrent creation.
    try:
        validate_path(path)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
            tmp.write(content)
            tmp.flush()
            os.link(tmp.name, path)
    except (ValueError, OSError):
        raise Refusal('Companion installed; config creation failed. Check permissions and preview again.') from None


def find_sdk(home, node, settings):
    default = home / '.local/share/openclaw-node/node_modules/openclaw' / SDK
    if 'gatewaySdk' in settings:
        candidates = [safe(Path(settings['gatewaySdk']))]
    else:
        candidates = [default]
        cli = shutil.which('openclaw')
        if cli:
            candidates.append(Path(cli).resolve().parent / SDK)
        candidates.append(node.parent.parent / 'lib/node_modules/openclaw' / SDK)
    for path in candidates:
        if path.is_file():
            return safe(path), path != default
    raise Refusal('Install OpenClaw with its Gateway SDK or set gatewaySdk in companion config (docs/SETUP.md).')


def additions(mode, custom_sdk, sdk, settings):
    needed = {}
    if custom_sdk and 'gatewaySdk' not in settings:
        needed['gatewaySdk'] = str(sdk)
    if mode != 'live':
        d = settings.get('dictation', {})
        if d.get('provider') != 'superwhisper' or d.get('model', 'offline_lite') != 'offline_lite':
            needed['dictation'] = {'provider': 'superwhisper', 'model': 'offline_lite'}
        if mode == 'assistant' and settings.get('localAssistant') is not True:
            needed['localAssistant'] = True
    return needed


def dependencies(node, data, mode):
    check([node, '-e', 'process.exit(Number(process.versions.node.split(".")[0]) >= 22 ? 0 : 1)'],
          'Install Node.js 22 or newer on PATH.')
    # Use the actual parser, including OpenClaw path precedence and auth policy.
    # Do not import third-party SDK code, pair devices or contact a Gateway.
    check([node, '--input-type=module', '-e', 'import {loadConfig} from "./src/config.mjs"; await loadConfig()'],
          'Configure OpenClaw first. Check openclaw.json, auth references and companion settings (docs/SETUP.md).')
    if not shutil.which('pactl'):
        raise Refusal('Install libpulse (pactl) for PipeWire/PulseAudio device discovery.')
    check(['/usr/bin/python3', '-B', 'native/audio.py', '--check'],
          'Install python-gobject, gst-plugins-base, gst-plugins-good, gst-plugins-bad and libnice.')
    if mode == 'live':
        return
    check(['/usr/bin/python3', '-B', 'native/review.py', '--check', 'offline_lite'],
          'Check Wayland, GTK4, bubblewrap, Superwhisper and Offline Lite assets (docs/SETUP.md).')
    if mode == 'assistant':
        root = data / 'openclaw-voice-models/piper'
        if not all((root / f).is_file() for f in ('runtime/bin/python', 'voice.onnx', 'voice.onnx.json')) or not os.access(
                root / 'runtime/bin/python', os.X_OK):
            raise Refusal('Provision Piper runtime and voice.onnx with matching JSON first (docs/SETUP.md).')


def sources():
    # Match install.py inputs, including the plugin files used for build.json.
    files = [ROOT / name for name in ('install.py', 'tools/install_files.py', 'tools/onboard.py',
             'LICENSE', 'LICENSE-OMA', 'LICENSE-OPENCLAW', 'CREDITS.md', 'package.json',
             'manifest.json', 'bin/openclaw-voice')]
    for pattern in ('*.qml', '*.js', 'src/*', 'native/*'):
        files.extend(p for p in ROOT.glob(pattern) if p.is_file())
    return {str(p.relative_to(ROOT)): fingerprint(p.read_bytes()) for p in files}


def run(args):
    if not args or args[0] not in ('preview', 'apply', 'start'):
        raise Refusal(USAGE)
    action = args[0]
    apply = action == 'apply'
    if apply and len(args) == 2:
        args = ['apply', 'live', args[1]]
    mode = args[1] if len(args) > 1 else 'live'
    if mode not in MODES or (apply and (len(args) != 3 or not re.fullmatch('[0-9a-f]{64}', args[2]))) or (
            not apply and len(args) > 2):
        raise Refusal(USAGE)
    if os.environ.get('OPENCLAW_VOICE_INSTANCE', 'default') != 'default':
        raise Refusal('Setup manages only the default instance.')
    home = safe(Path.home())
    config, data, state = [safe(Path(os.environ.get('XDG_' + key + '_HOME', home / fallback)))
                           for key, fallback in [('CONFIG', '.config'), ('DATA', '.local/share'), ('STATE', '.local/state')]]
    path = config / 'openclaw-voice/config.json'
    settings, config_hash = private_json(path)
    receipt, receipt_hash = private_json(state / 'openclaw-voice/installation.json')
    systemctl = shutil.which('systemctl')
    if not systemctl:
        raise Refusal('Use a Linux desktop with user systemd.')
    executable = shutil.which('node')
    if not executable:
        raise Refusal('Install Node.js 22 or newer on PATH.')
    node = safe(Path(executable).resolve())
    dependencies(node, data, mode)
    sdk, custom = find_sdk(home, node, settings or {})
    new = additions(mode, custom, sdk, settings or {})
    if new and settings is not None:
        raise Refusal('Existing config kept. Review these settings manually in docs/SETUP.md: ' + ', '.join(new))
    installer = [sys.executable, '-B', 'install.py', '--node', node]
    check(installer, 'Installer preflight failed. Run python3 install.py to review conflicts; no forced replacement.')
    if action == 'start':
        unit = config / 'systemd/user' / UNIT
        server = data / 'openclaw-voice/src/server.mjs'
        owned = {item['path'] for item in (receipt or {}).get('files', [])}
        # Installer preflight above also checks hashes and modes against the receipt.
        if new or not {str(unit), str(server)} <= owned:
            raise Refusal('Preview and apply this setup before starting the companion.')
        check(['systemctl', '--user', 'start', UNIT],
              'Start failed. Check your user systemd session and companion status.', 35)
        return 'Start requested. Check setup for Gateway connection and pairing. Microphone not requested.', '', ''
    config_step = ('Create private config.json (0600): ' + ', '.join(new) if new else
                   'Keep existing config.json unchanged.' if settings is not None else 'Use defaults; no config.json needed.')
    plan = '\n'.join([
        MODES[mode] + ' · default instance',
        'Node 22+, OpenClaw config, SDK file and audio plugin checks passed.',
        'Stop any default companion. Install/update user files:',
        '• XDG data: openclaw-voice runtime and applications desktop entry',
        '• ~/.local/bin/openclaw-voice and user systemd unit',
        '• XDG state: installation receipt and timestamped backups',
        '• XDG config/openclaw-voice: ' + config_step,
        'Reload user units; leave stopped. No downloads, key changes, shortcuts or login startup.',
        'Separate Start connects to OpenClaw; pairing may be needed. No microphone until invoked.'
    ])
    inputs = [plan, mode, str(home), str(config), str(data), str(state), str(node), str(sdk), systemctl,
              config_hash, receipt_hash, new, sources()]
    digest = fingerprint(json.dumps(inputs, sort_keys=True).encode())
    if not apply:
        return 'Review the changes before applying.', plan, digest
    if args[2] != digest:
        raise Refusal('Setup changed. Preview again before applying.')
    check([*installer, '--apply'], 'Install incomplete. Review python3 install.py and docs/REMOVAL.md before retrying.', 90)
    if new:
        provision(path, (json.dumps(new, indent=2) + '\n').encode())
    return 'Installed and left stopped. Start separately to connect to OpenClaw.', '', ''


def main(args):
    ok = False
    plan = digest = ''
    try:
        message, plan, digest = run(args)
        ok = True
    except Refusal as error:
        message = str(error)
    except Exception:
        message = 'Setup blocked. Check private JSON, permissions and absolute, non-symlink install paths (docs/SETUP.md).'
    print(json.dumps(dict(ok=ok, message=message, plan=plan, digest=digest)))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
