"""One explicit local context preview for the review editor, never a send."""
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
import unicodedata


# Exact Hyprland app IDs, not titles or substring matches.
READERS = {
    'org.gnome.texteditor', 'org.gnome.gedit', 'gedit', 'mousepad',
    'org.kde.kate', 'org.kde.kwrite', 'libreoffice-writer',
    'org.gnome.evince', 'org.gnome.papers', 'org.kde.okular', 'org.pwmt.zathura',
}
PRIVATE = re.compile(r'password|passphrase|private|incognito|keyring|secret|vault|'
                     r'credential|authenticator|\.env\b|\.pem\b|id_rsa|id_ed25519', re.I)
BLOCKED = 'Focus a supported non-sensitive document window and try again.'
CHANGED = 'Desktop changed or locked. Try again.'
OBSCURED = 'Choose an unobstructed area inside the focused document.'
SMALLER = 'Choose a smaller area or shorter selection.'
UNAVAILABLE = 'Context unavailable. Check local tools and permissions.'
MAX_PIXELS = 4_000_000
MAX_TEXT = 2000


class Refused(Exception):
    """Only fixed, local messages may be returned."""


def run(tool, *args, limit=262144, seconds=2, data=None):
    # One-shot, single-threaded Linux helper. Bound output while it is being
    # produced, not after communicate() has buffered an arbitrary selection.
    import ctypes
    import resource

    parent = os.getpid()
    libc = ctypes.CDLL(None)

    def restrict():
        # Stop slurp (or any capture) even if QML kills the helper mid-request.
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:  # PR_SET_PDEATHSIG
            os._exit(1)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))

    deadline = time.monotonic() + seconds
    raw = bytearray()
    # Keep stdout on a pipe. A small RLIMIT_FSIZE would also prevent Wayland
    # clients such as slurp from allocating their shared-memory surfaces.
    with os.fdopen(os.memfd_create('context'), 'w+b') as source:
        if data is not None:
            source.write(data)
            source.seek(0)
        with subprocess.Popen(['/usr/bin/' + tool, *args], preexec_fn=restrict,
                              stdin=source if data is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not select.select([child.stdout], [], [], remaining)[0]:
                        raise subprocess.TimeoutExpired(tool, seconds)
                    chunk = os.read(child.stdout.fileno(), min(65536, limit + 1 - len(raw)))
                    if not chunk:
                        break
                    raw.extend(chunk)
                    if len(raw) > limit:
                        raise Refused(SMALLER)
                code = child.wait(timeout=max(0, deadline - time.monotonic()))
            finally:
                if child.poll() is None:
                    child.kill()
    if code:
        if tool == 'slurp':
            raise Refused('Region cancelled or unavailable.')
        raise Refused(UNAVAILABLE)
    return bytes(raw)


def desktop(query):
    return json.loads(run('hyprctl', '-j', query))


def unlocked():
    if run('loginctl', 'show-session', 'auto', '-p', 'LockedHint', '--value', limit=64).strip() != b'no':
        raise Refused(CHANGED)


def rect(values):
    x, y, w, h = values
    if (any(type(n) is not int or abs(n) > 65535 for n in values) or w <= 0 or h <= 0):
        raise Refused(OBSCURED)
    return x, y, w, h


def bounds(client):
    x, y = client['at']
    w, h = client['size']
    return rect((x, y, w, h))


def focused():
    client = desktop('activewindow')
    if (not client or client.get('mapped') is not True or client.get('hidden') is not False
            or client.get('xwayland') is not False
            or not re.fullmatch(r'0x[0-9a-fA-F]+', client.get('address', ''))
            or type(client.get('pid')) is not int or client['pid'] <= 0
            or type(client.get('monitor')) is not int or client['monitor'] < 0
            or client.get('class') != client.get('initialClass')
            or client['class'].lower() not in READERS
            or any(not client.get(k) or PRIVATE.search(client[k]) for k in ('title', 'initialTitle'))
            or type(client['workspace']['id']) is not int or client['workspace']['id'] <= 0):
        raise Refused(BLOCKED)
    bounds(client)
    return client


def check_focus(client):
    current = focused()
    for key in ('address', 'pid', 'class', 'title', 'at', 'size', 'workspace', 'monitor'):
        if client[key] != current[key]:
            raise Refused(CHANGED)


def overlap(a, b):
    x, y, w, h = a
    u, v, p, q = b
    return x < u + p and u < x + w and y < v + q and v < y + h


def unobstructed(client, area):
    # grim samples composited pixels, not a private per-window buffer.
    workspace = client['workspace']['id']
    found = False
    for other in desktop('clients'):
        if other['address'] == client['address']:
            if bounds(other) != bounds(client) or other['pid'] != client['pid']:
                raise Refused(CHANGED)
            found = True
        elif other['mapped'] is not False and other['hidden'] is not True:
            if (other['workspace']['id'] == workspace or other['workspace']['id'] < 0
                    or other['pinned'] is not False) and overlap(area, bounds(other)):
                raise Refused(OBSCURED)
    if not found:
        raise Refused(CHANGED)
    monitor, = [m for m in desktop('monitors') if m['id'] == client['monitor']]
    if monitor['activeWorkspace']['id'] != workspace or monitor['specialWorkspace']['id'] != 0:
        raise Refused(CHANGED)
    # Don't sample pixels across an output boundary or an offscreen margin.
    width, height = monitor['width'], monitor['height']
    if monitor['transform'] % 2:
        width, height = height, width
    x, y, w, h = area
    if (x < monitor['x'] or y < monitor['y'] or not 0 < monitor['scale'] <= 8
            or (x + w - monitor['x']) * monitor['scale'] > width
            or (y + h - monitor['y']) * monitor['scale'] > height):
        raise Refused(OBSCURED)
    levels = desktop('layers')[monitor['name']]['levels']
    for level in ('2', '3'):  # top and overlay
        for layer in levels[level]:
            x, y, w, h = rect([layer[k] for k in ('x', 'y', 'w', 'h')])
            # Be conservative about monitor-relative vs global coordinates.
            if overlap(area, (x, y, w, h)) or overlap(area, (x + monitor['x'], y + monitor['y'], w, h)):
                raise Refused(OBSCURED)


def choose(client, region):
    left, top, width, height = bounds(client)
    if not region:
        return left, top, width, height
    raw = run('slurp', '-f', '%x,%y %wx%h', seconds=30, limit=80)
    match = re.fullmatch(rb'(-?[0-9]{1,5}),(-?[0-9]{1,5}) ([0-9]{1,5})x([0-9]{1,5})\n?', raw)
    if not match:
        raise Refused(OBSCURED)
    x, y, w, h = rect([int(n) for n in match.groups()])
    if x < left or y < top or x + w > left + width or y + h > top + height:
        raise Refused(OBSCURED)
    return x, y, w, h


def capture(client, region):
    area = choose(client, region)
    x, y, w, h = area
    if w > 4096 or h > 4096 or w * h > MAX_PIXELS:
        raise Refused(SMALLER)
    unobstructed(client, area)
    unlocked()
    check_focus(client)
    image = run('grim', '-s', '1', '-g', f'{x},{y} {w}x{h}', '-t', 'ppm', '-',
                limit=3 * w * h + 64, seconds=5)
    check_focus(client)
    unobstructed(client, area)
    unlocked()
    # Only accept the exact raw image frame, never Tesseract's file-list input.
    header = re.match(rb'P6\s+([0-9]{1,4})\s+([0-9]{1,4})\s+255\s', image)
    if (not header or tuple(map(int, header.groups())) != (w, h)
            or len(image) != header.end() + 3 * w * h):
        raise Refused(UNAVAILABLE)
    return run('bwrap', '--unshare-all', '--die-with-parent', '--new-session',
               '--clearenv', '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'OMP_THREAD_LIMIT', '1',
               '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib',
               '--symlink', 'usr/lib', '/lib64', '--dev', '/dev', '--proc', '/proc',
               '--tmpfs', '/tmp', '--chdir', '/tmp', '/usr/bin/tesseract', 'stdin', 'stdout',
               '-l', 'eng', data=image, limit=8192, seconds=12)


def preview(args):
    if len(args) != 1 or args[0] not in ('selection', 'window', 'region'):
        raise Refused('Choose selection, window or region.')
    unlocked()
    client = focused()
    if args[0] == 'selection':
        raw = run('wl-paste', '--primary', '--no-newline', '--type', 'text/plain', limit=8192)
    else:
        raw = capture(client, args[0] == 'region')
    check_focus(client)
    unlocked()
    value = raw.decode('utf-8').replace('\r\n', '\n')
    if len(value.encode('utf-16-le')) > 2 * MAX_TEXT:
        raise Refused(SMALLER)
    if not value.strip() or any(unicodedata.category(c) in ('Cc', 'Cf') and c not in '\n\t' for c in value):
        raise Refused('No usable plain text found.')
    return value.strip()


def main(args):
    try:
        value = preview(args)
        result = dict(ok=True, text=value, message='Check and edit the context before Send.')
    except Refused as error:
        result = dict(ok=False, text='', message=str(error))
    except Exception:
        result = dict(ok=False, text='', message=UNAVAILABLE)
    print(json.dumps(result))


if __name__ == '__main__':
    main(sys.argv[1:])
