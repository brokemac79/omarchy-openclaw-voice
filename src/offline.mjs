import childProcess from 'node:child_process';
import { constants, lstatSync } from 'node:fs';
import { open } from 'node:fs/promises';
import { isAbsolute, normalize } from 'node:path';

export function validateOfflineModel(value) {
  if (typeof value !== 'string' || !isAbsolute(value) || normalize(value) !== value ||
      /[\p{Cc}\p{Cs}]/u.test(value) || !/\/[^/]+\.gguf$/i.test(value) || Buffer.byteLength(value) >= 4096) {
    throw Error('Specify an absolute local .gguf model path.');
  }
  try {
    if (lstatSync(value).isFile()) return value;
  } catch { /* Do not include private paths in errors. */ }
  throw Error('Offline reply unavailable.');
}

// llama-completion strips one final LF when reading --file. Keep the ChatML
// assistant newline; do not enter a REPL or interpret text as commands.
function prompt(text) {
  if (typeof text !== 'string' || !text.trim() || text.length > 4000 ||
      /[\0\p{Cs}]|<\|/u.test(text)) throw Error('Invalid offline draft.');
  return '<|im_start|>system\nYou are an offline voice assistant without tools or internet access. ' +
    'Answer briefly in plain spoken language. Do not claim to perform actions.<|im_end|>\n' +
    '<|im_start|>user\n' + text + '<|im_end|>\n<|im_start|>assistant\n\n';
}

function completion(fd, input, signal) {
  // Only the validated descriptor is mounted, not its containing directory.
  // Bubblewrap copies stdin into a seekable file on the sandbox's tmpfs.
  const child = childProcess.spawn('/usr/bin/bwrap', [
    '--unshare-all', '--die-with-parent', '--new-session', '--clearenv',
    '--setenv', 'HOME', '/tmp', '--setenv', 'LANG', 'C.UTF-8',
    '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
    '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp', '--chdir', '/tmp',
    '--ro-bind-fd', '3', '/model.gguf', '--file', '0', '/tmp/prompt',
    '/usr/bin/llama-completion', '-m', '/model.gguf', '-f', '/tmp/prompt',
    '--no-conversation', '--no-display-prompt', '--no-escape', '--no-context-shift',
    '-ngl', '0', '-c', '4096', '-n', '192',
  ], { env: {}, cwd: '/', stdio: ['pipe', 'pipe', 'ignore', fd] });
  return new Promise((resolve, reject) => {
    const chunks = [];
    let bytes = 0, failed = false;
    const stop = () => {
      if (failed) return;
      failed = true;
      child.kill('SIGKILL');
    };
    const timer = setTimeout(stop, 120000);
    signal.addEventListener('abort', stop, { once: true });
    child.once('error', stop);
    child.stdin.once('error', stop);
    child.stdout.once('error', stop);
    child.stdout.on('data', chunk => {
      bytes += chunk.length;
      if (bytes > 16384) return stop();
      chunks.push(chunk);
    });
    child.once('close', code => {
      clearTimeout(timer);
      signal.removeEventListener('abort', stop);
      if (failed || signal.aborted || code !== 0) reject(Error('Offline completion stopped.'));
      else resolve(Buffer.concat(chunks));
    });
    child.stdin.end(input);
  });
}

export async function offlineReply(text, { signal, model }) {
  const path = validateOfflineModel(model);
  const input = prompt(text);
  signal.throwIfAborted();
  try {
    const file = await open(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
    try {
      const magic = Buffer.alloc(4);
      if (!(await file.stat()).isFile() || (await file.read(magic, 0, 4, 0)).bytesRead !== 4 ||
          magic.toString('latin1') !== 'GGUF') throw Error('Invalid model.');
      signal.throwIfAborted();
      const output = await completion(file.fd, input, signal);
      const answer = new TextDecoder('utf-8', { fatal: true }).decode(output)
        .replace(/\[end of text\]\s*$/, '').replace(/\s+/g, ' ').trim();
      if (!answer || /[\p{Cc}]|<\||<\/?think>/iu.test(answer)) throw Error('Invalid reply.');
      return answer.slice(0, 600).replace(/[\uD800-\uDBFF]$/, '').trimEnd();
    } finally {
      await file.close();
    }
  } catch {
    signal.throwIfAborted();
    throw Error('Offline reply unavailable.');
  }
}
