# ADR-010 — FR-13 dispatcher call implemented as a two-leg Twilio Conference bridge

> **Repo path:** `docs/adr/ADR-010-fr13-twilio-conference-bridge.md` · Template: SAD Appendix A (Nygard format)
> **⚠ Superseded by ADR-011 (1 Dec 2026).** Twilio needed a payment card and its trial did not work reliably in Egypt, so FR-13 is now an in-app WebRTC call. This record is kept unchanged below as design history (M3 rubric: "new or superseded ADRs").

| Field | Value |
|---|---|
| **Status** | **Superseded by ADR-011** (was Accepted 29 Nov 2026) |
| **Date** | 29 Nov 2026 (superseded 1 Dec 2026) |
| **Deciders** | Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif) |
| **Refines** | ADR-006 (live tracking), ADR-008 (JWT `phone` claim) · FR-13 · SAD §3.4.1 Figure 8, Table 4.5 (`POST /api/emergency/{id}/call`), Table 4.12 (Twilio) |

## Context
FR-13 lets a dispatcher start a call to the citizen who raised an SOS alert, without the console ever seeing the citizen's number. The M2 design said the Emergency service "rings the dispatcher's line and bridges to the citizen". The usual way to do that is to call the dispatcher and, when they answer, run TwiML `<Dial><Number>citizen</Number></Dial>`.

During M3 setup we checked the Twilio trial account we will use for development and the demo:
- `<Dial><Number>` (and `<Dial><Client>`, `<Dial><Sip>`) is **blocked on trial accounts**; Twilio replaces it with a "not available" message.
- `<Dial><Conference>` **is supported** on trial, with the room name forced to the account SID, a 10-minute limit per call, and caller ID restricted to verified numbers.
- Calls go only to verified numbers (max 5) inside the sign-up country.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| **A. Keep `<Dial><Number>` and upgrade the account** | Simplest TwiML; matches M2 wording | Costs money before the demo; does not work on the trial we have; development blocked until paid |
| **B. Two outbound legs joined in a Conference (chosen)** | Works on trial **and** after upgrade with the same code; citizen number still stays server-side; each leg has its own status callback, so `emergency_calls` can record who answered | Two Twilio calls per FR-13 use (2× minutes); on trial only one bridged call at a time (room name forced to account SID) |
| **C. Fake call only (no Twilio Voice)** | No cost, no limits | Does not prove the real integration; weak evidence for FR-13 |

## Decision
`POST /api/emergency/{id}/call` (DISPATCHER only, from `RECEIVED` onward) makes the Emergency service's **Call** controller:
1. create the call `id` and emit `CALL_REQUESTED` on `emergency.archive` (unchanged);
2. place **leg A** to the dispatcher's line and **leg B** to the citizen (`reporter_phone` read from `emergency:alert:{id}` in Redis), both with inline TwiML `<Dial><Conference>cp-{call_id}</Conference></Dial>`, caller ID = our Twilio number;
3. store both Twilio call SIDs in the Redis alert hash;
4. receive signed status callbacks for both legs on `POST /api/emergency/twilio/call-status` and emit `CALL_STATUS` events.

A `VOICE_PROVIDER` switch selects `twilio` (shared dev + demo) or `fake` (laptops, CI).

## Rationale
Option B keeps the FR-13 behaviour and the privacy rule and works on the account we expected to have, with no code change after an upgrade.

## Consequences
- **Positive:** FR-13 demonstrable live; same code on trial and paid; per-leg status.
- **Negative:** double voice minutes; one concurrent bridged call on trial; callbacks need a public HTTPS URL.
- **Risks:** Egyptian-destination calls may be limited by carrier/country rules (O-03, R-10).

## Why it was superseded (1 Dec 2026)
H-02 showed Twilio sign-up needs a payment card for our team and live delivery in Egypt is unreliable. The team adopted a zero-cost, no-card rule for M3. ADR-011 replaces the PSTN bridge with an in-app WebRTC voice call whose signalling uses the existing Emergency WebSockets.
