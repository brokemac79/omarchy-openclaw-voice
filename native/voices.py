"""Optional Piper voices. No network during lookup, selection or playback."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

ROOT = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'openclaw-voice-models/piper'
REV = '787e2bde51f316fdd6727dbe37b765f37c766413'
VOICES = {
    'cori': ('GB', '2e0a55e140de672aa19b182602b407607bd2e6c35fc6020c0b1516053c02e995',
             '7204f5ead17759278419129290e51ebb414f09f7ac6cd0e567532592956bbbac'),
    'ryan': ('US', '33b53106e049f68a51f014e4fa10bf5a04e0f7d6668692dc05228cc4554c1d71',
             'd29061675e660113d51f81650e922134d94cab750271f9ce2bcb05121f925a60'),
}


def model(name):
    if name == 'default':
        return ROOT / 'voice.onnx'
    if name not in VOICES:
        raise ValueError()
    return ROOT / (name + '-medium.onnx')


def pair(name):
    path = model(name)
    return path, path.with_suffix('.onnx.json')


def present(name):
    return all(p.is_file() and not p.is_symlink() for p in pair(name))


def selected():
    try:
        name = (ROOT / 'selected-voice').read_text().strip()
    except FileNotFoundError:
        return 'default'
    model(name)
    return name


def install(name):
    country, *hashes = VOICES[name]
    url = (f'https://huggingface.co/rhasspy/piper-voices/resolve/{REV}/en/en_{country}/'
           f'{name}/medium/en_{country}-{name}-medium.onnx')
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        for path, suffix, expected, limit in zip(pair(name), ('', '.json'), hashes, (80000000, 1000000)):
            tmp = Path(directory) / path.name
            digest = hashlib.sha256()
            with urlopen(url + suffix, timeout=20) as stream, tmp.open('xb') as out:
                while chunk := stream.read(131072):
                    limit -= len(chunk)
                    if limit < 0:
                        raise ValueError()
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError()
        for path in pair(name):
            if path.exists() or path.is_symlink():
                raise FileExistsError()
        first, second = pair(name)
        os.link(Path(directory) / first.name, first)
        try:
            os.link(Path(directory) / second.name, second)
        except OSError:
            first.unlink()
            raise


def run(action, name='default'):
    if action == 'download':
        install(name)
    elif action == 'select':
        if not present(name):
            raise ValueError()
        if name != 'default':
            for path, expected in zip(pair(name), VOICES[name][1:]):
                with path.open('rb') as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
                        raise ValueError()
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            new = Path(directory) / 'selected-voice'
            new.write_text(name)
            new.replace(ROOT / 'selected-voice')
    elif action != 'list':
        raise ValueError()
    return dict(ok=True, active=selected(), installed=[n for n in ('default', *VOICES) if present(n)])


if __name__ == '__main__':
    import sys
    try:
        print(json.dumps(run(*sys.argv[1:])))
    except Exception:
        print(json.dumps(dict(ok=False)))
        sys.exit(1)
