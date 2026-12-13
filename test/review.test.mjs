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
