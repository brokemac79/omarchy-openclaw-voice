# Missions: follow reviewed chat sends

A mission tracks a chat reply, **not execution**. After explicit Send, the
editor can close and another request can be reviewed while the first awaits
a reply. Check the original chat for approvals and actual task results.
An interruption, error or missing reply does not mean work stopped. Check chat
before resending if delivery is unconfirmed.

The companion tracks up to eight sends in memory, newest first. A new send
replaces the oldest terminal card first, otherwise the oldest pending card.
Observation ends after 30 minutes from submission. Clear list forgets every card, including pending ones. Clearing on desktop lock, Hide text, Gateway disconnect
or shutdown must retire all pending observations as well. None of these actions
cancels, retries or deletes a chat message. There is no history lookup or replay.

## Using a card

Right-click the lobster and choose **Missions** after sending a reviewed
request. Each card shows the start of the question (up to 96 characters,
excluding appended document context), status and elapsed time. The clock
stops when the reply arrives or observation ends.

- **Read reply** expands the first 12,000 characters of matched assistant
  text as plain text. Hide it again with the same button.
- **Speak reply** uses the selected local Piper voice and speaker, never
  the microphone. Long replies are abbreviated to 600 characters or less.
  Stop reply or close the panel to silence it. No message is sent.
- **Follow up** opens an editable reference to the question. Add your
  question and press Send. This is a new message in the same chat, not
  a branch or a retry. Return to the original destination first. Changed
  sessions or device bindings block submission rather than rerouting it.
- **Dismiss** removes one card, even a pending one, without cancelling work.
  End live voice or standby before playback or a follow-up.

Titles and replies are kept only in companion memory and delivered through
the private socket to the open controls. Only status labels and numbers are
written to the runtime status file. Restart clears the list; old replies are
not imported. Opening the controls can disclose question excerpts to anyone
looking at your display. Normal OpenClaw chat retention is separate.

Optional desktop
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
