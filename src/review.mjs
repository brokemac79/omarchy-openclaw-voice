import { replyFor, speechText } from './local-reply.mjs';
import { execFile, spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('../native/review.py', import.meta.url));
function environment() {
  const keys = ['HOME', 'XDG_DATA_HOME', 'XDG_RUNTIME_DIR', 'WAYLAND_DISPLAY', 'PULSE_SERVER', 'PULSE_COOKIE', 'LANG'];
  return { ...Object.fromEntries(keys.filter(k => process.env[k]).map(k => [k, process.env[k]])), GDK_BACKEND: 'wayland' };
}

export function canReview(model) {
  return new Promise(resolve => execFile('/usr/bin/python3', ['-B', script, '--check', model],
    { env: environment(), timeout: 5000, killSignal: 'SIGKILL' }, error => resolve(!error)));
}

// No text on argv, in the shared state file, or in diagnostic logs.
export function editor(settings, signal, progress, channel) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const child = spawn('/usr/bin/python3', ['-B', script],
      { env: environment(), stdio: ['pipe', 'pipe', 'ignore'] });
    let buffer = '', phase = 'ready', draft, failed = false, timer;
    const kill = () => child.kill('SIGKILL');
    const fail = () => { failed = true; kill(); };
    const notify = value => channel?.write(JSON.stringify(value) + '\n');
    let input = '', requested = false, finishing = false;
    const receive = chunk => {
      input += chunk;
      if (input.length > 32768) return fail();
      if (!input.includes('\n')) return;
      try {
        const data = JSON.parse(input);
        input = '';
        if (signal.aborted) return fail();
        if (data.action === 'record' && phase === 'ready' && !requested) {
          requested = true; child.stdin.write('record\n');
        } else if (data.action === 'finish' && phase === 'recording' && !finishing) {
          finishing = true; child.stdin.write('finish\n');
        } else if (data.action === 'send' && phase === 'editing' && typeof data.text === 'string') {
          draft = data.text; phase = 'confirmed'; child.stdin.end();
        } else fail();
      } catch { fail(); }
    };
    channel?.on('data', receive);
    child.on('error', () => { failed = true; });
    child.stdin.on('error', fail);
    signal.addEventListener('abort', kill, { once: true });
    const deadline = setTimeout(fail, 300000);
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {
      buffer += chunk;
      if (buffer.length > 65536) return fail();
      while (buffer.includes('\n')) {
        const pos = buffer.indexOf('\n'), line = buffer.slice(0, pos);
        buffer = buffer.slice(pos + 1);
        if (channel && phase === 'ready' && line === 'ready') {
          notify({ phase, destination: settings.destination, model: settings.model }); continue;
        }
        if (channel && phase === 'processing' && line.startsWith('{')) {
          try {
            const text = JSON.parse(line).draft;
            if (!text || typeof text !== 'string' || text.length > 4000) return fail();
            phase = 'editing'; progress(phase); notify({ phase, text }); continue;
          } catch { return fail(); }
        }
        if (line === 'recording' && phase === 'ready') timer = setTimeout(fail, 32000);
        else if (line === 'processing' && phase === 'recording') clearTimeout(timer);
        else if (!channel && line === 'editing' && phase === 'processing') { /* ready for explicit confirmation */ }
        else if (!channel && phase === 'editing' && line.startsWith('{')) {
          try { draft = JSON.parse(line).confirmed; } catch { return fail(); }
          phase = 'confirmed'; continue;
        } else return fail();
        phase = line; progress(phase); notify({ phase });
      }
    });
    child.once('close', code => {
      channel?.off('data', receive);
      clearTimeout(timer); clearTimeout(deadline);
      signal.removeEventListener('abort', kill);
      if (failed || code !== 0 || buffer || signal.aborted) reject(Error('Editor unavailable'));
      else resolve(draft);
    });
    child.stdin.write(JSON.stringify({ ...settings, inline: !!channel }) + '\n');
  });
}

export function typedEditor(settings, signal, progress, channel) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    let buffer = '';
    const timer = setTimeout(abort, 300000);
    function cleanup() {
      clearTimeout(timer);
      signal.removeEventListener('abort', abort);
      channel.off('data', receive);
    }
    function abort() { cleanup(); reject(Error('Draft closed')); }
    function receive(chunk) {
      buffer += chunk;
      if (buffer.length > 32768) return abort();
      if (!buffer.includes('\n')) return;
      try {
        const data = JSON.parse(buffer);
        if (signal.aborted || data.action !== 'send' || typeof data.text !== 'string') return abort();
        cleanup(); resolve(data.text);
      } catch { abort(); }
    }
    signal.addEventListener('abort', abort, { once: true });
    channel.on('data', receive);
    progress('editing');
    channel.write(JSON.stringify({ phase: 'editing', destination: settings.destination, text: '' }) + '\n');
  });
}

export class Review {
  constructor({ destinations, audio, rpc, allowed, render, model, playback, missions, infer, edit = editor }) {
    Object.assign(this, { destinations, audio, rpc, allowed, render, model, playback, missions, infer, edit });
  }
  get busy() { return !!this.controller; }
  async cancel() {
    this.controller?.abort();
    // Discovery and send can still be pending, but neither owns a microphone.
    await this.speaking?.catch(() => {});
    await this.editing?.catch(() => {});
  }
  start(channel, local = false, typed = false, offline = false, action = null) {
    if (action && (!channel || !this.missions || !action.token ||
        (action.speak ? !this.playback || !this.missions.answer(action.token) : !typed))) return false;
    if ((typed && !channel) || (offline && (!this.infer || !local || typed))) return false;
    if (local && (!channel || !this.playback)) return false;
    if (this.busy || !this.allowed()) return false;
    this.controller = new AbortController();
    this.phase = 'ready';
    const controller = this.controller;
    const discard = () => controller.abort();
    channel?.setTimeout(310000);
    channel?.once('close', discard);
    this.pending = this.run(controller.signal, channel, local, typed, offline, action).finally(() => {
      this.reply?.cancel();
      this.reply = this.speaking = null;
      channel?.off('close', discard);
      this.editing = null;
      this.audio.binding = null;
      this.controller = null;
      this.render();
    });
    this.render();
    return true;
  }
  async run(signal, channel, local, typed, offline, action) {
    let sent = false, mission;
    const check = () => {
      signal.throwIfAborted();
      if (!this.allowed()) throw Error('Review no longer allowed');
      if (offline) return "offline";
      const target = this.destinations.selected();
      if (!target?.binding || !target.sessionId) throw Error('Unknown physical destination');
      const pin = JSON.stringify([target.binding, target.sessionId, target.agent, target.label, target.target]);
      if (action && !action.speak && !this.missions.matches(action.token, pin)) throw Error('Original chat unavailable');
      return pin;
    };
    try {
      const pinned = check(), target = offline ? null : this.destinations.selected();
      if (action?.speak) {
        const device = await this.audio.forPlayback();
        check();
        const clean = speechText(this.missions.answer(action.token));
        if (!clean || clean === 'NO_REPLY' || channel.destroyed) throw Error('No spoken text');
        const text = clean.length > 600 ? clean.slice(0, 550).replace(/\s+\S*$/, '') + '. More in the panel.' : clean;
        this.phase = 'speaking';
        this.render();
        channel.write(JSON.stringify({ phase: 'speaking', destination: 'This device' }) + '\n');
        this.speaking = this.playback(text, device, signal);
        await this.speaking;
        this.phase = 'spoken';
        return;
      }
      const { inputDevice, outputDevice } = typed && !local ? {} : await this.audio.forVoice(!local);
      if (local && !outputDevice) throw Error('Output unavailable');
      if (check() !== pinned) throw Error('Destination changed');
      this.editing = (typed ? typedEditor : this.edit)({ inputDevice, model: this.model,
        destination: offline ? "Local model · no tools" : [target.agent, target.label, target.target].join(' · ') }, signal,
        phase => { this.phase = phase; this.render(); }, channel);
      const message = await this.editing;
      if (message == null) { this.phase = 'discarded'; return; }
      if (typeof message !== 'string' || !message.trim() || message.length > 4000 || message.includes('\0')) {
        throw Error('Invalid draft');
      }
      this.phase = 'checking'; this.render();
      if (offline) {
        const update = phase => {
          check();
          if (channel.destroyed) throw Error('Closed');
          this.phase = phase; this.render();
          channel.write(JSON.stringify({ phase }) + '\n');
        };
        update('waiting');
        const answer = speechText(await this.infer(message, signal)).slice(0, 600);
        if (!answer) throw Error('Empty spoken reply');
        update('speaking');
        this.speaking = this.playback(answer, outputDevice, signal);
        await this.speaking;
        this.phase = 'spoken';
        return;
      }
      await this.destinations.refresh();
      if (check() !== pinned) throw Error('Destination changed');
      const idempotencyKey = randomUUID();
      if (local) this.reply = replyFor(idempotencyKey, target.binding.sessionKey, target.sessionId, signal);
      mission = this.missions?.begin({ request: message, pin: pinned, sessionKey: target.binding.sessionKey, sessionId: target.sessionId, runId: idempotencyKey });
      sent = true;
      const result = await this.rpc('chat.send', { sessionKey: target.binding.sessionKey,
        expectedSessionId: target.sessionId, idempotencyKey, message, deliver: false });
      mission?.ack(result);
      this.phase = result?.runId && ['started','in_flight','queued'].includes(result.status) ? 'accepted' : 'unknown';
      if (!local || this.phase !== 'accepted' || result.runId !== idempotencyKey) return;
      const update = phase => {
        if (check() !== pinned || channel.destroyed) throw Error('Session changed');
        this.phase = phase;
        this.render();
        channel.write(JSON.stringify({ phase }) + '\n');
      };
      try {
        update('waiting');
        const text = await this.reply.promise;
        if (!text) { this.phase = signal.aborted ? 'quiet' : 'noReply'; return; }
        await this.destinations.refresh();
        update('speaking');
        this.speaking = this.playback(text, outputDevice, signal);
        await this.speaking;
        this.phase = 'spoken';
      } catch { this.phase = signal.aborted ? 'quiet' : 'noReply'; }
    } catch {
      mission?.fail();
      this.phase = sent ? 'unknown' : signal.aborted ? 'discarded' : 'failed';
    }
  }
}
