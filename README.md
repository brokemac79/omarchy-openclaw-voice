# Omarchy OpenClaw Voice

**Talk to your OpenClaw agent from the Omarchy bar.** Speak live, review
a local transcript or type a question. Keep working while the companion
watches for the reply.

## Start here · 0.7 candidate

Already have OpenClaw? Check [requirements](#requirements) and review the
source first. Omarchy loads plugins with your user privileges. This command
follows **main**, not a particular marketplace snapshot or a development PR:

```sh
omarchy plugin add https://github.com/brokemac79/omarchy-openclaw-voice.git --enable
```

On a checkout containing this candidate, click the lobster with no launcher
installed, or right-click → **Set up or update companion**. Preview, apply,
then start separately. The wizard **does not** install system packages,
download models, approve pairing or enable login startup. See the
[setup guide](docs/SETUP.md) or [manual install](#install).

## Try it

- **“What does this paragraph mean?”** Open **Ask OpenClaw** or finish local
  dictation, then append a [selection or OCR excerpt](docs/CONTEXT.md) from
  a supported document. Edit or discard the preview. **Send** shares text
  with your selected agent. No automatic capture; terminals and browsers
  are excluded. Paste a reviewed excerpt yourself for other apps.
- **“Review the failing tests and suggest a fix.”** Send a reviewed draft,
  close the editor and look for a [Mission](docs/MISSIONS.md) in the bar
  controls. Read or speak the reply, follow up in the original chat, or
  dismiss that card. A reply is not proof of completion. Approvals stay in OpenClaw.
- **“What's on my schedule?”** Choose **Draft briefing** or **Spoken briefing**,
  edit the request and press Send. The spoken version uses local Piper; keep
  the panel open. Data access depends on the agent's integrations.

Right-click opens **Command Centre**. Search actions and configured
[destinations](docs/DESTINATIONS.md). Standard, Text first and Local first
change the suggested shortcut for this panel session, not security policy,
the ordinary left click or where messages go. In Dictate & Review, an exact
“Switch to Work laptop” matching a unique, ready preset offers to discard
the draft and find that target. Click the switch action to confirm. The
target is a session's configured execution context, not proof of execution.

| Mode | What leaves the desktop? |
| --- | --- |
| GPT Live | Streaming voice goes to the configured service |
| Type or Dictate & Review | Only the text you send goes to the agent |
| Local Voice Assistant | Same submitted text; local spoken reply |
| [Local model](docs/OFFLINE.md), experimental | The draft stays local; no agent tools. Companion still requires a connected Gateway |

### Controls and prerequisites

Right-click for Hold, **Start Talk · 2 min** (immediate remote conversation),
or **Arm local standby** (configured detector only). The two new actions
require a connected, idle 0.7 companion. The normal launcher still starts on
demand. End voice has its own control path. L = local standby, M = input
muted with capture still open, ● = call requested, ? = state unknown.
A missing mute acknowledgement ends voice. See [wake limits](docs/WAKE-WORD.md).

**Check setup** or `openclaw-voice setup-check` does not start the service
or reserve a voice session. It checks the default installation and asks a
running companion to read Gateway configuration and provider readiness.
The exact model is unverified until a real reservation. **Hide & clear text**
discards current captions and answers. End voice before showing future text.
The installer enables a two-second logind LockedHint poll; locked or unreadable
sessions disarm audio and hide text. Unlock does not restart audio. This is
not instantaneous and depends on the locker updating logind. Manual units
must set `OPENCLAW_VOICE_LOCK_GUARD=1` for this protection.

**Local Voice Assistant** (#33) is an optional, one-turn alternative to live Talk.
Right-click → Local Voice Assistant → Record → Finish → edit → Send.
Leave the panel open to hear the reply. Stop reply or close the panel to
silence it; submitted work can still continue. Dictate & Review stays silent.
Only audio processing is local: the selected OpenClaw agent receives text
and may use remote services. Unmatched or late replies stay in chat.

Enable with `"localAssistant": true` alongside a working dictation configuration.
Install Piper separately (tested with piper-tts 1.8.0 in a uv Python 3.12
virtual environment called `runtime` under the XDG data directory's
`openclaw-voice-models/piper/`). Place a trusted 22050 Hz single-speaker
model there as `voice.onnx` with its matching `voice.onnx.json`.
Use system Python or a standard user uv Python installation. Run
`python3 native/local_reply.py --check` to synthesize to a fake sink before
restarting the companion. No speech runtime or voice model is bundled.

**Dictate & Review** (#31) is a separate, opt-in local text draft, not a Talk
session. Merge `"dictation": {"provider":"voxtype","model":"base.en"}` into
the companion config.json and restart the companion. Requires a running,
idle standard companion with lock guard, visible text, a resolved session ID,
Wayland, PyGObject/GTK4, GStreamer App, bubblewrap and Voxtype with an installed
Whisper model (tiny.en, base.en or small.en). Alternatively select
`"dictation":{"provider":"superwhisper","model":"offline_lite"}`. For this
experimental backend install Superwhisper Linux (tested with 1.4.1) instead
of Voxtype, prepare Offline Lite models and copy only the model assets
`parakeet-tdt-0.6b-v3-Q4_K_M.gguf`, `vad-v2.onnx` and the `supervocab` folder
from its models directory into `$XDG_DATA_HOME/openclaw-voice-models/superwhisper/`
(default data root: `~/.local/share`). No models or vendor software are bundled.
A fresh isolated process reads one file per draft, without desktop insertion.
Missing prerequisites can disable the action; decoder failure never falls back
to cloud or paste. Right-click the bar icon and choose **Dictate & Review**.
The same panel shows the destination, recording controls and editable draft.
Closing it discards unsent text. The standalone `openclaw-voice review`
command still opens its own editor. Press Record,
then Finish (30s limit). Correct the draft, check the destination and explicitly
Send to OpenClaw, or Discard. To change destination discard first. Check replies
in that chat. Acceptance does not prove completion. Never automatically resend
an unknown result. D = draft, ● = recording during review.

Streaming Talk cannot guarantee draft review (#31); setting `reviewBeforeSend`
to true refuses startup rather than transmitting before confirmation. See
[request limits](docs/ACTION-PROGRESS.md) and [scope testing](docs/PERMISSIONS.md).

**v0.6.1 - voice lifecycle and privacy fixes.** This full release hardens audio
and test-tone shutdown, preserves continuing hold replies and keeps private
configuration values out of errors and audio-worker environment inheritance.
It includes the expandable answer reader, audio-device selection with a local
test tone, and keyboard/touch hold controls with configurable release behaviour.
It retains opt-in wake activation, verified readiness, independent speech/input
controls, honest action observations and explicit agent/target presets.
Companion setup and optional wake models remain manual. See [the changelog](CHANGELOG.md)
and [compatibility and limits](docs/COMPATIBILITY.md).
Find [OpenClaw Voice in the Omarchy Plugin Marketplace](https://plugins.omarchy.org/plugin.html?id=community.openclaw-voice).
Companion setup remains manual.

Talk to your OpenClaw agent through a **native Omarchy bar control and speech bubbles**.
Click the **OpenClaw lobster-and-microphone icon** to
start; repeat to stop. With wake enabled, the first click arms local Standby:
say the wake phrase and wait for Talk readiness before speaking your request.
Without wake enabled, the first click starts Talk directly. A green dot marks
an active call; amber marks an error.
Voice status and themed speech bubbles stay together at the top right, showing
your words and OpenClaw's reply as they arrive. The bottom orb is hidden by
default. The conversation display does not take keyboard focus or block clicks
on your work. Long replies show a bounded excerpt; ending a call clears the live bubbles.

The interface is adapted from **[OMA by wombatoperator and contributors](https://github.com/wombatoperator/omarchy-voice)**,
with its original MIT notice preserved. See [CREDITS.md](CREDITS.md) for the exact
source revision and changed files. This is early, independent software.

## OpenClaw compatibility — 4 November 2026

**OpenClaw 2026.10.10 contains both required Gateway fixes. Running OpenClaw main
is no longer required for these fixes.** The stable
[2026.10.10 release](https://github.com/openclaw/openclaw/releases/tag/v2026.10.10)
contains:

- [#159697: ordinary permissions for voice requests](https://github.com/openclaw/openclaw/pull/159697),
  removing the additional voice-only confirmation gate while retaining ordinary
  approvals and denials.
- [#170083: prevent immediate Talk consultation aborts](https://github.com/openclaw/openclaw/pull/170083),
  keeping a voice consultation independent of the completed connection setup.

The release tag's source and commit ancestry were checked, together with the
Gateway protocol, desktop SDK exports and native Talk/WebRTC contracts used by
this plugin. **2026.10.10 is a source-verified compatibility target; a new live
conversation or clean-install trial against that stock release has not been run.**
The existing OpenAI OAuth, voice-readiness and desktop audio requirements still
apply. See [verification evidence and installation checks](docs/COMPATIBILITY.md#openclaw-20261010-source-verification--4-november-2026).

## Screenshots

The top-right status card and both sides of the conversation:

![OpenClaw microphone icon in the Omarchy bar above a boxed Listening status and You and OpenClaw speech bubbles](docs/images/voice-conversation.png)

The lobster-and-microphone bar control, close up:

![OpenClaw lobster icon with a white microphone inside its body](docs/images/voice-bar-icon.png)

These are captures of the actual widgets with sample conversation text and a
plain background. The microphone stayed off. See [capture details](docs/images/README.md).

## How it works

The native Quickshell plugin displays state from a small local service. During
an explicit call, a native **GStreamer** worker handles microphone capture,
echo cancellation, speaker audio and WebRTC through Omarchy's PipeWire audio
server. The launcher uses a private Unix socket. No browser or local HTTP server
is required. See [the architecture decision](docs/ARCHITECTURE.md).

The bridge connects to your existing local or remote OpenClaw gateway. It requests
`gpt-live-1-codex` with `brain: agent-consult` so your selected agent supplies
tools, memory and reasoning through OpenClaw. Voice controls and approvals
remain owned by the gateway. Clicking the icon never approves a pending action.
The app has no fixed agent name. Set `sessionKey` in your private configuration
to select your own OpenClaw agent and conversation.

### Agent support

This version connects to OpenClaw. It uses OpenClaw's Gateway SDK, Talk session
API, agent consultation, authentication and ordinary tool approval routing.
`sessionKey` selects an agent within OpenClaw; it does not connect directly to
Codex CLI, Claude Code or another agent service.

The Quickshell interface and GStreamer audio components could be reused for
another backend, with their MIT attribution preserved. That would need an
adapter for the other backend's session, audio, cancellation and permission
contracts. No such adapter is included here. Speech currently uses GPT-Live
through the OpenClaw gateway's ChatGPT OAuth setup.

Speech uses the gateway's existing **ChatGPT OAuth** setup. No API key or paid
speech fallback is added. Before each call, the bridge checks the gateway's
visible configuration for an OAuth profile and rejects configured OpenAI API
keys. It cannot inspect hidden server environment variables or guarantee a
future gateway configuration. Keep the gateway's speech provider OAuth-only.
Existing agent reasoning fallbacks are preserved; a fallback can still incur
its own provider's charges even though speech uses OAuth.

The gateway's native PCM relay was evaluated but failed during startup on the
initial deployment. This version uses the working gateway-controlled WebRTC
path. It does not patch the gateway or replace its authentication.

## Requirements

- Omarchy with its Lua Hyprland configuration and Quickshell plugin system.
- Node.js 22+, Python 3 with PyGObject, GStreamer, and a user systemd session.
- GStreamer base/good/bad plugins and libnice, including `webrtcbin`,
  `webrtcdsp`, Opus and PulseAudio elements. `native/audio.py --check` checks them.
- An OpenClaw installation exposing `dist/plugin-sdk/gateway-runtime.js`, plus
  its runtime dependencies and the realtime Talk WebRTC API. Stable `2026.10.10`
  contains both required voice fixes and has source-verified contracts, as
  explained in [OpenClaw compatibility](#openclaw-compatibility--4-november-2026).
  The latest manual conversation trial used a main build labelled `2026.10.3`;
  that earlier trial is not a stock `2026.10.10` runtime test. Follow the selected
  OpenClaw/SDK release's Node runtime requirements independently of the companion.
  See [tested compatibility](docs/COMPATIBILITY.md) before installation.
- A local or remote gateway configured in `~/.openclaw/openclaw.json`, gateway
  authentication with the needed operator scopes, and working GPT-Live ChatGPT OAuth.

Existing OpenClaw credentials remain in OpenClaw's own private store. Do not
copy gateway tokens, OAuth credentials or personal configuration into this repo.

## Local and remote OpenClaw

A VPS is optional. With OpenClaw and this app on the same Omarchy machine,
`gateway.mode: "local"` selects `ws://127.0.0.1:18789` (or `gateway.port`). The app
reads the existing `gateway.auth.token` or `gateway.auth.password` for the initial
connection; OpenClaw still handles device authentication and permissions. An
explicit local mode ignores any stale remote address in the configuration.

With `gateway.mode: "remote"`, the app uses `gateway.remote.url` and that remote's
credentials or existing paired-device authentication. Older configurations with
a remote URL but no mode remain supported. A missing remote URL is an error;
the app does not silently switch agents by falling back to a local gateway.

Plain `ws://` is accepted only for `127.0.0.1`, `localhost` and `[::1]`. Other
hosts require `wss://`. Voice-session offers use HTTP on loopback and HTTPS for
secure gateways. Local OpenClaw can keep its normal loopback binding; no LAN
exposure, VPS or reverse proxy is needed. Local TLS uses `gateway.tls.enabled`
and requires a certificate trusted by Node for both WebSocket and HTTPS.

ChatGPT OAuth must be configured on whichever gateway runs your agent. Running
OpenClaw locally does **not** make GPT-Live an offline model. The same OAuth-only
voice checks and OpenClaw approval rules apply to both locations.

The app reads JSON configuration. `OPENCLAW_CONFIG_PATH`, `OPENCLAW_STATE_DIR`,
`OPENCLAW_HOME` and a local `OPENCLAW_GATEWAY_PORT` are supported when supplied to
the voice service. Local authentication can also use `OPENCLAW_GATEWAY_TOKEN` or
`OPENCLAW_GATEWAY_PASSWORD`. These local credentials are never reused for a remote
gateway. Literal secrets, `${ENV_VAR}` and environment SecretRefs are supported;
file/exec SecretRefs are rejected. A systemd service does not inherit variables
exported only in an interactive terminal. Keep any environment file private.

See [the local validation notes](docs/LOCAL-GATEWAY.md) for tested behavior and
the remaining full-conversation check.

## Install

This is one plugin, `community.openclaw-voice`, plus an explicitly installed
companion. Adding/enabling the plugin only loads its bar control and visual
children. It does not install dependencies, start a service, enroll a device or
open the microphone. Plugins run inside Omarchy's unsandboxed user shell.

The plugin can be installed directly from the repository:

```sh
omarchy plugin add https://github.com/brokemac79/omarchy-openclaw-voice
omarchy plugin enable community.openclaw-voice
```

Marketplace verification applies
to an exact commit; the ordinary add/update commands follow repository HEAD.
Review the chosen commit before setup. The root manifest includes the complete
UI; no sibling plugin folders are needed.

As an alternative to the wizard, install the companion from that same reviewed checkout inside your
Linux graphical session. First install missing dependencies through Omarchy,
using `omarchy pkg add python-gobject gst-plugins-base gst-plugins-good
gst-plugins-bad libnice`. The Python script never installs packages.

```sh
cd "$HOME/.config/omarchy/plugins/community.openclaw-voice"
python3 install.py                       # preview every planned file change
python3 install.py --apply               # install companion, leave it stopped
# If Node is outside PATH, add --node /path/to/node to both commands.
```

Configure OpenClaw and the voice options below before explicitly starting the
companion with `systemctl --user start openclaw-voice.service`. This connects to
the configured Gateway and may require ordinary device approval. Check
`openclaw-voice status` and `openclaw-voice preflight`; neither starts capture.
Clicking the bar icon or invoking the app launcher arms local Standby when
`wake.enabled` is true, or starts Talk directly when wake is disabled. Repeating
the action stops either mode; it never bypasses Standby to start Talk.
The service is not enabled at login. Installing/upgrading stops an existing
default companion and leaves it stopped; no automatic reconnect or enrollment
happens during setup.

**Shortcut replacement is optional.** To replace an existing Super+Shift+V
binding, review `python3 install.py --replace-shortcut`, then repeat with
`--apply`. Reload Hyprland manually with `hyprctl reload` after reviewing the
installed include. Without this flag, the installer leaves Hyprland unchanged,
including a shortcut opted into during an earlier installation.

Backups and an ownership receipt live under
`$XDG_STATE_HOME/openclaw-voice/` (default `~/.local/state/openclaw-voice/`).
Existing files from legacy setup or later user edits cause a refusal. Review a
preview with `--replace-existing` before consenting to replace them; originals
are retained for removal. Symlink destinations are rejected before changes.
XDG directories outside HOME are supported. Packaged Omarchy is never edited.

For upgrades, stop voice, review the plugin update, update its checkout through
Omarchy, then preview/apply the companion installer again. A plugin update alone
does not update the separately copied service. **v0.3.4 two-plugin installations
need the explicit migration in [removal and migration](docs/REMOVAL.md).**

Default dependency locations match an OpenClaw Node installation under
`~/.local/share/openclaw-node/node_modules/`. To override them, create
`~/.config/openclaw-voice/config.json` with mode `0600`:

```json
{
  "gatewaySdk": "/path/to/openclaw/dist/plugin-sdk/gateway-runtime.js",
  "python": "/usr/bin/python3",
  "sessionKey": "agent:main:main",
  "voice": "cove"
}
```

`openclawConfig`, `inputDevice` and `outputDevice` are optional. The latter two
are stable PulseAudio device names from `pactl list short sources` and
`pactl list short sinks`. The defaults use the system microphone and speakers.
**Audio setup** in the bar's voice controls provides device selection
without editing JSON, plus an explicit two-second local test tone. Saved private
preferences take precedence over those configuration defaults. Read-only JSON
discovery requires `pactl`. See [audio setup and test limits](docs/AUDIO-DEVICES.md).
**Hold to talk** provides touch and focused Space-key input, with an
optional configured global shortcut. `holdRelease` selects input mute with reply
continuation (default) or End voice on release. Capture remains open while input
is muted. See [hold controls and timing limits](docs/HOLD-TO-TALK.md).
If upgrading, replace any old browser device IDs with these native names. This integration
does not discover or control Sonos or Spotify devices.

For separate test instances, SDK binding and safe connection diagnostics, see
[separate voice instances](docs/INSTANCES.md). The updated client uses ordinary
UI pairing. Review enrollment before upgrading an existing service.

## Controls and limits

On the main branch, startup shows Connecting or Preparing voice until microphone frames, native
transport and Talk readiness are all confirmed. The compact Ready cue then
indicates when to speak. Component-specific failures show a recovery action;
reconnecting the Gateway never starts audio. See [startup readiness and timing
boundaries](docs/STARTUP-READINESS.md).

| Control | Action |
| --- | --- |
| Bar icon / app launcher / opted-in Super+Shift+V | Start or end the conversation |
| `openclaw-voice stop` | End voice and release microphone/playback |
| `openclaw-voice mute` | Toggle microphone transmission during a call |
| `openclaw-voice quiet` / `resume-speech` | Silence / resume local speech without changing microphone input or host work |
| `openclaw-voice end-voice` | End the call; submitted host work may continue |
| `openclaw-voice cancel-request` | Report unavailable until an exact request cancellation contract exists |
| `openclaw-voice status` | Show local connection and microphone state |
| `openclaw-voice preflight` | Check visible gateway authentication and voice readiness |
| `openclaw-voice diagnostics` | Show bounded startup/first-reply timings and sanitized failure codes without starting audio |
| `openclaw-voice standby-conversation` | Explicitly arm the configured local wake detector; wake-started Talk returns after inactivity or a spoken standby command |

Right-click the bar icon for separate **Mute input**, **Quiet** and **End voice**
controls. **Cancel request** is visibly unavailable for the current native route.
The controls show work status as unknown and retain the last received final text
excerpt after End or audio failure; dismiss it or start a new call to clear it.
See [interruption controls and the upstream cancellation gap](docs/INTERRUPTIONS.md).

On main, **Open answer** in those controls opens a scrollable, selectable reader
for received replies, with copy actions, text sizing and explicit web links.
It retains bounded partial/final text after End or audio failure without adding
transcript history. See [answer reader limits and controls](docs/ANSWERS.md).

Action observations show Heard or Outcome unknown separately from spoken captions.
Authoritative execution results are still pending an upstream correlation contract;
see [action progress and remaining work](docs/ACTION-PROGRESS.md).

Hover the compact bar icon for the selected agent and node/conversation context;
an optional compact agent label is available in the widget settings. Right-click
for explicit destination presets; End voice and review/dismiss unknown outcomes
before switching. Configure exact existing destinations privately; see
[agent and target selection](docs/DESTINATIONS.md).

Microphone mute sends silence while keeping the input device open; Stop releases the device and closes
the audio engine. A network or engine failure stops the conversation. Reconnection
does not reopen the microphone. WebRTC supports speaking over a reply; physical
microphone, speaker and echo behaviour still require a test on each device.
Version 0.5.0 includes optional local wake activation, disabled by default, with support for both "Hey OpenClaw"
and "Hey Open Claw" through the separately provisioned sherpa-onnx model. Say the
phrase, wait for Talk readiness, then speak. Say **"return to standby"** or
**"go back to standby"** to return to local wake listening. Wake-started conversations
also return after 30 seconds of inactivity by default; set `wake.inactivitySeconds`
in the private companion config (`0` disables the timer). Stop disarms input.
See [setup, validation and limits](docs/WAKE-WORD.md).

With OpenClaw `2026.10.10` or a source build containing both required fixes,
voice requests use the same ordinary permissions and approvals as text requests,
without an additional spoken grant.
The gateway still enforces required approvals, denials and cancellation. Clicking
the widget never approves an action. Older releases can apply different Talk
confirmation rules, as described in [OpenClaw compatibility](#openclaw-compatibility--4-november-2026).

The current user/reply excerpt, short status and two audio levels are stored with private permissions
under `$XDG_RUNTIME_DIR/openclaw-voice/`. The bridge does not save audio or transcript
history. OpenClaw and the voice provider have their own session storage.

Playback uses a 200 ms network jitter buffer and Opus packet-loss concealment.
These reduce sensitivity to late or missing packets; they cannot repair a poor
connection. If speech is distorted, check that the system or per-app volume is
not boosted above 100% before changing audio routing.

For problems, first run `openclaw-voice status`, then check the user service status
and gateway Talk diagnostics privately. Do not post raw diagnostics containing
tokens, transcripts or private hostnames.

For removal or rollback, follow [the removal procedure](docs/REMOVAL.md).
The backup manifest records overwritten files and their original modes.
Do not restore an old full shell configuration over later customizations.

## Development and licence

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[CREDITS.md](CREDITS.md). MIT, with upstream notices retained in [LICENSE-OMA](LICENSE-OMA).

The root bar widget owns its conversation/status surfaces. The companion is
installed separately and keeps working when the UI is disabled; stop voice
before hiding or removing the plugin. Re-enabling the UI does not start audio.
See [release preparation](docs/RELEASING.md) for the remaining sharing requirements.
