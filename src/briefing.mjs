import { execFile } from 'node:child_process';

// A reminder is never authorization for a chat request, speech or capture.
export function dailyReminder(time, notify = () => {
  execFile('/usr/bin/notify-send', ['OpenClaw Voice', 'Open the Command Centre to request a briefing.'],
    { timeout: 5000, maxBuffer: 4096 }, () => {});
}) {
  if (typeof time !== 'string' || !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return () => {};
  let last;
  return (eligible, now = new Date()) => {
    if (!eligible || now.toTimeString().slice(0, 5) !== time || now.toDateString() === last) return;
    last = now.toDateString();
    notify();
  };
}
