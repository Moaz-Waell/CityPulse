# P4-04 — Completion Report

| Field | Value |
|---|---|
| Task | P4-04 — Web dispatcher live console (dark): alert queue, live map, detail drawer, lifecycle actions, signal-lost, new-alert sound, history, and the FR-13 in-browser WebRTC call (`shared/call`) |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-04-dispatcher-console` @ `8365db4` (last code commit; this report is the commit after it) |
| PR | #46 https://github.com/Moaz-Waell/CityPulse/pull/46 |
| Rebased on `origin/dev` at | `c510523` (P4-03 merge, #45). `origin/dev` did not move during the task |
| Overall status | ⚠️ Complete offline, PR CI green; live rows AC3–AC5 and AC7 pending (Moaz) |

## 1. Summary
- `/dispatcher` is now the live console:
  - a 320 px alert rail (queue + collapsible "Recent") and a MapLibre map with one emergency marker per live alert;
  - the selected alert's track drawn as a line, and a follow-selected toggle;
  - an alert drawer with the lifecycle actions, the call panel, the timeline, the calls and the panic audio;
  - a History drawer.
- **Data flow (R1/R2):** one `ConsoleSocket` feeds a Zustand store.
  - `GET /active` runs after **every** (re)connect. Frames that arrive while it is in flight are applied at once and replayed after the snapshot.
  - A snapshot entry overwrites a stored alert only when its `seq` ≥ the stored one. A live alert missing from the snapshot went final while the socket was down: it moves to Recent, and its final status is read with `GET /{id}`.
  - `alert.updated` and lifecycle `200`s apply only when their `seq` is newer.
- **Actions (R5):** buttons depend on the status and on who handles the alert.
  - Acknowledge opens the classify dialog: branch required for UNCLASSIFIED, sub-types filtered by branch, priority defaulted from §19.2 and editable.
  - False alarm requires a reason.
  - `409`/`403` reload the alert and show what the problem means.
  - `503` disables the buttons and shows "Wait N s", using `max(back-off, Retry-After)`.
  - No phone number exists anywhere in the console.
- **FR-13 call (R7):** `shared/call/CallSession`.
  - Order: mic **before** the POST, then `POST /{id}/call`, then `call.offer` with the `202`'s `ice_servers`.
  - Inbound ICE is queued until the answer is set. `call.connected` is sent once. ICE failure sends `call.hangup {reason: "ICE_FAILED"}`.
  - Reject, hangup or a terminal `call.updated` closes the peer and stops the mic.
  - A frame the socket refuses (> 16 KB or socket down) ends the call with `call.hangup`.
  - The status line comes only from `call.updated`, so `VOICE_PROVIDER=fake` works with no answer ever arriving.
- **Socket:** `4401` refreshes the token once and reconnects; a second `4401` before any frame arrives stops. `4403` stops. `1013` and every other code back off (never a logout).
- **Sound and alerts (R6):** one Web Audio tone per new RECEIVED alert, with a mute setting saved in `localStorage` and "Click to enable sound" until the browser allows audio. Each new alert also gets an emergency toast that never auto-dismisses.
- **Gateway:** the console CSP gets `media-src 'self' __STORAGE_ORIGIN__`, so the presigned panic audio can play.

## 2. Files created / edited
All web paths are under `frontend/web/`.

| Path | Action | What changed |
|---|---|---|
| `src/shared/realtime/consoleSocket.ts` (+ test) | edited | Typed frames per `dispatch.py`: `alert.updated.sub_type`; nullable `last_ts`, `acc`, `call_id`, `status`; `signal.back`; inbound `call.answer`/`call.reject`/`call.ice`/`call.hangup`. Typed `send()` for the 4 console call frames (refused when not open or > 16 KB, never logged). `onOpen()` hook. Close codes `4401` refresh → reconnect (no loop), `4403` stop, everything else back-off |
| `src/shared/call/callSession.ts` (+ test) | created | `CallSession`: mic → POST → peer → offer, trickle ICE, inbound ICE queue, `call.connected` once, ICE_FAILED hangup, mute, hang-up (also while the POST is in flight), refused-frame hangup, setup-failure hangup. Injectable `getMedia`/`createPeer`/`send`. Logs ids and error names only |
| `src/shared/call/iceServers.ts`, `index.ts` | created | Narrow `ice_servers` (`{[k]: unknown}[]`) to `RTCIceServer[]`; public exports |
| `src/shared/call/README.md` | edited | Placeholder replaced by a usage note |
| `src/features/emergency-live/api/emergencyApi.ts` | created | Table 4.5 calls on the generated `openapi-emergency` types only |
| `src/features/emergency-live/api/queries.ts` | created | `useAlertDetail`, `useHistory` (infinite, cursor), `useLifecycle` |
| `src/features/emergency-live/model/store.ts` (+ test) | created | Live store, seq rule, snapshot merge (3a/3b), replay buffer, track ≤ 200, 10 s fade, `queueOf`/`recentOf` |
| `src/features/emergency-live/model/actions.ts` (+ test) | created | Buttons by status/handler, "You"/"another dispatcher", problem → meaning, §18 wait |
| `src/features/emergency-live/model/sound.ts` (+ test) | created | `NewAlertNotifier` (once per alert), Web Audio tone, mute in `localStorage` |
| `src/features/emergency-live/model/useEmergencyLive.ts` | created | Controller: socket, store, sync after every open, toasts and sound, one call per console, alert reload |
| `src/features/emergency-live/model/{labels,useNow,useCountdown}.ts` | created | l10n keys by code, clocks, 1 s ticker, "wait N s" countdown |
| `src/features/emergency-live/ui/AlertQueue.tsx`, `AlertQueueRow.tsx` | created | CpAlertQueueRow (32 px, chip, tag, sub-type, elapsed tnum turning amber > 60 s, KYC hint, call and signal icons, status badge, slide-in + pulse), listbox keyboard, Recent |
| `src/features/emergency-live/ui/AlertMap.tsx` | created | DOM markers (red + branch glyph, RECEIVED pulse, signal-lost grey + dashed amber + "Signal lost · N s"), track line, follow toggle; reuses `CpMapContainer` |
| `src/features/emergency-live/ui/AlertDrawer.tsx` | created | Live or read-only drawer: facts, actions, call panel, audio (one refetch, then "Audio not available"), timeline, calls |
| `src/features/emergency-live/ui/{ActionBar,ClassifyDialog,FalseAlarmDialog,CallPanel,SoundToggle,ConnectionBanner,HistoryList,HistoryDrawer}.tsx` | created | R5–R8 UI. `ActionBar.test.tsx` and `CallPanel.test.tsx` cover them |
| `src/features/emergency-live/ui/emergencyLive.css` | created | Row slide-in + pulse, fade, marker styles (tokens only) |
| `src/features/emergency-live/test/{fixtures.ts,harness.tsx}` | created | Synthetic alerts (no names or phones), fake WebSocket, fake tone, providers |
| `src/features/emergency-live/index.ts` | edited | Public API |
| `src/pages/DispatcherConsolePage.tsx` (+ test) | edited / created | Composes the console |
| `src/pages/DispatcherHistoryPage.tsx` | created | `/dispatcher/history` (DISPATCHER + MANAGER) |
| `src/shared/i18n/{en,ar}.json` | edited | Appended `dispatcher.*`, `sos.subType.*`, `call.*`, `nav.sosHistory` |
| `infra/nginx/snippets/csp.conf` | edited | `media-src 'self' __STORAGE_ORIGIN__` (+ comment) |

### Out-of-scope edits (files not listed in the Task Prompt; all approved in the plan reply unless noted)
| Path | Why it was necessary |
|---|---|
| `infra/nginx/snippets/csp.conf` | Without `media-src` the CSP falls back to `default-src 'self'`, so the browser blocks `<audio src=presigned MinIO URL>`. `40-storage-origin.sh` runs `sed "s\|__STORAGE_ORIGIN__\|$ORIGIN\|g" "$TEMPLATE" > "$TARGET"`. The `g` flag replaces both placeholders on the one CSP line. Simulated fill with `http://localhost:9000`: **0** `__STORAGE_ORIGIN__` left. I had also touched that script's `echo` text; that change was reverted, so the script is unchanged |
| `frontend/web/src/shared/api/{http,problem}.ts` (+ tests) | `ProblemError.retryAfterS` (parsed `Retry-After` seconds). Nothing in web code read the header, and the §18 wait rule needs it |
| `frontend/web/src/shared/auth/roles.ts`, `src/app/router.tsx` (+ `router.test.tsx`), `src/app/layouts/ConsoleLayout.tsx` | R8: `/dispatcher/history` route + "SOS history" nav item. The nav links got `end`, so "Live SOS" is not highlighted on the history page. Side effect: the route-theme rule makes this page dark for MANAGER too |
| `frontend/web/src/entities/emergency.ts` (+ test) | `QUEUED` added to `CALL_STATUSES`, plus `isCallActive`. The §19.2 sub-type catalog (`SUB_TYPES`, `subTypesFor`, `defaultPriority`, `isSubTypeOf`) is mirrored by hand |
| `frontend/web/src/shared/realtime/wsUrl.ts` (+ test) | **Not in the plan.** `VITE_WS_BASE` was declared in `vite-env.d.ts`, but nothing read it. `wsUrl()` builds `ws(s)://<host>/ws/emergency/console` (or uses `VITE_WS_BASE`) and never puts a token in the URL |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: lint 0 problems, typecheck 0 errors, 458/458 tests, build ok; boundaries rules are part of `npm run lint`; `gen:api` diff empty after the final rebase |
| AC2 | ✅ | §5 maps every R9 item to its tests |
| AC3 | pending — live check by Moaz | §4b |
| AC4 | pending — live check by Moaz | §4b |
| AC5 | pending — live check by Moaz | §4b |
| AC6 | n/a here | Checked in P4-05 AC6 / Gate G5 |
| AC7 | pending — live check by Moaz | Needs the live stack. Arabic screenshot waived until P6-02 (architect decision) |
| AC8 | ✅ | Report written. PR #46 CI: `agent-docs` pass 5s · `no-ai-attribution` pass 5s · `protected-docs` pass 6s · `web` pass 1m12s |

## 4. Verification commands — real results
```text
$ cd frontend/web && npm ci
found 0 vulnerabilities

$ npm run gen:api && git diff --stat src/shared/api/generated
gen:api: wrote src/shared/api/generated/openapi-civic.ts
gen:api: wrote src/shared/api/generated/openapi-emergency.ts
gen:api: wrote src/shared/api/generated/openapi-identity.ts
(no diff — at branch start and again after the final rebase on c510523)

$ npm run lint
> eslint . --max-warnings 0
(exit 0, no output)

$ npm run typecheck
> tsc -b --noEmit
(exit 0)

$ npm test -- --run
 Test Files  35 passed (35)
      Tests  458 passed (458)

$ npm run build
dist/assets/index-B3cm6jf7.css   126.25 kB │ gzip:  26.78 kB
dist/assets/index-DZ2TE6y6.js  1,906.37 kB │ gzip: 544.22 kB
✓ built in 3.63s
(only the existing "chunk > 500 kB" warning; main chunk 1.81 MB → 1.91 MB, §18 accepted limit)
```
Not run (D-M3-22, 8 GB laptop): `docker compose up -d --build && make smoke` and the simulator. They are in §4b.

**PR CI** (`gh pr checks 46`):
```text
agent-docs	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48064974772/job/147472514833	
no-ai-attribution	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48064974772/job/147472514840	
protected-docs	pass	6s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48064974772/job/147472514154	
web	pass	1m12s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48064974702/job/147472513853	
```

### 4b. Live verification by proxy (D-M3-22)
Setup:
```bash
docker compose up -d --build && make smoke
```
Then open `http://localhost:8080/dispatcher` and sign in as Dina (`+201000000002` / `SEED_USER_PASSWORD`). The console is dark by default.

| Step | Run by | Result | Evidence |
|---|---|---|---|
| **AC3**: `cd backend && uv run python scripts/simulate_sos.py --citizen sara --points 40 --pause-after 10 --pause-s 20`. Click once on the page first, so the browser allows sound. Expect: the row and a pulsing marker appear < 1 s after the `201`; one tone and one emergency toast; the track line grows every ~3 s; during the pause the marker turns grey with a dashed amber ring and "Signal lost · N s" (~15–20 s after the last point); after resume it clears | Moaz | pending — live check by Moaz | `docs/m3/reports/assets/P4-04-live-*.png` |
| **AC4**: acknowledge an UNCLASSIFIED alert as AMBULANCE / HEART_BREATHING / P1 → Dispatch → On scene → Close. The simulator prints `status` frames and `4000`. Karim, in a second browser profile, then tries Acknowledge or an action and sees "Another dispatcher is handling this alert." with disabled buttons. The History drawer shows the closed alert with its timeline | Moaz | pending — live check by Moaz | |
| **AC5a**: `VOICE_PROVIDER=fake` → open an active alert → Call → mic prompt (on `http://localhost:8080`) → status "Calling…" → "Ringing" → "In call 00:0N" → "Call ended" | Moaz | pending — live check by Moaz | |
| **AC5b**: `VOICE_PROVIDER=webrtc docker compose up -d emergency` + simulator `--answer-calls` → Call → "Ringing" → "No answer" (declined) | Moaz | pending — live check by Moaz | |
| **Panic audio**: an alert with audio → the drawer player plays (CSP `media-src`). A missing clip shows "Audio not available" | Moaz | pending — live check by Moaz | |
| **AC7 screenshots**: queue + map + drawer, the classify dialog, the call panel, signal lost, all dark, plus one Arabic. No real names or phone numbers. Arabic screenshot waived until P6-02 (architect decision) | Moaz | pending — live check by Moaz | `docs/m3/reports/assets/P4-04-*.png` |

**Arabic screenshot:** the console has no language switch yet. Nothing calls `setLanguage`, and §18 schedules the switch for P6-02. I did not add one: it is not in this task's scope. Unless the architect waives the Arabic screenshot until P6-02, it needs a temporary local `setLanguage('ar')` call in the browser build. That call must not be committed.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | RECEIVED rows would slide in but never pulse in the real build (jsdom could not show it) | The feature CSS is unlayered, so `.cp-row-in { animation }` beat Tailwind's layered `animate-cp-pulse`. Confirmed in `dist/assets/index-*.css` | One rule names both animations (`.cp-row-in.cp-row-pulse`). It uses its own `cp-row-pulse` keyframes. Under reduced motion, `cp-pulse-ring` still shows the static ring |
| 2 | Panic audio missing from storage would flip between the player and the text on every play | The block was keyed by `audio_url`. Each error refetched, the URL changed, and the block remounted | Errors are counted per opened alert above the block: one refetch, then "Audio not available" for good. Test `panic audio: one refetch…` |
| 3 | `GET /active` "replaces the store" would lose frames that arrive during the request and would wipe Recent | Race between the request and the socket | Replay buffer + seq ≥ merge + gone → Recent (approved notes 3a/3b) |
| 4 | Node string edits failed on some files | Some working-copy files are CRLF (`core.autocrlf=true`) | Switched to line-ending-safe edits; git normalises to LF |

**R9 → tests (AC2):**

**Store `seq` rule**
- `store.test.ts` "applies alert.updated only when its seq is newer"
- "a lifecycle 200 (AlertView) follows the same seq rule"
- "a snapshot entry overwrites only when its seq ≥ the stored seq (3a)"
- "frames that arrive while GET /active is in flight are replayed on top of the snapshot"
- "a live alert missing from the snapshot went final while offline → Recent, out of the queue (3b)"

**Queue ordering**
- "RECEIVED first, then P1 → P3, then oldest first"
- "final alerts stay in the queue for 10 s (fading), then only in Recent"

**Frame handling (each type)**
- `store.test.ts`: alert.new / position (cap 200) / signal.lost-back / call.updated / terminal-call tests
- `consoleSocket.test.ts` "delivers every console frame type, incl. call frames and signal.back"
- Page tests "alert.new: row + marker…", "alert.updated applies only newer seq…", "position moves the marker; signal.lost…"

**Action buttons per status and handler**
- `actions.test.ts` (5 tests)
- `ActionBar.test.tsx`:
  - "RECEIVED: Acknowledge + False alarm…"
  - "non-handler sees disabled buttons with the reason"
  - "handler: Dispatch posts {}…"
  - "final alerts show no actions"

**Classify dialog validation**
- "UNCLASSIFIED: branch is required; sub-types follow the branch; priority defaults from §19.2"
- "priority stays editable…"
- "False alarm requires a reason, then posts it"

**Problem mapping**
- `409`/`403`/`503`/`CALL_IN_PROGRESS`/fallback in `actions.test.ts`
- `ActionBar.test.tsx`: "409 ALREADY_HANDLED_BY_OTHER…", "403 NOT_HANDLER…", "503: buttons stay disabled while 'wait N s'…"
- `CallPanel.test.tsx`: "409 CALL_IN_PROGRESS…", "503 from POST /call…"
- `http.test.ts` / `problem.test.ts`: Retry-After

**Sound once per alert + mute**
- `sound.test.ts` (5 tests)
- Page test "alert.new: … sound once per alert, not per frame; mute stops it"
- Page test "shows 'Click to enable sound'…"

**`CallSession` with fake peer and media**
- Offer sent: "asks for the mic first, then POSTs, then sends call.offer…"
- ICE queued before the answer: "queues inbound ICE until the answer is applied…"
- `call.connected` sent once: "sends call.connected exactly once…"
- Reject/hangup cleanup stops tracks: the `it.each` covering reject, server hangup and terminal `call.updated`, plus "Hang up sends call.hangup…"
- ICE failure → hangup reason: "ICE failure ends the call with call.hangup {reason: ICE_FAILED}"
- Plus the refused-frame, setup-failure and in-flight hang-up tests

**No SDP in logger calls**
- "never passes SDP or ICE candidates to the logger" (spies on all 4 levels)
- `consoleSocket.test.ts` "send(): … never logs the frame"

**Page renders with a mocked socket**
- `DispatcherConsolePage.test.tsx` (10 tests), including the reconnect (`1013`) / Recent test, keyboard ↑/↓/Enter, history and "never a phone number"

**Socket close codes**
- `4401` refresh tests (3), "4403 … never retries", "1013 … not a logout"

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `CpToast` shows one toast at a time (DS §6), so a second new alert replaces the first alert's emergency toast | Only the newest new-alert toast is visible. The queue still shows every alert, pulsing | Accepted (approved note 6). A stacked toast list would be a DS change |
| 2 | `CpDrawer` is modal (Radix Dialog with overlay). While the alert drawer is open, the queue, the map and the toast's close button cannot be clicked | The dispatcher closes the drawer to act on a new alert. Sound and toast still announce it | A `modal={false}` option on `CpDrawer` (shared DS change) → P7 polish or the DS owner |
| 3 | A frame refused during a reconnect (socket not open) ends the call. The `call.hangup` cannot be sent either | The server ends the call by itself: QUEUED 5 s → FAILED `CITIZEN_OFFLINE`, RINGING 30 s → NO_ANSWER. Meanwhile a second Call shows `CALL_IN_PROGRESS` | Acceptable for M3 |
| 4 | After a page reload the track line restarts from `GET /active`'s `last_position` (no trail endpoint) | Earlier points of a running alert are not redrawn | Contract gap 7 in §9 |
| 5 | The console has no language switch | The Arabic AC7 screenshot needs a temporary local switch | P6-02 (§18 follow-up) |
| 6 | Main JS chunk 1.91 MB (was 1.81 MB) | Same accepted limit as §18 | Code-split the console routes later |
| 7 | The panic-audio `<audio>` has an empty `<track kind="captions">` (jsx-a11y) | Raw panic audio has no transcript | None |
| 8 | Lifecycle actions are not resent automatically after a `503`; the dispatcher presses again when "Wait N s" ends | Deliberate: a dispatcher action should not fire by itself later | Confirm with the architect if automatic resend is wanted |

## 7. Manual human steps needed
- [ ] Moaz: run the §4b steps on this branch, save the screenshots to `docs/m3/reports/assets/P4-04-*.png` (no real names or phone numbers), and commit the §4b results before the merge.
- [ ] Rebuild the gateway image (`docker compose up -d --build`) so the new CSP `media-src` is served.
- [ ] For AC5b: `VOICE_PROVIDER=webrtc docker compose up -d emergency`. Afterwards switch back with `docker compose up -d emergency`.

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes match Table 4.5 / §19.5 / §19.8. Only generated types are used, and nothing new was invented. Gaps are listed in §9
- [x] eslint `boundaries` passes (part of `npm run lint`). Pages reach the feature only through `index.ts`; the page test imports `test/` helpers with the same documented disable as `CivicMapPage.test.tsx`
- [x] No secrets or PII: fixtures are synthetic UUIDs. No phone or reporter id is requested or shown (a page test checks the drawer text). SDP and candidates are never logged (spy tests)
- [x] OpenAPI: no route changed. `gen:api` diff is empty
- [x] Design System: tokens only. The guard test (no raw hex, no arbitrary values) passes. Overlay layers: map control `z-20`, drawers/dialogs `z-40` (CpDrawer/CpDialog), toasts `z-50`
- [x] No AI attribution in any commit
- [x] Commits authored by `david-atef26`

## 9. Proposed design changes / contract gaps (for the architect)
| Proposal / gap | Reason | Affected docs |
|---|---|---|
| **Sub-type catalog endpoint** (e.g. `GET /api/emergency/sub-types` → `{branch: [{code, default_priority}]}`) | §19.2 is mirrored by hand in `entities/emergency.ts` (web) and will be again in the app. One source avoids drift | architecture §19.2, SAD Table 4.5 |
| Gap 1: `alert.new` carries no `seq`, `handled_by`, `accuracy_m`, `audio_available` or timestamps | The console assumes seq 1 (§19.4 intake writes seq 1) and inserts only if the id is unknown | SAD Table 4.7, §19.8 |
| Gap 2: `alert.updated` carries `sub_type` (backend, P4-01 architect decision) but no timestamps or `audio_available` | Docs sync for `sub_type`. The console refetches `GET /{id}` for the open alert after each update | SAD Table 4.7 |
| Gap 3: `call.updated` has no `seq`, and its `call_id`/`status` may be `null` | The console ignores null frames and never moves a call back from a terminal status | SAD Table 4.7, §19.8 |
| Gap 4: `signal.lost.last_ts` may be `null` | Falls back to the last known point, then to the time the frame arrived | §19.8 |
| Gap 5: `CallStartedOut.ice_servers` is `{[k]: unknown}[]`, and the call `status` fields (`CallOut`, `CallRecordOut`, `CallStartedOut`) are plain `string`, not an enum | The client narrows them by hand. Typed OpenAPI models would let `gen:api` carry them | `docs/api/openapi-emergency.json` |
| Gap 6: an inbound `call.ice` candidate may be an object or a bare string (P4-02 §10) | A string is applied as `{candidate, sdpMid: "0", sdpMLineIndex: 0}` (audio only, one m-line) | §19.8 |
| Gap 7: no trail read for consoles (`GET /active` has `last_position` only) | A reloaded console cannot redraw a running alert's earlier track | §19.5 |
| No staff-name lookup for `handled_by` | The console can only show "You" / "Another dispatcher" | §19.5 |
| `CpAlertQueueRow` "distance" (DS §6) | The console has no reference point, so the column is omitted | DESIGN_SYSTEM §6 |

## 10. Notes for the next task / reviewer (P4-05, P7-01, P7-04)

### Call frames the console sends (after `202 {call_id, ice_servers}`)
1. `getUserMedia({audio: true, video: false})` runs **before** `POST /{id}/call`.
   - Mic denied → nothing is posted.
   - POST fails → the mic tracks are stopped.
2. `{"type":"call.offer","id":"<alert>","call_id":"…","sdp":"v=0…"}`, sent right after the `202`.
3. `{"type":"call.ice","id","call_id","candidate":{candidate, sdpMid, sdpMLineIndex, usernameFragment}}`, one per local candidate. The `null` end-of-candidates is not sent.
4. `{"type":"call.connected","id","call_id"}`, sent **once**, on `connectionState === "connected"`.
5. `{"type":"call.hangup","id","call_id"}`, sent on Hang up, page unmount, a refused frame or a setup failure. With `"reason":"ICE_FAILED"` when `connectionState === "failed"`.

Inbound handling:
- `call.answer` sets the remote description, then flushes the queued ICE.
- `call.ice` (object or string) is queued until the answer is set.
- `call.reject`, `call.hangup` (any reason) and `call.updated` COMPLETED / NO_ANSWER / FAILED close the peer and stop the mic.
- Frames with another `id` or `call_id` are ignored. One call per console.

### Store shape (`@/features/emergency-live` → `LiveState`)
```ts
alerts: Record<id, {
  view: AlertViewOut; seq: number;
  lastPosition: {lat, lng, acc, ts} | null; track: [lng, lat][] /* ≤ 200 */;
  signalLost: boolean; signalLostSince: string | null;
  call: {callId, status, inProgressAt /* local ms of first IN_PROGRESS */} | null;
  finalAt: number | null /* local ms */; goneFromActive: boolean; seenAt: number /* local ms */
}>
syncing; buffer; beginSync(); endSync(); applySnapshot(items, now); applyFrame(frame, now); applyView(view, now)
```

### QA 5.1 "alert visible" timing (P7-01)
- Each queue row calls `performance.mark('cp:alert-visible:<id>')` in its first effect after commit, so the mark lands just after the DOM is written.
- In Playwright: wait for `[data-testid="alert-row"][data-alert-id="<id>"]`, then read `performance.getEntriesByName('cp:alert-visible:<id>')[0].startTime + performance.timeOrigin`. Compare it with the simulator's `t=<epoch ms>` or the k6 `201` time.

### Playwright selectors (P7-04)
- **Queue:** `alert-queue` (listbox), `alert-row` (`data-alert-id`, `data-status`, `aria-selected`), `elapsed` (`data-stale`), `kyc-hint`, `row-signal-lost`, `recent-toggle`, `recent-row`.
- **Map:** `sos-marker` (`data-alert-id`, `data-selected`, `data-signal-lost`), `signal-lost-label`, `follow-toggle`.
- **Drawer:**
  - `alert-drawer-body` (`data-alert-id`), `handled-by`, `timeline`, `calls`, `audio-player` / `audio-unavailable`;
  - `action-bar`, `action-acknowledge|dispatch|on-scene|close|false-alarm`, `action-hint`, `action-problem`;
  - `classify-submit` (selects labelled Branch / Emergency type / Priority), `false-alarm-submit` (textarea labelled Reason);
  - `call-panel`, `call-start`, `call-status` (`data-call-status`), `call-mute`, `call-hangup`, `call-error`.
- **Other:** `sound-toggle`, `sound-enable`, `connection-banner` (`data-state`), `history-open`, `history-list`, `history-row`, `history-more`.

### For P4-05 (app)
- The console sends `call.offer` right after the `202`, which comes after `call.incoming`.
- It sends `call.connected` only once its own peer is connected.
- It ends with `call.hangup` (no `reason`, or `ICE_FAILED`).

### Test harness
`src/features/emergency-live/test/harness.tsx` has:
- `FakeSocket`, a hand-driven WebSocket;
- `fakeSocketFactory`, to pass as `useEmergencyLive({createSocket})` or `<DispatcherConsolePage liveOptions={…}>`;
- `fakeTone`;
- `renderWithProviders`.
