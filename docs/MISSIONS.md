# Missions: follow reviewed chat sends

A mission tracks a chat reply, **not execution**. After explicit Send, the
editor can close and another request can be reviewed while the first awaits
a reply. Check the original chat for the answer, approvals and actual results.
An interruption, error or missing reply does not mean work stopped. Check chat
before resending if delivery is unconfirmed.

The companion tracks up to eight sends in memory, newest first. A new send
replaces the oldest terminal card first, otherwise the oldest pending card.
Observation ends after 30 minutes from submission. Clear list forgets every card, including pending ones. Clearing on desktop lock, Hide text, Gateway disconnect
or shutdown must retire all pending observations as well. None of these actions
cancels, retries or deletes a chat message. There is no history lookup or replay.

Cards contain a local number and fixed status only. They never include drafts,
answers, errors from the Gateway or routing identifiers. Optional desktop
notifications use a fixed message on receipt of a matching assistant text
reply. Enable with `"missionNotifications": true` in the companion config and install `notify-send`. The desktop can retain
notifications and reveal the timing of a reply.

## Briefing reminder

Set `"briefingTime": "08:15"` in the companion config and restart the
companion for a generic desktop reminder at that local time. Both options
default off. The reminder requires an idle, unlocked, connected companion
during the selected minute, runs at most once per day per process, and
never opens audio, fetches data or sends a request. Notifications are
best effort via notify-send and follow desktop notification settings.
Use Draft briefing or Spoken briefing to edit and explicitly submit a prompt.
No automatic spoken announcements or headphone detection.

## Integration contract

- Register with `begin` immediately before the reviewed `chat.send`, using its
  session key, fresh idempotency key as run ID and expected session ID. Pass
  the RPC response to `ack` or call `fail` on rejection. Never wait for a reply
  in the review path.
- Forward only Gateway `chat` payloads to `event`. The run and session key must
  match, as must the physical session ID when supplied by both sides. Only a
  matching started, queued or in-flight acknowledgement admits an early final.
  Deltas, yielded events and side results do not settle a mission.
- Render `snapshot()` on change. Pass the numeric card ID to `dismiss`.
  Call `clear()` at privacy and connection boundaries. Gate the optional
  `notifyMission` callback on explicit opt-in and current privacy state.

Run `node --test test/missions.test.mjs test/review.test.mjs` for synthetic
checks. They do not verify live delivery, desktop notifications or agent results.
