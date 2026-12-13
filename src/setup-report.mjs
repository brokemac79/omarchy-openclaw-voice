// No grants, device opens, identifiers, raw errors, or returned configuration.
export async function setupReport({ connected, session, audio, destination }) {
  const available = value => audio.state !== 'ready' ? 'unknown' : value ? 'ready' : 'missing';
  let provider = 'unknown';
  if (connected) {
    try { await session.preflight(); provider = 'ready'; }
    catch { provider = 'check-failed'; }
  }
  return { companionVersion: '0.7.0', gateway: connected ? 'connected' : 'disconnected',
    provider, model: 'unverified', destination: destination === 'ready' ? 'ready' : 'unknown',
    input: available(audio.inputAvailable), output: available(audio.outputAvailable) };
}
