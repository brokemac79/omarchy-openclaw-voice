"""One-shot local dictation. No desktop, network or personal configuration in the decoder."""
import io
import json
import os
from pathlib import Path
import subprocess
import wave


LITE_FILES = ('parakeet-tdt-0.6b-v3-Q4_K_M.gguf', 'vad-v2.onnx', 'supervocab')


def model_path(model):
    if model == 'offline_lite':
        source = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'openclaw-voice-models/superwhisper'
        if not all((source / f).exists() and not (source / f).is_symlink() for f in LITE_FILES):
            raise ValueError('Offline Lite model missing')
        return source
    if model not in ('tiny.en', 'base.en', 'small.en'):
        raise ValueError('Unsupported local model')
    models = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'voxtype/models'
    name = f'ggml-{model}.bin'
    source = models / name
    if not source.is_file() or source.is_symlink():
        raise ValueError('Local model missing')
    return source


def decode(pcm, model='base.en'):
    if not 16000 <= len(pcm) <= 30 * 32000 or len(pcm) % 2:
        raise ValueError('Invalid recording length')
    source = model_path(model)
    name = source.name
    data = io.BytesIO()
    with wave.open(data, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(pcm)
    args = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
            '--clearenv', '--setenv', 'HOME', '/tmp/home', '--setenv', 'PATH', '/usr/bin',
            '--setenv', 'LANG', 'C.UTF-8', '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--dev', '/dev',
            '--proc', '/proc', '--tmpfs', '/tmp', '--dir', '/tmp/home', '--chdir', '/tmp']
    if model == 'offline_lite':
        return lite(args, source, data.getvalue())
    args += ['--ro-bind', str(source), '/tmp/home/.local/share/voxtype/models/' + name,
            '--file', '0', '/tmp/input.wav', '/usr/bin/voxtype', '-q', 'transcribe',
            '--engine', 'whisper', '/tmp/input.wav']
    # Keep model selection explicit even when multiple models exist on the host.
    fd = os.memfd_create('dictation-settings')
    try:
        os.write(fd, f'[whisper]\nmodel = "{model}"\n'.encode())
        os.lseek(fd, 0, 0)
        args[args.index('/usr/bin/voxtype'):args.index('/usr/bin/voxtype')] = [
            '--file', str(fd), '/tmp/model.toml']
        args[args.index('transcribe'):args.index('transcribe')] = ['-c', '/tmp/model.toml']
        result = subprocess.run(args, input=data.getvalue(), pass_fds=(fd,), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=75, check=True)
    finally:
        os.close(fd)
    return transcript(result.stdout)


# One daemon per draft: private tmpfs history, no host bus, GPU, network or paste.
LITE_SCRIPT = """
import json, subprocess, time
def cli(*args):
    return json.loads(subprocess.check_output(['/usr/bin/superwhisper', *args], timeout=10))
daemon = subprocess.Popen(['/usr/bin/superwhisper', 'daemon'], stdout=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL)
try:
    for i in range(50):
        time.sleep(.2)
        try:
            if not i or i % 5 == 0:
                cli('models', 'select', 'offline_lite')
            state = cli('models', 'show')
            if (state['processing'] == 'offline_lite'
                    and state['selection']['voiceModelID'] == 'parakeet-tdt-0.6b-v3-q4'
                    and any(m['value'] == 'offline_lite' and m['missing'] == [] for m in state['processingModes'])):
                break
        except (subprocess.CalledProcessError, ValueError):
            pass
    else:
        raise RuntimeError()
    if cli('transcribe', '/tmp/input.wav').get('ok') is not True:
        raise RuntimeError()
    for _ in range(240):
        time.sleep(.2)
        history = cli('history', 'list', '--limit', '2')
        if history['total']:
            print(json.dumps(history))
            break
finally:
    daemon.terminate()
"""


def lite(args, source, wav):
    args += ['--ro-bind', '/opt/superwhisper', '/opt/superwhisper',
             '--dir', '/tmp/run', '--setenv', 'XDG_RUNTIME_DIR', '/tmp/run']
    for name in LITE_FILES:
        args += ['--ro-bind', str(source / name), '/tmp/home/.local/share/superwhisper/models/' + name]
    args += ['--file', '0', '/tmp/input.wav', '/usr/bin/python3', '-I', '-c', LITE_SCRIPT]
    result = subprocess.run(args, input=wav, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=75, check=True)
    return lite_text(json.loads(result.stdout))


def lite_text(history):
    if history['total'] != 1 or len(history['items']) != 1:
        raise ValueError('Ambiguous result')
    meta = history['items'][0]['metadata']
    flags = meta['linux']
    text = meta.get('rawResult')
    if (flags['cloudCombined'] is not False or flags['delivery'] != 'none' or flags['error'] is not None
            or not isinstance(text, str) or not text.strip() or len(text) > 4000 or '\x00' in text):
        raise ValueError('Invalid offline result')
    return text.strip()


def transcript(output):
    header, separator, draft = output.decode('utf-8').strip().partition('\n\n')
    if not separator or not header.startswith('Loading audio file:') or 'Processing ' not in header:
        raise ValueError('No transcript')
    draft = draft.strip()
    if not draft or len(draft) > 4000 or '\x00' in draft:
        raise ValueError('Invalid transcript')
    return draft
