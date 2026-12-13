# Set up the default voice companion

Review the plugin checkout first: its UI and setup scripts run as your user.
Enabling the plugin does not install the companion. End voice and close audio
checks, then right-click the bar icon → **Set up or update companion**.

1. Choose **GPT Live** to keep existing settings, or add a local option below.
   **Check & preview** checks prerequisites and runs the installer in preview
   mode. It does not contact the Gateway, open audio or call systemd.
2. **Apply this plan** rechecks the preview and runs the regular installer.
   It stops the default companion, writes user files and backups, reloads user
   units and leaves the service stopped. No force, shortcut, package, model,
   login startup or OpenClaw credential changes. Review file-by-file with
   `python3 install.py` if needed. Do not edit or update concurrently.
3. **Start & connect** separately requests `systemctl --user start openclaw-voice.service`.
   The companion connects to the configured Gateway; normal pairing may be
   required. Use **Check setup** to check connection and provider readiness.
   Start does not prove readiness or open the microphone. Launching voice or
   arming standby **does** open audio.

## Prerequisites and fixes

- Use a graphical Linux session with user systemd, Node.js 22+ on PATH
  (also meet your SDK's requirements), system Python 3, PipeWire with
  PulseAudio support, `pactl` (libpulse), python-gobject, gst-plugins-base,
  gst-plugins-good, gst-plugins-bad and libnice. Retry
  `/usr/bin/python3 -B native/audio.py --check` for plugin problems.
- Configure [OpenClaw](../README.md#requirements) separately, including
  authentication and ChatGPT OAuth for live Talk. The companion parses JSON
  (normally `~/.openclaw/openclaw.json`). Ensure any environment references
  and XDG paths work for both the desktop and user service.
- Setup looks for `dist/plugin-sdk/gateway-runtime.js` under
  `~/.local/share/openclaw-node/node_modules/openclaw`, next to the resolved
  `openclaw` CLI and under the Node prefix's `lib/node_modules/openclaw`.
  A configured `gatewaySdk` takes precedence. Use only trusted installations:
  preview checks file presence, not code, provenance or SDK compatibility.
  Start loads the SDK.
- Setup creates `$XDG_CONFIG_HOME/openclaw-voice/config.json` (default
  `~/.config/openclaw-voice/config.json`, mode 0600) **only** for non-default
  SDK discovery or requested local settings. It never rewrites an existing
  file. If blocked, manually merge just the missing keys into your private
  JSON, preserving other settings. Use an absolute SDK file path for
  `gatewaySdk`; do not copy credentials. Use absolute, non-symlink installation
  paths. See [recovery](REMOVAL.md) for conflicts or interrupted installs.
  Config is separate from installer backups and survives removal.

## Optional local speech

**Dictate & Review** adds `"dictation":{"provider":"superwhisper","model":"offline_lite"}`.
Provision Wayland, GTK4, bubblewrap, Superwhisper and its Offline Lite assets
[as described in the README](../README.md). **Local Voice Assistant** adds
the same setting plus `"localAssistant":true`. Supply Piper under
`$XDG_DATA_HOME/openclaw-voice-models/piper/` (default data root:
`~/.local/share`): executable `runtime/bin/python`, `voice.onnx` and
`voice.onnx.json`. Preview checks prerequisites, not recognition or playback.
These options do not disable live Talk. Sending reviewed text to OpenClaw
can involve remote services, and spoken replies can be overheard.

## Command line

From the reviewed plugin directory, use the same mode for each step:

```sh
python3 -B tools/onboard.py preview live
# Read plan, then substitute its digest below.
python3 -B tools/onboard.py apply live DIGEST
# Only when ready to connect:
python3 -B tools/onboard.py start live
```

Modes: `live` (default), `dictate`, `assistant`. Each command returns one JSON
line with `ok`, `message`, `plan` and `digest`; failures exit 1. Preview again
after changes. The digest detects stale installer inputs, not authenticity,
concurrent edits, changes inside dependencies or Gateway readiness.

## Local reply voice

With Piper already configured and voice idle or in Standby, right-click → Audio setup.
Download an optional voice (~63 MB from Hugging Face), then choose Use.
Both model and config are SHA-256 checked. Original voice restores the
existing voice.onnx choice without deleting anything. Selection lives in
the Piper directory and applies to the next synthesized reply across
instances sharing that directory. It does not change GPT Live or send text
to the download host. Review [model terms](../CREDITS.md) first.
Spoken output removes common Markdown markers and expands °C and °F;
displayed chat is unchanged.
