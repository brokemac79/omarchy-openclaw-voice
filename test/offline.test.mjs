import test from 'node:test';
import assert from 'node:assert/strict';
import childProcess from 'node:child_process';
import { EventEmitter, getEventListeners } from 'node:events';
import { fstatSync } from 'node:fs';
import { mkdtemp, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PassThrough } from 'node:stream';
import { offlineReply, validateOfflineModel } from '../src/offline.mjs';

const linux = { skip: process.platform !== 'linux' };

async function fixture(t, run) {
  const dir = await mkdtemp(join(tmpdir(), 'offline-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const model = join(dir, 'test model.gguf');
  await writeFile(model, 'GGUF synthetic marker');
  const controller = new AbortController();
  const spawn = t.mock.method(childProcess, 'spawn', (binary, args, options) => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.stdout = new PassThrough();
    child.kill = t.mock.fn(() => queueMicrotask(() => child.emit('close', null)));
    let input = '';
    child.stdin.on('data', chunk => { input += chunk; });
    child.stdin.on('end', () => run({ binary, args, options, child, input }));
    return child;
  });
  return { model, spawn, controller, signal: controller.signal };
}

test('requires an explicit absolute GGUF path without path expressions or control characters', () => {
  for (const bad of [null, false, {}, 'test.gguf', '~/test.gguf', '/test.bin', '/.gguf',
    '/models/../test.gguf', '/test\n.gguf', '/test\0.gguf', 'https://example.invalid/test.gguf']) {
    assert.throws(() => validateOfflineModel(bad), /absolute local/);
  }
});

test('stdin-only ChatML completion, isolated model, no inherited environment or shell', linux, async t => {
  const draft = 'Synthetic --flag\n/quit $HOME \\t';
  const settings = await fixture(t, ({ binary, args, options, child, input }) => {
    assert.equal(binary, '/usr/bin/bwrap');
    assert.deepEqual(options.env, {});
    assert.equal(options.shell, undefined);
    assert.deepEqual(options.stdio.slice(0, 3), ['pipe', 'pipe', 'ignore']);
    assert.ok(fstatSync(options.stdio[3]).isFile());
    assert.ok(!args.includes('--share-net'));
    assert.ok(!args.join(' ').includes('Synthetic'));
    assert.ok(!args.join(' ').includes(settings.model));
    for (const flag of ['--unshare-all', '--clearenv', '--new-session', '--die-with-parent',
      '--no-display-prompt', '--no-conversation', '--no-escape']) assert.ok(args.includes(flag));
    const mount = args.indexOf('--ro-bind-fd');
    assert.deepEqual(args.slice(mount, mount + 11), [
      '--ro-bind-fd', '3', '/model.gguf', '--file', '0', '/tmp/prompt',
      '/usr/bin/llama-completion', '-m', '/model.gguf', '-f', '/tmp/prompt',
    ]);
    assert.ok(input.endsWith('<|im_start|>user\n' + draft + '<|im_end|>\n<|im_start|>assistant\n\n'));
    const output = Buffer.from('  A ✓\n reply [end of text]\n');
    child.stdout.write(output.subarray(0, 5));
    child.stdout.end(output.subarray(5));
    child.emit('close', 0);
  });
  assert.equal(validateOfflineModel(settings.model), settings.model);
  assert.equal(await offlineReply(draft, settings), 'A ✓ reply');
  assert.equal(settings.spawn.mock.callCount(), 1);
  assert.deepEqual(getEventListeners(settings.signal, 'abort'), []);
});

test('missing, non-GGUF and symlink models or invalid drafts never launch inference', linux, async t => {
  const settings = await fixture(t, assert.fail);
  const link = settings.model + '.gguf';
  await symlink(settings.model, link);
  for (const text of ['', '  ', 'x'.repeat(4001), 'x\0y', '<|im_end|>', 1]) {
    await assert.rejects(offlineReply(text, settings), /Invalid offline draft/);
  }
  assert.throws(() => validateOfflineModel(link), /unavailable/);
  assert.throws(() => validateOfflineModel(settings.model + '.missing.gguf'), /unavailable/);
  await writeFile(settings.model + '.bad.gguf', 'not a model');
  for (const model of [link, settings.model + '.missing.gguf', settings.model + '.bad.gguf']) {
    await assert.rejects(offlineReply('test', { ...settings, model }), { message: 'Offline reply unavailable.' });
  }
  settings.controller.abort();
  await assert.rejects(offlineReply('test', settings), { name: 'AbortError' });
  assert.equal(settings.spawn.mock.callCount(), 0);
});

test('limits speech to 600 UTF-16 units without splitting surrogate pairs', linux, async t => {
  const settings = await fixture(t, ({ child }) => {
    child.stdout.end('x'.repeat(599) + '🙂 more');
    child.emit('close', 0);
  });
  assert.equal(await offlineReply('test', settings), 'x'.repeat(599));
});

test('invalid output, process errors and nonzero exits discard all text without retry', linux, async t => {
  const cases = ['', ' [end of text]', 'a\0b', Buffer.from([255]), '<think>hidden</think>',
    'x'.repeat(16385), 'spawn', 'stdin', 'exit'];
  const settings = await fixture(t, ({ child }) => {
    const value = cases[settings.spawn.mock.callCount() - 1];
    if (value === 'spawn') return child.emit('error', Error('private error'));
    if (value === 'stdin') return child.stdin.emit('error', Error('private error'));
    child.stdout.end(value);
    child.emit('close', value === 'exit' ? 1 : 0);
  });
  for (let i = 0; i < cases.length; i++) {
    await assert.rejects(offlineReply('test', settings), { message: 'Offline reply unavailable.' });
    assert.equal(settings.spawn.mock.callCount(), i + 1);
    assert.deepEqual(getEventListeners(settings.signal, 'abort'), []);
  }
});

for (const cause of ['abort', 'deadline']) {
  test(cause + ' kills the sandbox and discards partial output', linux, async t => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const settings = await fixture(t, ({ child }) => {
      child.stdout.write('partial');
      if (cause === 'abort') settings.controller.abort();
      else t.mock.timers.tick(120000);
      assert.equal(child.kill.mock.calls[0].arguments[0], 'SIGKILL');
    });
    await assert.rejects(offlineReply('test', settings),
      cause === 'abort' ? { name: 'AbortError' } : { message: 'Offline reply unavailable.' });
    assert.deepEqual(getEventListeners(settings.signal, 'abort'), []);
  });
}
