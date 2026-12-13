import test from 'node:test';
import assert from 'node:assert/strict';
import { setupReport } from '../src/setup-report.mjs';
test('setup report only checks readiness and never reserves audio or exposes data', async () => {
  let calls = 0;
  for (const connected of [false, true]) {
    const report = await setupReport({ connected, session: {
      preflight: async () => { calls++; return { private: 'fixture' }; },
      create: () => assert.fail('unexpected activation') },
      audio: { state: 'ready', inputAvailable: true, outputAvailable: false }, destination: 'fixture' });
    assert.equal(calls, Number(connected));
    assert.equal(report.provider, connected ? 'ready' : 'unknown');
    assert.equal(report.output, 'missing');
    assert.ok(!JSON.stringify(report).includes('fixture'));
  }
});
