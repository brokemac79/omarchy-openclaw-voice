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
export function editor(settings, signal, progress) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const child = spawn('/usr/bin/python3', ['-B', script],
      { env: environment(), stdio: ['pipe', 'pipe', 'ignore'] });
    let buffer = '', phase = 'ready', draft, failed = false, timer;
    const kill = () => child.kill('SIGKILL');
    const fail = () => { failed = true; kill(); };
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
        if (line === 'recording' && phase === 'ready') timer = setTimeout(fail, 32000);
        else if (line === 'processing' && phase === 'recording') clearTimeout(timer);
        else if (line === 'editing' && phase === 'processing') { /* ready for explicit confirmation */ }
        else if (phase === 'editing' && line.startsWith('{')) {
          try { draft = JSON.parse(line).confirmed; } catch { return fail(); }
          phase = 'confirmed'; continue;
        } else return fail();
        phase = line; progress(phase);
      }
    });
    child.once('close', code => {
      clearTimeout(timer); clearTimeout(deadline);
      signal.removeEventListener('abort', kill);
      if (failed || code !== 0 || buffer || signal.aborted) reject(Error('Editor unavailable'));
      else resolve(draft);
    });
    child.stdin.write(JSON.stringify(settings) + '\n');
  });
}

export class Review {
  constructor({ destinations, audio, rpc, allowed, render, model, edit = editor }) {
    Object.assign(this, { destinations, audio, rpc, allowed, render, model, edit });
  }
  get busy() { return !!this.controller; }
  async cancel() {
    this.controller?.abort();
    // Discovery and send can still be pending, but neither owns a microphone.
    await this.editing?.catch(() => {});
  }
  start() {
    if (this.busy || !this.allowed()) return false;
    this.controller = new AbortController();
    this.phase = 'ready';
    this.pending = this.run(this.controller.signal).finally(() => {
      this.editing = null;
      this.audio.binding = null;
      this.controller = null;
      this.render();
    });
    this.render();
    return true;
  }
  async run(signal) {
    let sent = false;
    const check = () => {
      signal.throwIfAborted();
      if (!this.allowed()) throw Error('Review no longer allowed');
      const target = this.destinations.selected();
      if (!target?.binding || !target.sessionId) throw Error('Unknown physical destination');
      return JSON.stringify([target.binding, target.sessionId, target.agent, target.label, target.target]);
    };
    try {
      const pinned = check(), target = this.destinations.selected();
      const { inputDevice } = await this.audio.forVoice(true);
      if (check() !== pinned) throw Error('Destination changed');
      this.editing = this.edit({ inputDevice, model: this.model,
        destination: [target.agent, target.label, target.target].join(' · ') }, signal,
        phase => { this.phase = phase; this.render(); });
      const message = await this.editing;
      if (message == null) { this.phase = 'discarded'; return; }
      if (typeof message !== 'string' || !message.trim() || message.length > 4000 || message.includes('\0')) {
        throw Error('Invalid draft');
      }
      this.phase = 'checking'; this.render();
      await this.destinations.refresh();
      if (check() !== pinned) throw Error('Destination changed');
      const idempotencyKey = randomUUID();
      sent = true;
      const result = await this.rpc('chat.send', { sessionKey: target.binding.sessionKey,
        expectedSessionId: target.sessionId, idempotencyKey, message, deliver: false });
      this.phase = result?.runId && ['started','in_flight','queued'].includes(result.status) ? 'accepted' : 'unknown';
    } catch {
      this.phase = sent ? 'unknown' : signal.aborted ? 'discarded' : 'failed';
    }
  }
}
