"""Private draft editor. Only a deliberate button press emits text to the parent."""
import json
import os
import sys
import threading
import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gst', '1.0')
gi.require_version('GstApp', '1.0')
from gi.repository import GLib, Gst, Gtk, GstApp
from device_binding import bind_device, device_matches
from local_draft import decode, model_path


class Review:
    def __init__(self, settings):
        self.settings = settings
        self.pipeline = None
        self.closed = False
        self.loop = GLib.MainLoop()
        self.window = Gtk.Window(title='OpenClaw Voice · Dictate & Review')
        self.window.set_default_size(520, 330)
        self.window.connect('close-request', lambda *_: self.close())
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ('start', 'end', 'top', 'bottom'):
            getattr(column, 'set_margin_' + side)(16)
        self.window.set_child(column)
        column.append(Gtk.Label(label='To: ' + settings['destination'], wrap=True))
        name = 'Superwhisper Offline Lite' if settings.get('model') == 'offline_lite' else 'Voxtype Whisper'
        self.status = Gtk.Label(label=name + ' · Microphone off · 30 seconds maximum', wrap=True)
        column.append(self.status)
        self.editor = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, editable=False)
        self.editor.set_input_hints(Gtk.InputHints.PRIVATE | Gtk.InputHints.NO_SPELLCHECK)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_child(self.editor)
        column.append(scroll)
        row = Gtk.Box(spacing=12)
        column.append(row)
        self.record = Gtk.Button(label='Record')
        self.send = Gtk.Button(label='Send to OpenClaw', sensitive=False)
        discard = Gtk.Button(label='Discard')
        for button, callback in [(self.record, self.toggle), (discard, self.close), (self.send, self.confirm)]:
            row.append(button)
            button.connect('clicked', lambda _, fn=callback: fn())

    def release(self):
        if self.pipeline:
            pipeline, self.pipeline = self.pipeline, None
            if pipeline.set_state(Gst.State.NULL) == Gst.StateChangeReturn.FAILURE:
                os._exit(1)

    def close(self):
        self.closed = True
        self.release()
        self.editor.get_buffer().set_text('')
        self.window.set_visible(False)
        self.loop.quit()
        return False

    def toggle(self):
        if self.pipeline:
            self.finish()
            return
        try:
            self.pcm = bytearray()
            self.pipeline = Gst.parse_launch(
                'pulsesrc name=mic ! audioconvert ! audioresample ! '
                'audio/x-raw,format=S16LE,channels=1,rate=16000 ! appsink name=out max-buffers=16')
            self.mic = self.pipeline.get_by_name('mic')
            bind_device(self.mic, self.settings['inputDevice'], Gst)
            self.sink = self.pipeline.get_by_name('out')
            self.started = time.monotonic()
            self.status.set_text('Recording locally · Finish to review')
            self.record.set_label('Finish')
            print('recording', flush=True)
            if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                raise RuntimeError()
            GLib.timeout_add(40, self.collect)
        except Exception:
            self.fail()

    def collect(self):
        if not self.pipeline:
            return False
        try:
            if self.pipeline.get_bus().pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS):
                raise RuntimeError()
            if not device_matches(self.mic, self.settings['inputDevice']):
                raise RuntimeError()
            for _ in range(16):
                sample = self.sink.try_pull_sample(0)
                if not sample:
                    break
                buffer = sample.get_buffer()
                self.pcm.extend(buffer.extract_dup(0, min(buffer.get_size(), 960000 - len(self.pcm))))
            elapsed = time.monotonic() - self.started
            if elapsed > 3 and not self.pcm:
                raise RuntimeError()
            if elapsed >= 30 or len(self.pcm) >= 960000:
                self.finish()
                return False
            return True
        except Exception:
            self.fail()
            return False

    def fail(self):
        self.release()
        self.record.set_sensitive(False)
        self.send.set_sensitive(False)
        self.pcm = bytearray()
        self.status.set_text('Microphone off · Local dictation unavailable. Discard and check setup.')
        print('failed', flush=True)
        return False

    def finish(self):
        self.release()
        self.record.set_sensitive(False)
        self.status.set_text('Microphone off · Transcribing locally…')
        print('processing', flush=True)
        threading.Thread(target=self.process, daemon=True).start()

    def process(self):
        try:
            text = decode(self.pcm, self.settings['model'])
            GLib.idle_add(self.edit, text)
        except Exception:
            GLib.idle_add(self.fail)
        finally:
            self.pcm.clear()

    def edit(self, text):
        if self.settings.get('inline'):
            print(json.dumps({'draft': text}), flush=True)
            return False
        if not self.closed:
            self.editor.get_buffer().set_text(text)
            self.editor.set_editable(True)
            self.status.set_text('Microphone off · Check the text and destination before sending.')
            self.send.set_sensitive(True)
            print('editing', flush=True)
        return False

    def confirm(self):
        buf = self.editor.get_buffer()
        text = buf.get_text(*buf.get_bounds(), False).strip()
        if not 1 <= len(text) <= 4000:
            self.status.set_text('Enter 1 to 4000 characters.')
            return
        self.send.set_sensitive(False)
        print(json.dumps({'confirmed': text}), flush=True)
        self.close()

    def inline_command(self, fd, condition):
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            return self.close()
        action = sys.stdin.readline(32)
        if action == 'record\n' and not hasattr(self, 'started'):
            self.toggle()
        elif action == 'finish\n' and hasattr(self, 'started'):
            if self.pipeline:
                self.finish()
        else:
            return self.close()
        return True

    def run(self):
        if self.settings.get('inline'):
            GLib.io_add_watch(0, GLib.IO_HUP | GLib.IO_ERR | GLib.IO_IN, self.inline_command)
            print('ready', flush=True)
            self.loop.run()
            return
        GLib.io_add_watch(0, GLib.IO_HUP | GLib.IO_ERR | GLib.IO_IN, lambda *_: self.close())
        self.window.present()
        self.loop.run()


if __name__ == '__main__':
    Gst.init(None)
    Gtk.init()
    if len(sys.argv) == 3 and sys.argv[1] == '--check':
        model_path(sys.argv[2])
        if not Gtk.init_check() or not all(os.access(p, os.X_OK) for p in ('/usr/bin/superwhisper' if sys.argv[2] == 'offline_lite' else '/usr/bin/voxtype', '/usr/bin/bwrap')):
            sys.exit(1)
        sys.exit(0)
    settings = json.loads(sys.stdin.readline(8192))
    model_path(settings['model'])
    Review(settings).run()
