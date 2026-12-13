import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';

test('UI, manifest, client and runtime share one release identifier', () => {
  const read = name => readFileSync(new URL('../' + name, import.meta.url), 'utf8');
  const { version } = JSON.parse(read('package.json'));
  assert.equal(JSON.parse(read('manifest.json')).version, version);
  for (const file of ['src/server.mjs', 'src/state.mjs', 'VoiceIndicator.qml']) {
    assert.ok(read(file).includes(version), file);
  }
});
