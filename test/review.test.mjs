import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Review } from '../src/review.mjs';

function fixture(options = {}) {
  const calls = [];
  const row = { binding: { sessionKey: 'agent:test:main' }, sessionId: 'original' };
  const review = new Review({
    destinations: { selected: () => row, refresh: async () => {} },
    audio: { forVoice: async () => ({ inputDevice: 'fixture' }) },
    allowed: () => true, render() {}, edit: async () => 'edited draft',
    rpc: async (...args) => { calls.push(args); return { status: 'started', runId: 'example' }; },
    ...options,
  });
  return { review, calls, row };
}

test('confirmation sends only the edited draft once to the pinned session', async () => {
  const { review, calls } = fixture();
  assert.equal(review.start(), true);
  assert.equal(review.start(), false);
  assert.equal(calls.length, 0);
  await review.pending;
  assert.equal(review.phase, 'accepted');
  assert.equal(calls.length, 1);
  const [[method, { idempotencyKey, ...params }]] = calls;
  assert.equal(method, 'chat.send');
  assert.ok(idempotencyKey);
  assert.deepEqual(params, { message: 'edited draft', expectedSessionId: 'original',
    sessionKey: 'agent:test:main', deliver: false });
});

test('discard, empty, overlong and unavailable drafts never submit', async () => {
  for (const draft of [undefined, ' ', 'x'.repeat(4001)]) {
    const { review, calls } = fixture({ edit: async () => draft });
    review.start(); await review.pending;
    assert.equal(calls.length, 0);
    assert.equal(review.busy, false);
  }
  assert.equal(fixture({ allowed: () => false }).review.start(), false);
});

test('reject missing or replaced physical session', async () => {
  for (const missing of [true, false]) {
    const { review, calls, row } = fixture();
    if (missing) delete row.sessionId;
    review.destinations.refresh = async () => { row.sessionId = 'replacement'; };
    review.start(); await review.pending;
    assert.equal(review.phase, 'failed');
    assert.equal(calls.length, 0);
  }
});

test('Stop while validating invalidates even an already confirmed draft', async () => {
  const { review, calls } = fixture();
  const gate = Promise.withResolvers();
  review.destinations.refresh = () => gate.promise;
  review.start();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(review.phase, 'checking');
  const cancelled = review.cancel();
  gate.resolve();
  await cancelled; await review.pending;
  assert.equal(review.phase, 'discarded');
  assert.equal(calls.length, 0);
});

test('ambiguous delivery is never replayed', async () => {
  let attempts = 0;
  const { review } = fixture({ rpc: async () => { attempts++; throw Error(); } });
  review.start(); await review.pending;
  assert.equal(review.phase, 'unknown');
  assert.equal(attempts, 1);
});

import { EventEmitter } from 'node:events';
import { replyFor } from '../src/local-reply.mjs';

function localFixture(playback) {
  const channel = Object.assign(new EventEmitter(), { setTimeout() {}, write() {} });
  const spoken = [];
  const { review, row } = fixture({
    audio: { forVoice: async inputOnly => {
      assert.equal(inputOnly, false);
      return { inputDevice: 'fixture', outputDevice: 'speaker' };
    } },
    playback: playback ?? (async (text, device) => spoken.push([text, device])),
  });
  const event = (runId, patch = {}) => review.reply.accept({ event: 'chat', payload: {
    runId, sessionKey: row.binding.sessionKey, state: 'final',
    message: { role: 'assistant', content: [{type:'thinking', text:'hidden'}, {type:'text', text:'Final answer'}] },
    ...patch,
  } });
  return { review, row, channel, spoken, event };
}

test('local mode reads only one matching final, including a final preceding acknowledgement', async () => {
  const { review, channel, spoken, event } = localFixture();
  review.rpc = async (_, {idempotencyKey: id}) => {
    event('other');
    event(id, { sessionKey: 'other' });
    event(id, { state: 'delta' });
    event(id);
    event(id);
    assert.equal(spoken.length, 0);
    return { status:'started', runId:id };
  };
  review.start(channel, true);
  await review.pending;
  assert.equal(review.phase, 'spoken');
  assert.deepEqual(spoken, [['Final answer', 'speaker']]);
});

test('closed panel, replaced session, failed run or rejected ack never speak', async () => {
  for (const reason of ['closed','changed','error','mismatch','tool']) {
    const { review, row, channel, spoken, event } = localFixture();
    review.rpc = async (_, {idempotencyKey: id}) => {
      if (reason === 'closed') channel.emit('close');
      if (reason === 'changed') row.sessionId = 'different';
      event(id, reason === 'error' ? { state:'error' } : reason === 'tool' ? { message:{role:'tool',content:'not a reply'} } : {});
      return { status:'started', runId:reason === 'mismatch' ? 'other' : id };
    };
    review.start(channel, true);
    await review.pending;
    assert.equal(spoken.length, 0);
  }
});

test('Stop waits for playback release and prevents repeat playback', async () => {
  const ready = Promise.withResolvers();
  const { review, channel, event } = localFixture(async (_, device, signal) => {
    ready.resolve();
    await new Promise(resolve => signal.addEventListener('abort', resolve, {once:true}));
    signal.throwIfAborted();
  });
  review.rpc = async (_, {idempotencyKey: id}) => {
    event(id);
    return { status:'started', runId:id };
  };
  review.start(channel, true);
  await ready.promise;
  await review.cancel();
  await review.pending;
  assert.equal(review.phase, 'quiet');
  assert.equal(review.busy, false);
});

test('no matched assistant reply times out silently', async () => {
  const wait = replyFor('run','key','id',new AbortController().signal,5);
  assert.equal(await wait.promise, '');
});

import { Missions } from '../src/missions.mjs';

test('typed context needs Send, never checks audio, tracks early matching reply without keeping content', async () => {
  const missions = new Missions();
  let count = 0;
  const { review } = fixture({ missions, audio: {}, rpc: async (method, args) => {
    count++;
    assert.equal(method, 'chat.send');
    assert.equal(args.message, 'Corrected fixture');
    missions.event({ sessionKey: args.sessionKey, runId: args.idempotencyKey, state: 'final',
      message: {role:'assistant', content:'Private fixture'} });
    return { runId: args.idempotencyKey, status:'started' };
  } });
  const channel = Object.assign(new EventEmitter(), { setTimeout() {}, write() {} });
  assert.equal(review.start(channel, false, true), true);
  assert.equal(review.phase, 'editing');
  assert.equal(count, 0);
  channel.emit('data', '{"action":"send","text":"Corrected fixture"}\n');
  await review.pending;
  assert.equal(count, 1);
  assert.equal(missions.snapshot()[0].phase, 'reply');
  assert.ok(!JSON.stringify(missions.snapshot()).includes('fixture'));
});

test('typed panel close discards text and changed session prevents send', async () => {
  for (const close of [true,false]) {
    const channel = Object.assign(new EventEmitter(), { setTimeout() {}, write() {} });
    const { review, calls, row } = fixture();
    review.start(channel, false, true);
    row.sessionId = 'replaced';
    if (close) channel.emit('close');
    else channel.emit('data', '{"action":"send","text":"Example"}\n');
    await review.pending;
    assert.equal(calls.length, 0);
  }
});

test('local reasoning never submits the prompt even on model failure', async () => {
  for (const fail of [false,true]) {
    const channel = Object.assign(new EventEmitter(), { setTimeout() {}, write() {} });
    let spoken;
    const { review, calls } = fixture({
      audio: {forVoice:async () => ({outputDevice:'fake'})},
      infer: async () => { if (fail) throw Error(); return 'Answer'; },
      playback: async text => { spoken = text; },
    });
    assert.ok(review.start(channel, true, false, true));
    await review.pending;
    assert.equal(calls.length, 0);
    assert.equal(spoken, fail ? undefined : 'Answer');
    assert.equal(review.phase, fail ? 'failed' : 'spoken');
  }
});

import { speechText } from '../src/local-reply.mjs';

test('Piper speaks weather and emphasis without Markdown', async () => {
  const wait = replyFor('r','s','id',new AbortController().signal,500);
  wait.accept({ event:'chat', payload:{ runId:'r', sessionKey:'s', state:'final',
    message:{role:'assistant',content:'**Today:** **12°C** and *cloudy*.'} } });
  assert.equal(await wait.promise, 'Today: 12 degrees Celsius and cloudy.');
  assert.equal(speechText('## Forecast\n- **−1 °C**\n- 34.5°F'), 'Forecast minus 1 degree Celsius 34.5 degrees Fahrenheit');
  assert.equal(speechText('[Read more](https://example.org) **here**. 2 * 3'), 'Read more here. 2 times 3');
  assert.equal(speechText('**NO_REPLY**'), 'NO_REPLY');
});
