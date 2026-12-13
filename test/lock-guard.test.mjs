import test from 'node:test';
import assert from 'node:assert/strict';
import { lockGuard } from '../src/lock-guard.mjs';

test('lock and query failure disarm once; unlock never starts voice', async () => {
  let stops = 0;
  const states = [false, true, true, false, undefined];
  const guard = lockGuard(() => stops++, async () => {
    const next = states.shift();
    if (next === undefined) throw Error('fixture');
    return next;
  });
  assert.equal(guard.blocked, true);
  for (const [blocked, count] of [[false,0], [true,1], [true,1], [false,1], [true,2]]) {
    await guard.refresh();
    assert.equal(guard.blocked, blocked); assert.equal(stops, count);
  }
});
