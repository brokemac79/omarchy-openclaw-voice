import { execFile } from 'node:child_process';

export const MISSION_LIMIT = 8;
const waitMs = 30 * 60 * 1000;
const labels = {
  sending: 'Sending to chat…',
  waiting: 'Accepted by chat · waiting for a reply',
  reply: 'Assistant reply received · check chat',
  noReply: 'Chat ended without a text reply',
  error: 'Chat reported an error · check chat',
  aborted: 'Chat reported an interruption · check chat',
  unknown: 'Delivery unconfirmed · check chat before resending',
  timeout: 'Reply not observed in time · check chat',
};

// Optional, best effort. No dynamic arguments, shell, captured output or retries.
export function notifyMission() {
  execFile('/usr/bin/notify-send', ['OpenClaw Voice', 'A chat reply arrived.'],
    { timeout: 5000, maxBuffer: 4096 }, () => {});
}

function finalPhase(message) {
  if (message?.isError || message?.stopReason === 'error') return 'error';
  if (message?.stopReason === 'aborted') return 'aborted';
  if (message?.role !== 'assistant') return 'noReply';
  const visible = text => {
    const value = typeof text === 'string' && text.trim();
    return value && value !== 'NO_REPLY';
  };
  const content = message.content;
  return visible(content) || (Array.isArray(content)
    && content.some(block => block?.type === 'text' && visible(block.text))) ? 'reply' : 'noReply';
}

// Follow reviewed sends, never issue or retry them. Keep only local status
// strings, even for an event that races ahead of its chat.send response.
export class Missions {
  #rows = new Map();
  #next = 1;

  constructor({ changed = () => {}, notify } = {}) {
    this.changed = changed;
    this.notify = notify;
  }

  begin({ sessionKey, runId, sessionId }) {
    const valid = key => typeof key === 'string' && key.length <= 1024 && key.trim();
    if (!valid(sessionKey) || !valid(runId) || (sessionId !== undefined && !valid(sessionId))
        || [...this.#rows.values()].some(row => row.runId === runId)) {
      return { ack() {}, fail() {} };
    }
    if (this.#rows.size >= MISSION_LIMIT) {
      const rows = [...this.#rows.values()];
      this.#remove(rows.find(row => !row.timer) ?? rows[0]);
    }
    const id = this.#next++;
    const row = { id, sessionKey, runId, sessionId, phase: 'sending' };
    this.#rows.set(id, row);
    row.timer = setTimeout(() => {
      this.#finish(row, row.phase === 'sending' ? 'unknown' : 'timeout');
    }, waitMs);
    row.timer.unref();
    this.changed();
    const ack = result => {
      if (!row.timer || row.phase !== 'sending') return;
      if (result?.runId !== row.runId || !['started', 'in_flight', 'queued'].includes(result.status)
          || (result.sessionKey !== undefined && result.sessionKey !== row.sessionKey)
          || (row.sessionId && result.sessionId !== undefined && result.sessionId !== row.sessionId)) {
        return this.#finish(row, 'unknown');
      }
      if (row.early) return this.#finish(row, row.early);
      row.phase = 'waiting';
      this.changed();
    };
    return { ack, fail: () => ack(null) };
  }

  event(payload) {
    const row = [...this.#rows.values()].find(item => item.runId === payload?.runId);
    if (!row?.timer || row.early || payload.sessionKey !== row.sessionKey
        || (row.sessionId && payload.sessionId !== undefined && payload.sessionId !== row.sessionId)
        || payload.yielded || payload.isSideResult || payload.message?.isSideResult) return;
    if (!['final', 'error', 'aborted'].includes(payload.state)) return;
    const phase = payload.state === 'final' ? finalPhase(payload.message) : payload.state;
    if (row.phase === 'sending') row.early = phase;
    else this.#finish(row, phase);
  }

  #finish(row, phase) {
    if (!row.timer) return;
    clearTimeout(row.timer);
    row.timer = null;
    row.phase = phase;
    this.changed();
    if (phase === 'reply' && this.#rows.has(row.id)) void this.#notify();
  }

  async #notify() {
    try { await this.notify?.(); } catch { /* Desktop notifications are best effort. */ }
  }

  snapshot() {
    return [...this.#rows.values()].reverse().map(({ id, phase }) => ({ id, phase, text: labels[phase] }));
  }

  #remove(row) {
    clearTimeout(row.timer);
    row.timer = null;
    this.#rows.delete(row.id);
  }

  dismiss(id) {
    const row = this.#rows.get(id);
    if (!row) return false;
    this.#remove(row);
    this.changed();
    return true;
  }

  clear() {
    if (!this.#rows.size) return;
    for (const row of this.#rows.values()) this.#remove(row);
    this.changed();
  }
}
