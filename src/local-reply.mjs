import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export function speak(text, device, signal) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const keys = ['HOME', 'XDG_DATA_HOME', 'XDG_RUNTIME_DIR', 'PULSE_SERVER', 'PULSE_COOKIE', 'LANG', 'PATH'];
    const env = Object.fromEntries(keys.filter(k => process.env[k]).map(k => [k, process.env[k]]));
    const worker = spawn('/usr/bin/python3', ['-B', fileURLToPath(new URL('../native/local_reply.py', import.meta.url))],
      { env, stdio: ['pipe', 'ignore', 'ignore'] });
    const kill = () => worker.kill('SIGKILL');
    const timer = setTimeout(kill, 140000);
    signal.addEventListener('abort', kill, { once: true });
    worker.stdin.on('error', kill);
    worker.on('error', reject);
    worker.once('close', code => {
      clearTimeout(timer);
      signal.removeEventListener('abort', kill);
      if (code === 0 && !signal.aborted) resolve();
      else reject(Error('Local speech stopped'));
    });
    worker.stdin.end(JSON.stringify({ text, device }) + '\n');
  });
}

// Register before chat.send: a short response can precede its acknowledgement.
export function replyFor(runId, sessionKey, sessionId, signal, timeout = 120000) {
  const { promise, resolve } = Promise.withResolvers();
  const cancel = () => resolve('');
  const timer = setTimeout(cancel, timeout);
  signal.addEventListener('abort', cancel, { once: true });
  promise.then(() => {
    clearTimeout(timer);
    signal.removeEventListener('abort', cancel);
  });
  function accept(event) {
    const p = event?.payload;
    if (event?.event !== 'chat' || p?.runId !== runId || p.sessionKey !== sessionKey ||
        (p.sessionId && p.sessionId !== sessionId) || p.yielded) return;
    if (['error', 'aborted'].includes(p.state)) return cancel();
    if (p.state !== 'final') return;
    const m = p.message;
    if (m?.role !== 'assistant' || m.isError || m.isSideResult || p.isSideResult) return cancel();
    const raw = typeof m.content === 'string' ? m.content : Array.isArray(m.content)
      ? m.content.filter(b => b?.type === 'text' && typeof b.text === 'string').map(b => b.text).join(' ') : '';
    const text = raw.replace(/```[^]*?(```|$)/g, ' ').replace(/https?:\/\/\S+/g, 'link')
      .replace(/\s+/g, ' ').trim();
    if (!text || text === 'NO_REPLY') return cancel();
    resolve(text.length > 600 ? text.slice(0, 550).replace(/\s+\S*$/, '') + '. More in chat.' : text);
  }
  return { promise, accept, cancel };
}
