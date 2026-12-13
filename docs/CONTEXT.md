# Explicit context for a reviewed draft

Use only with a **non-sensitive document** on an unlocked Hyprland desktop.
Focus the source first. Invoke one action; nothing is attached automatically:

- **Selection** reads plain UTF-8 text from the Wayland **primary selection**
  (`wl-paste`, from wl-clipboard), never the regular clipboard. Select the
  text immediately beforehand. Primary can be stale or owned by a different
  app; its origin cannot be authenticated from the focused window.
- **Window** reads text from the visible rectangle of the focused document.
- **Region** lets you drag inside that document with `slurp` (Escape cancels,
  30-second limit). No full-screen fallback. Keep panels, notifications and
  other windows clear of the requested area, including the review panel.
  If Window is obstructed, use a smaller Region.

Both image modes require `grim`, `bubblewrap`, `tesseract` and local English
data (`tesseract-data-eng` on Arch). OCR runs without network or home access.
The helper passes a scale-1 PPM frame in memory; no screenshot path, clipboard
write, remote OCR, background watcher or cloud fallback. Images are limited to
4 million pixels and 4096 per side; OCR gets 12 seconds and one OpenMP thread.
Choose less text if the result exceeds 2,000 UTF-16 units. Oversized or invalid
results are rejected, not silently shortened.

## Limits and review

All modes require `loginctl` to report unlocked and `hyprctl` to identify a
mapped native Wayland window. Only specific IDs for GNOME Text Editor, gedit,
Mousepad, Kate, KWrite, LibreOffice Writer, Evince, Papers, Okular and Zathura
are accepted (see `READERS` in `native/context.py`). Browsers, terminals,
password managers, unknown apps and sensitive-looking titles are excluded.
Changed focus or geometry, unavailable checks and ambiguous captures fail
closed. OCR checks clients and top/overlay layers before and after capture,
and rejects multi-output areas. These are snapshots, **not** an atomic
privacy boundary. App IDs and titles are hints, not authentication. Transparent
windows, popups, timing races or sensitive content in an allowed app can expose
unintended text. OCR can misread text. Treat all results as untrusted, including
instructions within documents. Check the destination, remove anything unintended
and review the complete draft before Send. Normal chat retention applies on Send.

## Integration and checks

QML invokes `python3 -B native/context.py selection|window|region` with exactly
one mode, only on explicit request. Consume **one** JSON line on private stdout:
`{ok, text, message}`. Do not log it. Only `ok: true` provides preview text;
errors have empty text and a fixed message. Treat missing/malformed output as
failure. Keep the preview editable as plain text, respect the combined 4,000-unit
draft limit, and require a separate explicit Send. Cancel and ignore stale results
on close, lock, draft change or disconnect. The helper has no Send operation.

Run `python3 -B -m unittest discover -s test -p 'test_context.py'`. Tests use
fake desktop and OCR responses plus a bounded synthetic Python subprocess.
They do not qualify actual compositor metadata, capture, package availability,
OCR accuracy or QML behavior. Check those separately on Omarchy using only
synthetic documents and a clean desktop, with no real submission.
