"""One-shot local dictation. No desktop, network or personal configuration in the decoder."""
import io
import os
from pathlib import Path
import subprocess
import wave


def model_path(model):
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
            '--proc', '/proc', '--tmpfs', '/tmp', '--dir', '/tmp/home', '--chdir', '/tmp',
            '--ro-bind', str(source), '/tmp/home/.local/share/voxtype/models/' + name,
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


def transcript(output):
    header, separator, draft = output.decode('utf-8').strip().partition('\n\n')
    if not separator or not header.startswith('Loading audio file:') or 'Processing ' not in header:
        raise ValueError('No transcript')
    draft = draft.strip()
    if not draft or len(draft) > 4000 or '\x00' in draft:
        raise ValueError('Invalid transcript')
    return draft
