# ADR-011 — FR-13 dispatcher call as an in-app WebRTC voice call (supersedes ADR-010)

> **Repo path:** `docs/adr/ADR-011-fr13-inapp-webrtc-call.md` · Template: SAD Appendix A (Nygard format)
> Working text. It will be humanized when it is copied into the M3 PDF "Design changes" section.

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 1 Dec 2026 |
| **Deciders** | Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif) |
| **Supersedes** | ADR-010 (two-leg Twilio Conference bridge) |
| **Refines** | ADR-006 (live tracking over WebSocket), FR-13 · SAD §3.4.1 Figure 8, Table 4.5 (`POST /api/emergency/{id}/call`), Table 4.12 (external services) |

## Context
FR-13 lets a dispatcher start a voice call with the citizen who raised an SOS alert. The console must never see the citizen's phone number. ADR-010 planned a Twilio Voice conference for this. During setup (H-02, 30 Nov–1 Dec) we found that:
- Twilio sign-up needs a payment card for our team, and the trial does not work reliably for Egyptian numbers;
- the team's rule for M3 is **zero cost and no payment card** for every external service;
- during an active SOS the citizen app already holds an authenticated WebSocket to the Emergency service (`/ws/emergency/{id}/track`, ADR-006), and the dispatcher console holds `/ws/emergency/console`.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| **A. Keep Twilio (ADR-010) and pay** | Real phone (PSTN) call; works when the app is closed | Needs a card and money; Egyptian delivery unreliable on trial; blocks development |
| **B. In-app WebRTC voice call, signalling over our existing WebSockets (chosen)** | Free; no third party sees the call; the phone number is never used at all (stronger privacy than A); audio is encrypted end-to-end (DTLS-SRTP); browser has WebRTC built in, Flutter has `flutter_webrtc` | Works only while the citizen app is running (true during SOS: foreground tracking service); NAT traversal across different networks may need a TURN relay |
| **C. Fake call only** | No work, no risk | No real evidence for FR-13 |
| **D. Ask the citizen to dial a dispatch number (`tel:`)** | Free PSTN call using the citizen's own credit | Citizen starts the call, not the dispatcher, so it does not meet FR-13; the dispatcher's line would be exposed |

## Decision
1. `POST /api/emergency/{id}/call` (DISPATCHER only, allowed from `RECEIVED` onward — unchanged contract) creates the call `id`, emits `CALL_REQUESTED` on `emergency.archive`, and publishes `call.incoming {call_id, emergency_id}` to the citizen's tracking socket through the existing Redis dispatch channel. Response `202 {call_id}`.
2. **Signalling** (SDP offer/answer + ICE candidates) is relayed by the Emergency service between `/ws/emergency/console` and `/ws/emergency/{id}/track`. The service only forwards frames for a `call_id` that belongs to that alert, from the dispatcher who started it and the alert's reporter. It never stores SDP.
3. **Media** flows peer-to-peer between the browser and the phone (Opus audio, DTLS-SRTP). The servers never carry audio.
4. **Status** is derived from signalling events and written as `CALL_STATUS` events (no schema change): `RINGING` when `call.incoming` is delivered → `IN_PROGRESS` when both peers report `connected` → `COMPLETED` on hang-up; `NO_ANSWER` after 30 s without an answer or when the citizen declines (reason in `details`); `FAILED` if the citizen socket is offline or ICE fails.
5. ICE servers come from `WEBRTC_ICE_SERVERS` (JSON). Default: one public STUN server. A TURN server can be added by configuration only; none is needed when both devices are on the same network (the demo setup).
6. `VOICE_PROVIDER` values become `fake | webrtc`. `fake` (CI, laptops without a second device) emits the same `CALL_STATUS` sequence on timers.
7. Removed: `POST /api/emergency/twilio/call-status` and all Twilio voice code and secrets.

## Rationale
Option B keeps FR-13's behaviour (dispatcher-initiated, two-way voice) and its privacy rule at zero cost. It reuses connections that the architecture already has (ADR-006), so it adds a protocol on existing paths, not a new container or SaaS. The SOS intake path (QA 5.1 / ASR-01) is untouched because call setup runs on the call endpoint and the sockets only.

## Consequences
- **Positive:** no cost, no card, no external account; number never used for calls; per-call status still recorded in `emergency_calls`; works on emulator + browser on one laptop for development.
- **Negative:** no call if the citizen app was killed (the SOS screen already falls back to direct-dial 122/123/180); two more WebSocket frame families to test; browser needs microphone permission and a secure context (`http://localhost` or HTTPS).
- **Risks:** strict mobile-carrier NAT can block a direct path → mitigation: demo devices on the same Wi-Fi/hotspot; optional TURN through `WEBRTC_ICE_SERVERS`. Recorded as R-M3-7.
- **Follow-up / ripple:** CLAUDE.md §6, §9; `architecture.md` §3.B FR-13 bullet, §5 externals, §6 ADR register; SAD Table 4.5 note (call-status webhook removed) and WebSocket frame list (Table 4.7/4.8 notes: `call.incoming`, `call.offer`, `call.answer`, `call.ice`, `call.hangup`, `call.updated`); Figure 8 note "call = in-app WebRTC (ADR-011)" in the M3 report; C4 L1/L2 external "Twilio Voice" removed (P7-05). `reporter_phone` is no longer used by FR-13; it is still stored and purged after 90 days as in the SAD, and listed as technical debt for M4.
