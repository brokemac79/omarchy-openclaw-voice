import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Missions, MISSION_LIMIT } from '../src/missions.mjs';
import { Review } from '../src/review.mjs';

const sessionKey = 'agent:test:main';
const sessionId = 'synthetic-session';
const runId = 'synthetic-run';
const target = { sessionKey, sessionId, runId };
const accepted = { runId, status: 'started' };
const final = { ...target, state: 'final', message: { role: 'assistant', content: 'synthetic answer' } };

function fixture() {
  const changes = [], notifications = [];
  const missions = new Missions({
    changed: () => changes.push(missions.snapshot()),
    notify: (...args) => notifications.push(args),
  });
  return { missions, changes, notifications };
}

test('concurrent sends track independent session/run pairs and expose only local statuses', () => {
  const { missions, notifications, changes } = fixture();
  const first = missions.begin(target);
  const second = missions.begin({ sessionKey, runId: 'second' });
  second.ack({ runId: 'second', status: 'queued' });
  first.ack({ runId, status: 'in_flight' });
  const [b, a] = missions.snapshot();
  assert.notEqual(a.id, b.id);
  assert.equal(a.phase, 'waiting');
  assert.equal(b.phase, 'waiting');
  for (const event of [null, {}, { ...final, sessionKey: 'other' }, { ...final, sessionId: 'other' },
    { ...final, runId: 'other' }, { ...final, yielded: true }, { ...final, state: 'delta' },
    { ...final, isSideResult: true }, { ...final, message: { ...final.message, isSideResult: true } },
    { ...final, state: 'tool.result' }]) missions.event(event);
  assert.equal(changes.length, 4);
  missions.event({ sessionKey, runId: 'second', state: 'final', message: { role: 'assistant',
    content: [{ type: 'thinking', text: 'synthetic hidden' }, { type: 'text', text: 'synthetic answer' }] } });
  assert.deepEqual(missions.snapshot().map(r => r.phase), ['reply', 'waiting']);
  missions.event(final);
  missions.event(final);
  missions.event({ ...final, state: 'error' });
  first.fail();
  assert.deepEqual(notifications, [[], []]);
  assert.equal(changes.length, 6);
  assert.deepEqual(Object.keys(missions.snapshot()[0]).sort(), ['id', 'phase', 'text']);
  assert.doesNotMatch(JSON.stringify(changes), /synthetic|agent:test|second|completed|executed|succeeded/i);
  missions.snapshot()[0].text = 'edited';
  assert.notEqual(missions.snapshot()[0].text, 'edited');
});

test('a final before acknowledgement is private until exact acceptance; failed sends never replay', () => {
  for (const result of [accepted, null, {}, { ...accepted, runId: 'other' }, { ...accepted, status: 'ok' },
    { ...accepted, sessionKey: 'other' }, { ...accepted, sessionId: 'other' }]) {
    const { missions, notifications } = fixture();
    const handle = missions.begin(target);
    missions.event(final);
    missions.event({ ...final, state: 'aborted' });
    assert.equal(missions.snapshot()[0].phase, 'sending');
    assert.equal(notifications.length, 0);
    if (result) handle.ack(result);
    else handle.fail();
    handle.ack(accepted);
    missions.event(final);
    assert.equal(missions.snapshot()[0].phase, result === accepted ? 'reply' : 'unknown');
    assert.equal(notifications.length, result === accepted ? 1 : 0);
  }
});

test('only final assistant text signals a reply, not tool data, silence or errors', () => {
  for (const [patch, expected] of [
    [{ state: 'aborted' }, 'aborted'], [{ state: 'error', errorMessage: 'synthetic' }, 'error'],
    [{ message: { ...final.message, isError: true } }, 'error'],
    [{ message: { ...final.message, stopReason: 'aborted' } }, 'aborted'],
    [{ message: { ...final.message, role: 'tool' } }, 'noReply'],
    [{ message: { role: 'assistant', content: [{ type: 'thinking', text: 'synthetic' }] } }, 'noReply'],
    [{ message: { role: 'assistant', content: ' NO_REPLY ' } }, 'noReply'],
    [{ message: null }, 'noReply'],
  ]) {
    const { missions, notifications } = fixture();
    missions.begin(target).ack(accepted);
    missions.event({ ...final, ...patch });
    missions.event(final);
    assert.equal(missions.snapshot()[0].phase, expected);
    assert.doesNotMatch(missions.snapshot()[0].text, /synthetic|cancelled|stopped/i);
    assert.equal(notifications.length, 0);
  }
});

test('dismiss and lock/privacy clear retire pending handles, timers and buffered replies', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { missions, notifications, changes } = fixture();
  const handle = missions.begin(target);
  missions.event(final);
  const [{ id }] = missions.snapshot();
  assert.equal(missions.dismiss(id), true);
  assert.equal(missions.dismiss(id), false);
  handle.ack(accepted);
  const next = missions.begin({ ...target, runId: 'next' });
  assert.notEqual(missions.snapshot()[0].id, id);
  missions.begin({ ...target, runId: 'waiting' }).ack({ ...accepted, runId: 'waiting' });
  missions.clear();
  const count = changes.length;
  next.ack({ ...accepted, runId: 'next' });
  missions.event({ ...final, runId: 'waiting' });
  t.mock.timers.tick(3600000);
  assert.equal(changes.length, count);
  assert.deepEqual(missions.snapshot(), []);
  assert.equal(notifications.length, 0);
});

test('lost acknowledgements and missed replies expire independently without claiming cancellation', t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { missions, notifications } = fixture();
  missions.begin(target).ack(accepted);
  const lost = missions.begin({ ...target, runId: 'lost' });
  t.mock.timers.tick(1800000);
  lost.ack({ ...accepted, runId: 'lost' });
  missions.event(final);
  assert.deepEqual(missions.snapshot().map(r => r.phase), ['unknown', 'timeout']);
  assert.equal(notifications.length, 0);
});

test('bounded list evicts terminal entries first; invalid and duplicate registrations are inert', () => {
  const { missions, notifications } = fixture();
  const first = missions.begin(target);
  missions.begin(target).fail();
  missions.begin({ sessionKey: '', runId: 'bad' }).ack(accepted);
  assert.equal(missions.snapshot().length, 1);
  const done = missions.begin({ sessionKey, runId: 'done' });
  const [{ id }] = missions.snapshot();
  done.fail();
  for (let i = 0; i < MISSION_LIMIT - 1; i++) missions.begin({ sessionKey, runId: String(i) });
  assert.equal(missions.snapshot().length, MISSION_LIMIT);
  assert.equal(missions.dismiss(id), false);
  missions.event(final);
  missions.begin({ sessionKey, runId: 'overflow' });
  first.ack(accepted);
  assert.equal(missions.snapshot().length, MISSION_LIMIT);
  assert.equal(notifications.length, 0);
  missions.clear();
});

test('desktop notification failure never invalidates a received reply', () => {
  for (const notify of [undefined, () => { throw Error(); }, async () => { throw Error(); }]) {
    const missions = new Missions({ notify });
    missions.begin(target).ack(accepted);
    missions.event(final);
    assert.equal(missions.snapshot()[0].phase, 'reply');
  }
});

test('reviewed chat sends release the editor while earlier runs await replies', async () => {
  const { missions, notifications } = fixture();
  const sends = [];
  const review = new Review({
    destinations: { selected: () => ({ binding: { sessionKey }, sessionId }), refresh: async () => {} },
    audio: { forVoice: async () => ({ inputDevice: 'fixture' }) },
    allowed: () => true, render() {}, edit: async () => 'synthetic draft',
    rpc: async (method, request) => {
      assert.equal(method, 'chat.send');
      const run = { sessionKey: request.sessionKey, sessionId: request.expectedSessionId, runId: request.idempotencyKey };
      sends.push(run);
      const handle = missions.begin(run);
      const result = { status: 'started', runId: run.runId };
      handle.ack(result);
      return result;
    },
  });
  for (let i = 0; i < 2; i++) {
    assert.equal(review.start(), true);
    await review.pending;
    assert.equal(review.busy, false);
    assert.equal(review.phase, 'accepted');
  }
  assert.equal(sends.length, 2);
  missions.event({ ...final, ...sends[0] });
  assert.deepEqual(missions.snapshot().map(row => row.phase), ['waiting', 'reply']);
  assert.equal(notifications.length, 1);
  missions.clear();
});

import { EventEmitter } from 'node:events';

function missionFixture() {
  const missions = new Missions(), sent = [], spoken = [], updates = [];
  const dest = { binding: {sessionKey, nodeId:'node'}, sessionId, agent:'Agent', label:'Work', target:'Device' };
  const pin = JSON.stringify([dest.binding, sessionId, dest.agent, dest.label, dest.target]);
  const handle = missions.begin({ ...target, pin, request:'Example question\n[Quoted material] hidden' });
  const token = missions.details()[0].token;
  const channel = Object.assign(new EventEmitter(), { setTimeout() {}, write(line) { updates.push(JSON.parse(line)); } });
  const review = new Review({
    missions, destinations:{ selected:() => dest, refresh:async () => {} },
    allowed:() => true, render() {}, audio:{forPlayback:async () => 'fake'},
    playback:async (text, device) => spoken.push({text, device}),
    rpc:async (method, args) => { sent.push({method,args}); return {runId:args.idempotencyKey,status:'started'}; },
  });
  return {missions,handle,token,review,channel,dest,sent,spoken,updates};
}

test('private details isolate early, hidden and dismissed content from status and other cards', () => {
  const {missions,handle,token} = missionFixture();
  missions.event({...final,message:{role:'assistant',content:[
    {type:'thinking',text:'secret'}, {type:'text',text:'**12°C**'}, {type:'tool',text:'hidden'}]}});
  assert.equal(missions.answer(token),'');
  handle.ack(accepted);
  assert.equal(missions.details()[0].answer,'');
  assert.equal(missions.details(token)[0].title,'Example question');
  assert.equal(missions.answer(token),'**12°C**');
  assert.doesNotMatch(JSON.stringify(missions.snapshot()),/Example|12°C/);
  missions.begin({...target,runId:'second'}).fail();
  assert.equal(missions.details(token)[0].answer,'');
  assert.equal(missions.forget(token),true);
  assert.equal(missions.answer(token),'');
  assert.equal(missions.details().length,1);
  assert.equal(missions.forget(token),false);
  missions.clear();
  assert.deepEqual(missions.details(),[]);
});

test('play only the selected answer through local speech with no chat or capture',async () => {
  const {missions,handle,token,review,channel,sent,spoken} = missionFixture();
  handle.ack(accepted);
  missions.event({...final,message:{role:'assistant',content:'**12°C**'}});
  assert.equal(review.start(channel,false,false,false,{speak:true,token:'stale'}),false);
  assert.ok(review.start(channel,false,false,false,{speak:true,token}));
  await review.pending;
  assert.deepEqual(spoken,[{text:'12 degrees Celsius',device:'fake'}]);
  assert.deepEqual(sent,[]);
  assert.equal(missions.snapshot().length,1);
});

test('closing the mission panel aborts playback',async () => {
  const {missions,handle,token,review,channel} = missionFixture();
  handle.ack(accepted); missions.event(final);
  const started = Promise.withResolvers();
  review.playback = (_,__,signal) => new Promise((resolve,reject) => {
    started.resolve(signal);
    signal.addEventListener('abort',()=>reject(Error('stopped')));
  });
  review.start(channel,false,false,false,{speak:true,token});
  const signal = await started.promise;
  channel.emit('close');
  await review.pending;
  assert.ok(signal.aborted);
  assert.equal(review.busy,false);
});

test('follow-up requires explicit Send, same physical session and execution binding', async () => {
  for (const mode of ['same','changed','dismiss','changed-on-refresh','close']) {
    const {missions,handle,token,review,channel,dest,sent} = missionFixture();
    handle.ack(accepted); missions.event(final);
    if (mode === 'changed') dest.sessionId = 'replacement';
    review.start(channel,false,true,false,{token});
    assert.equal(sent.length,0);
    if (mode === 'dismiss') missions.forget(token);
    if (mode === 'changed-on-refresh') review.destinations.refresh = async () => { dest.binding.nodeId = 'elsewhere'; };
    if (mode === 'close') channel.emit('close');
    else channel.emit('data','{"action":"send","text":"More detail"}\n');
    await review.pending;
    assert.equal(sent.length,mode === 'same' ? 1 : 0);
    if (sent.length) {
      assert.equal(sent[0].args.expectedSessionId,sessionId);
      assert.equal(sent[0].args.message,'More detail');
      assert.equal(missions.snapshot().length,2);
    }
    missions.clear();
  }
});
