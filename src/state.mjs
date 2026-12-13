import { mkdir, chmod, writeFile, rename } from 'node:fs/promises';
import { join } from 'node:path';
import { level } from './policy.mjs';
import { TRANSCRIPT_LIMIT, answerPrefix } from './transcript.mjs';
import { ACTION_CARD_LIMIT } from './action-progress.mjs';

function audioState(value) {
  if (!value) return null;
  const choices = rows => Array.isArray(rows) ? rows.slice(0, 66).map(row => ({
    id: String(row.id || '').slice(0, 16), label: String(row.label || '').slice(0, 96),
    detail: String(row.detail || '').slice(0, 512), available: row.available === true })) : [];
  return { state: value.state === 'ready' ? 'ready' : 'stale', message: String(value.message || '').slice(0, 240),
    canSelect: value.canSelect === true, occupied: value.occupied === true, releaseUnconfirmed: value.releaseUnconfirmed === true,
    inputs: choices(value.inputs), outputs: choices(value.outputs),
    inputId: String(value.inputId || '').slice(0, 16), outputId: String(value.outputId || '').slice(0, 16),
    inputAvailable: value.inputAvailable === true, outputAvailable: value.outputAvailable === true,
    check: { phase: ['idle', 'selecting', 'starting', 'checking', 'stopping'].includes(value.check?.phase) ? value.check.phase : 'idle',
      mode: value.check?.mode === 'speaker' ? 'speaker' : '',
      remainingMs: Math.max(0, Math.min(2000, Number(value.check?.remainingMs) || 0)) } };
}

export async function createState(directory) {
  await mkdir(directory, { recursive: true, mode: 0o700 });
  await chmod(directory, 0o700);
  const idle = () => ({ status: 'idle', text: 'Microphone off', user: '', assistant: '' });
  let state = idle(), levels = [0, 0], running = false;
  let closed = false, dirty = true, lastWritten = 0, lastLevels = '';
  async function atomic(name, text) {
    await writeFile(join(directory, name + '.tmp'), text, { mode: 0o600 });
    await rename(join(directory, name + '.tmp'), join(directory, name));
  }
  async function flush() {
    if (running || closed) return;
    running = true;
    try {
      if (dirty || Date.now() - lastWritten > 2000) {
        dirty = false; lastWritten = Date.now();
        await atomic('state.json', JSON.stringify({ ...state, updated: Date.now() / 1000 }));
      }
      // No audio files or transcript history; only the current exchange in tmpfs.
      const text = levels.join(' ');
      if (text !== lastLevels) { await atomic('level', text); lastLevels = text; }
    } finally { running = false; }
  }
  await flush();
  const timer = setInterval(() => { void flush().catch(() => {}); }, 80);
  return {
    get: () => ({ ...state }),
    set(status, text, transcript = {}, controls = {}) {
      const caption = String(text || '').slice(0, 240);
      const active = ['listening', 'input-muted', 'thinking', 'acting', 'confirm'].includes(status);
      const user = active ? String(transcript.user || '').slice(-TRANSCRIPT_LIMIT) : '';
      const assistant = active ? String(transcript.assistant || '').slice(-TRANSCRIPT_LIMIT) : '';
      const next = { companionVersion: "0.7.0", status, text: caption, user, assistant,
        review: { typed: controls.review?.typed === true, offline: controls.review?.offline === true,
          missions: !controls.presentation && Array.isArray(controls.review?.missions) ? controls.review.missions.slice(0, 8)
            .map(({ id, phase, text }) => ({ id: Number(id), phase: String(phase).slice(0, 16), text: String(text).slice(0, 100) })) : [],
          local: controls.review?.local === true, available: controls.review?.available === true, busy: controls.review?.busy === true,
          phase: String(controls.review?.phase || '').slice(0, 24) },
        presentation: controls.presentation === true,
        wakeAvailable: controls.wakeAvailable === true,
        callRequested: controls.callRequested === true,
        inputMuted: controls.inputMuted === true, inputMuteRequested: controls.inputMuteRequested === true,
        speechQuiet: controls.speechQuiet === true, speechQuietRequested: controls.speechQuietRequested === true,
        workStatus: 'unknown', cancelAvailable: false,
        reviewRequired: controls.reviewRequired === true,
        audio: audioState(controls.audio),
        hold: { mode: controls.hold?.mode === true, held: controls.hold?.held === true, ready: controls.hold?.ready === true,
          releaseBehavior: controls.hold?.releaseBehavior === 'end' ? 'end' : 'mute',
          message: String(controls.hold?.message || '').slice(0, 160),
          remainingMs: Math.max(0, Math.min(30000, Number(controls.hold?.remainingMs) || 0)) },
        destination: controls.destination ? {
          id: String(controls.destination.id || '').slice(0, 32),
          label: String(controls.destination.label || '').slice(0, 64),
          agent: String(controls.destination.agent || '').slice(0, 64),
          target: String(controls.destination.target || '').slice(0, 64),
          state: ['ready', 'unavailable', 'stale'].includes(controls.destination.state) ? controls.destination.state : 'stale',
          message: String(controls.destination.message || '').slice(0, 240),
          canSwitch: controls.destination.canSwitch === true, switching: controls.destination.switching === true,
        } : null,
        destinationChoices: Array.isArray(controls.destinationChoices) ? controls.destinationChoices.slice(0, 8).map(choice => ({
          id: String(choice.id || '').slice(0, 32), label: String(choice.label || '').slice(0, 64),
          agent: String(choice.agent || '').slice(0, 64), target: String(choice.target || '').slice(0, 64),
          state: ['ready', 'unavailable', 'stale'].includes(choice.state) ? choice.state : 'stale',
        })) : [],
        actionCards: Array.isArray(controls.actionCards) ? controls.actionCards.slice(-ACTION_CARD_LIMIT)
          .filter(card => Number.isSafeInteger(card?.number) && card.number > 0)
          .map(card => ({ number: card.number, status: card.status === 'heard' ? 'heard' : 'unknown' })) : [],
        earlierUnknown: Number.isSafeInteger(controls.earlierUnknown) && controls.earlierUnknown > 0 ? controls.earlierUnknown : 0,
        additionalUnknown: controls.additionalUnknown === true,
        startupStage: typeof controls.startupStage === 'string' ? controls.startupStage.slice(0, 40) : null,
        errorCode: typeof controls.errorCode === 'string' ? controls.errorCode.slice(0, 40) : null,
        lastFailure: !controls.presentation && controls.lastFailure ? {
          code: String(controls.lastFailure.code || '').slice(0, 40),
          stage: String(controls.lastFailure.stage || '').slice(0, 40),
          message: String(controls.lastFailure.message || '').slice(0, 120),
          recovery: String(controls.lastFailure.recovery || '').slice(0, 240),
        } : null,
        recoveryAction: String(controls.recoveryAction || '').slice(0, 240),
        answer: { text: answerPrefix(controls.answer?.text),
          truncated: controls.answer?.truncated === true
            || answerPrefix(controls.answer?.text).length < String(controls.answer?.text || '').length,
          complete: controls.answer?.complete === true },
        lastResult: String(controls.lastResult || '').slice(-TRANSCRIPT_LIMIT) };
      if (JSON.stringify(state) !== JSON.stringify(next)) {
        state = next; dirty = true;
      }
    },
    levels(input, output) { levels = [level(input), level(output)]; },
    async close() {
      clearInterval(timer);
      while (running) await new Promise(r => setTimeout(r, 10));
      state = idle(); levels = [0, 0]; dirty = true;
      await flush(); closed = true;
    },
  };
}
