import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

async function locked() {
  const { stdout } = await promisify(execFile)('/usr/bin/loginctl',
    ['show-session', 'auto', '-p', 'LockedHint', '--value'], { timeout: 1500, maxBuffer: 1024 });
  return stdout.trim() !== 'no';
}

// A missing or ambiguous session is not evidence of an unlocked desktop.
export function lockGuard(onLock, probe = locked) {
  let blocked = true, pending = false, initialized = false;
  return {
    get blocked() { return blocked; },
    async refresh() {
      if (pending) return;
      pending = true;
      try {
        const next = await probe().catch(() => true);
        const stop = next && (!initialized || !blocked);
        blocked = next; initialized = true;
        if (stop) await onLock();
      } finally { pending = false; }
    },
  };
}
