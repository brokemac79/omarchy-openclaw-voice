"""One local reply: offline Piper synthesis and pinned output. No capture."""
import json
import os
from pathlib import Path
import subprocess
import sys

from voices import model, selected
import gi
gi.require_version('Gst', '1.0')
gi.require_version('GstApp', '1.0')
from gi.repository import Gst, GstApp
from device_binding import bind_device, device_matches

Gst.init(None)
root = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'openclaw-voice-models/piper'
python = root / 'runtime/bin/python'
synth = """
import sys
from piper import PiperVoice
voice = PiperVoice.load('/voice/' + sys.argv[1])
for chunk in voice.synthesize(sys.stdin.read()):
    if chunk.sample_rate != 22050:
        raise ValueError()
    sys.stdout.buffer.write(chunk.audio_int16_bytes)
"""


def generate(text):
    base = python.resolve().parent.parent
    args = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session',
            '--clearenv', '--setenv', 'HOME', '/tmp', '--setenv', 'LANG', 'C.UTF-8',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib',
            '--symlink', 'usr/lib', '/lib64', '--dev', '/dev', '--proc', '/proc',
            '--tmpfs', '/tmp', '--chdir', '/tmp', '--ro-bind', str(root), '/voice']
    if base != Path('/usr'):
        if not base.is_relative_to(Path.home() / '.local/share/uv/python'):
            raise ValueError()
        alias = python.readlink().parent.parent
        if alias.parent != base.parent:
            raise ValueError()
        args += ['--ro-bind', str(base), str(alias)]
    result = subprocess.run(args + ['/voice/runtime/bin/python', '-I', '-B', '-c', synth, model(selected()).name],
                            input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=40, check=True)
    if not 0 < len(result.stdout) <= 44100 * 90:
        raise ValueError()
    return result.stdout


def play(pcm, device, fake):
    sink = 'fakesink sync=false' if fake else 'pulsesink name=reply'
    pipe = Gst.parse_launch('appsrc name=src format=time caps=audio/x-raw,rate=22050,channels=1,format=S16LE,layout=interleaved ! audioconvert ! audioresample ! ' + sink)
    output = pipe.get_by_name('reply')
    if not fake:
        bind_device(output, device, Gst)
    try:
        if pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError()
        src = pipe.get_by_name('src')
        buf = Gst.Buffer.new_wrapped(pcm)
        buf.pts = 0
        buf.duration = len(pcm) * Gst.SECOND // 44100
        if src.push_buffer(buf) != Gst.FlowReturn.OK:
            raise RuntimeError()
        src.end_of_stream()
        for _ in range(950):
            msg = pipe.get_bus().timed_pop_filtered(100 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if not fake and not device_matches(output, device):
                raise RuntimeError()
            if msg:
                if msg.type != Gst.MessageType.EOS:
                    raise RuntimeError()
                return
        raise TimeoutError()
    finally:
        pipe.set_state(Gst.State.NULL)


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '--check':
        play(generate('Offline speech check.'), None, True)
        print('Local speech ready; fake sink only.')
    elif len(sys.argv) == 1:
        data = json.loads(sys.stdin.buffer.readline(16384))
        text = data['text']
        if not isinstance(text, str) or not 0 < len(text) <= 600 or not data['device']:
            raise ValueError()
        play(generate(text), data['device'], False)
    else:
        sys.exit(1)
