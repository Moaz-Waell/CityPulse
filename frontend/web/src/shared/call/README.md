# shared/call — FR-13 in-browser call, dispatcher side (P4-04, ADR-011)

`CallSession` runs one WebRTC audio call for one alert. It is used by the `emergency-live` feature
(`model/useCall.ts`). Frames go over the console socket (`shared/realtime/consoleSocket.ts`).

```ts
const session = new CallSession({ alertId, send: (frame) => socket.send(frame), onChange, onRemoteStream })
await session.start(() => startCall(alertId))   // mic → POST /{id}/call (202) → call.offer
socket.on('call.answer' | 'call.reject' | 'call.ice' | 'call.hangup' | 'call.updated', (f) => session.handleFrame(f))
session.setMuted(true)
session.hangup()                                // sends call.hangup, closes the peer, stops the mic
```

- The mic is requested **before** the POST. If it is denied, nothing is posted (`state.error === 'mic_denied'`).
  If the POST fails, the mic tracks are stopped (`'request_failed'`, `state.requestError` = the ProblemError).
- Inbound ICE is queued until the answer is set. `call.connected` is sent once.
  ICE failure → `call.hangup {reason: "ICE_FAILED"}`. A frame the socket refuses (> 16 KB, socket down) →
  `call.hangup`, `'send_failed'`.
- `call.reject`, `call.hangup` and a terminal `call.updated` (COMPLETED / NO_ANSWER / FAILED) end the session.
- Show the call **status** from `call.updated` (every console gets it), not from the session phase.
  With `VOICE_PROVIDER=fake` no answer arrives, yet the statuses still run QUEUED → RINGING → IN_PROGRESS → COMPLETED.
- Inject `getMedia` / `createPeer` in tests. Never log SDP or candidates (use `shared/lib/logger.ts`).
- Needs a secure context: `http://localhost` or HTTPS (not a plain-HTTP LAN IP).
