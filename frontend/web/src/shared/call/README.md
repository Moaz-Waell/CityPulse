# shared/call — FR-13 in-app WebRTC call (placeholder)

No code yet. Task **P4-04** adds the dispatcher side of the FR-13 call here, as decided in
[ADR-011](../../../../../docs/adr/ADR-011-fr13-inapp-webrtc-call.md):

- `RTCPeerConnection` + `getUserMedia({ audio: true })` (audio only, Opus).
- Signalling over the existing `/ws/emergency/console` socket (`shared/realtime/consoleSocket.ts`):
  `call.offer {sdp}` → citizen, `call.answer {sdp}` / `call.reject` ← citizen, `call.ice {candidate}` and
  `call.hangup` both ways, `call.connected` from each peer, `call.updated {status}` from the server.
  Every frame carries `call_id`.
- ICE servers come from the call API response (`WEBRTC_ICE_SERVERS`).
- Never log SDP or ICE candidates (they contain IP addresses) — use `shared/lib/logger.ts`.
- Needs a secure context: `http://localhost` or HTTPS (not a plain-HTTP LAN IP).
