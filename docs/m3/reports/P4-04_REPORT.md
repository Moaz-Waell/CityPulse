# P4-04 — Completion Report

| Field | Value |
|---|---|
| Task | P4-04 — Web dispatcher live console (dark): alert queue, live map, detail drawer, lifecycle actions, signal-lost, new-alert sound, history, and the FR-13 in-browser WebRTC call (`shared/call`) |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-04-dispatcher-console` @ `1d7c0c2` (last code commit, after the live-check fixes; the report commits follow it) |
| PR | #46 https://github.com/Moaz-Waell/CityPulse/pull/46 |
| Rebased on `origin/dev` at | `c510523` (P4-03 merge, #45). `origin/dev` did not move during the task |
| Overall status | ✅ Complete: offline green, live check by Moaz passed (AC3–AC5, panic audio, AC7) after 4 web fixes found in the live check (`f0e12ff`, `96a590d`, `b65e7ff`, `1d7c0c2`) |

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
| `src/features/emergency-live/model/useEmergencyLive.ts`, `src/pages/DispatcherConsolePage.test.tsx` | edited (live-check fix, Moaz, `f0e12ff`) | A terminal `call.updated` re-reads the open alert after `CALL_ARCHIVE_LAG_MS` (1.5 s), so the drawer's Calls list shows the ended call. New page test |
| `src/shared/call/callSession.ts` (+ test) | edited (live-check fix, Moaz, `96a590d`) | Frames for the alert that arrive while `POST /call` is in flight are buffered (max 16) and replayed once the `202` names the call. A call that already ended sends no offer and no hang-up, and stops the mic. 3 new tests |
| `src/features/emergency-live/ui/AlertQueueRow.tsx`, `src/shared/design-system/components/CpBranchTag.tsx` (+ test), `src/pages/DispatcherConsolePage.test.tsx` | edited (live-check fix, Moaz, `b65e7ff`) | Two-line 48 px queue row (architect decision). Line 1: chip, branch tag, elapsed, status badge (never shrinks). Line 2: sub-type (ellipsis), KYC hint, signal-lost and call icons; new test ids `row-line-1` / `row-line-2`. `CpBranchTag` wraps its label in a `min-w-0 truncate` span, so the label ellipsizes only when a parent gives it less room (looks the same everywhere else; its test finds the tag through `closest('[data-branch]')`). New page test |
| `src/features/emergency-live/ui/CallPanel.tsx` (+ test), `src/features/emergency-live/ui/AlertDrawer.tsx`, `src/pages/DispatcherConsolePage.test.tsx` | edited (live-check fix, Moaz, `1d7c0c2`) | While this console's own call is active, a previous call's final status (other `call_id`) is ignored, so Call shows "Calling…" at once. `data-testid="calls-empty"` on "No calls yet." |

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
| AC1 | ✅ | §4 (rerun on the final branch): lint 0 problems, typecheck 0 errors, 464/464 tests, build ok; boundaries rules are part of `npm run lint`; `gen:api` diff empty |
| AC2 | ✅ | §5 maps every R9 item to its tests |
| AC3 | ✅ live (Moaz) | §4b: visible 9 ms after the `201` (regression on the final build: ≈1 ms), one tone, pulse in the real build, track +1 point every ~3.0 s, signal lost 19.7 s / 17.9 s after the last point, cleared on resume. Queue row overflow found and fixed (two-line row, `b65e7ff`, §5 #7) |
| AC4 | ✅ live (Moaz) | §4b: UNCLASSIFIED → AMBULANCE / HEART_BREATHING / P1 → dispatch → on scene → close; simulator got 4 `status` frames + `4000`; Karim got a real `409 ALREADY_HANDLED_BY_OTHER` through the UI; history timeline has all 5 statuses |
| AC5 | ✅ live (Moaz), after fix `96a590d` | §4b: fake Calling… → Ringing → In call → Call ended; webrtc decline → "No answer", no offer sent after the decline; mic prompt confirmed by Moaz |
| AC6 | n/a here | Checked in P4-05 AC6 / Gate G5 |
| AC7 | ✅ live (Moaz) | 6 dark screenshots in `docs/m3/reports/assets/P4-04-*.png`, checked: no real name, phone number or token. Arabic screenshot waived until P6-02 (architect decision) |
| AC8 | ✅ | Report written. PR #46 CI on `4aba213` (after the live-check fixes): `agent-docs` pass 9s · `no-ai-attribution` pass 5s · `protected-docs` pass 5s · `web` pass 57s |

## 4. Verification commands — real results
Rerun by Moaz on the final branch (HEAD `1d7c0c2`, after the live-check fixes `f0e12ff`, `96a590d`, `b65e7ff`, `1d7c0c2`), 2026-12-08:
```text
$ cd frontend/web && npm ci
added 566 packages, and audited 573 packages in 29s
found 0 vulnerabilities

$ npm run gen:api && git diff --stat src/shared/api/generated
gen:api: wrote src/shared/api/generated/openapi-civic.ts
gen:api: wrote src/shared/api/generated/openapi-emergency.ts
gen:api: wrote src/shared/api/generated/openapi-identity.ts
(no diff)

$ npm run lint
> eslint . --max-warnings 0
(exit 0, no output)

$ npm run typecheck
> tsc -b --noEmit
(exit 0)

$ npm test -- --run
 Test Files  35 passed (35)
      Tests  464 passed (464)      (458 + 1 from f0e12ff + 3 from 96a590d + 1 from b65e7ff + 1 from 1d7c0c2)

$ npm run build
dist/assets/index-B3cm6jf7.css   126.25 kB │ gzip:  26.78 kB
dist/assets/index-DOoNvEg1.js  1,907.26 kB │ gzip: 544.45 kB
✓ built in 2.09s
(only the existing "chunk > 500 kB" warning, §18 accepted limit)
```
Stack (Moaz's laptop): `docker compose up -d --build` then `SMOKE_STRICT=1 bash infra/scripts/smoke.sh` → every container healthy, the 3 OpenAPI documents and JWKS `200`, console `200`, `/api/nope` `404`, CSP `img-src` allows `http://localhost:9000`, worker started, "smoke: done". `curl -sI /dispatcher` CSP: `media-src 'self' http://localhost:9000`, 0 `__STORAGE_ORIGIN__` left.

**PR CI** (`gh pr checks 46`, on `4aba213`, the report refresh after the live-check fixes):
```text
agent-docs	pass	9s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48079604291/job/147523719638
no-ai-attribution	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48079604291/job/147523719475
protected-docs	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48079604291/job/147523719011
web	pass	57s	https://github.com/Moaz-Waell/CityPulse/actions/runs/48079604355/job/147523719481
```

### 4b. Live verification by proxy (D-M3-22)
Setup (Moaz's laptop, 2026-12-08, branch at `f6a2d04`, then the fixes `f0e12ff` and `96a590d`):
- `docker compose up -d --build`, then `SMOKE_STRICT=1 bash infra/scripts/smoke.sh` → green (§4). Gateway CSP: `media-src 'self' http://localhost:9000`.
- `make seed` → "11 users upserted". Sara, Dina and Karim each log in through `POST /api/identity/auth/login` with `SEED_USER_PASSWORD` → HTTP `200`.
- Browser: Chromium 158 driven by the Playwright MCP, 1440×900, dark theme (the console default), real login page.
  - Context A = Dina (default context), context B = Karim (isolated context). Microphone permission granted for `http://localhost:8080`.
  - **Deviation:** the MCP browser was not started with `--use-fake-device-for-media-stream`, and `getUserMedia` returned the laptop's real microphone. An init script replaced `getUserMedia` with a synthetic 440 Hz Web Audio stream, used as the fake device. Automation therefore never shows a permission prompt; check 6a below covers that.
- Spies (init script):
  - `OscillatorNode.start` calls are counted. One tone `play()` = 2 starts: two beeps at 0 s and 0.2 s.
  - WebSocket frames are logged with type, id, seq, status and timestamp only; no payloads, SDP or tokens.
  - Track length is read from the `emergency-track` source every 500 ms.
- Times: the simulator prints UTC. The console shows local time (UTC+2).

| Step | Run by | Result | Evidence |
|---|---|---|---|
| **AC3**: `simulate_sos.py --citizen sara --branch UNCLASSIFIED --points 40 --pause-after 10 --pause-s 20 --linger -1` (alert `5dfdc578`). One click on the page first (`sound-enable` gone) | Moaz (Playwright-driven) | ✅ **Visible 9 ms after the `201`.** The simulator prints `SOS created` at 13:18:35.265; `sent gps seq=1 t=1796735915294` is printed at 13:18:35.294 on the same clock, so the `201` ≈ `…915265`. The mark `cp:alert-visible:5dfdc578…` is `…915274`. Regression on the final build (alert `4a289d00`): `201` `…698971`, mark `…698972` → ≈ 1 ms.<br>**Sound:** one tone for the alert (2 oscillator starts = 1 play). No replay on the later `alert.updated` frames; across the whole run, 1 play per new alert. One emergency toast "New SOS alert · Unclassified · Immediate SOS (unclassified)".<br>**Pulse (real build):** the RECEIVED row's computed `animation-name` is `cp-row-in, cp-row-pulse` and the marker's is `cp-pulse`. After acknowledge, the row has only `cp-row-in`.<br>**Track:** +1 coordinate per `position` frame, frames 3006 / 3020 / 3002 / 3000 ms apart (11 coordinates after 10 frames). The 7-point `gps_batch` after the pause adds 1 coordinate: only the newest point goes to consoles (§19.8 Track).<br>**Signal lost:** the `signal.lost` frame came 19.7 s after the last point, and `signal-lost-label` "Signal lost · 21 s" was on screen 40 ms later. The marker has `data-signal-lost="true"` (grey, dashed amber outline `rgb(247,144,9)`, no animation) and the row shows its icon. After resume, the overlay cleared within one 0.5 s sample of the first new point / `signal.back`. Regression run: 17.9 s, cleared 0.47 s after `signal.back`.<br>**Console:** 0 errors. 3 MapLibre warnings come from the OpenFreeMap style's shield-layer filters (third party).<br>**Found:** the queue row overflowed the 320 px rail → fixed with the two-line row (`b65e7ff`, §5 #7); `P4-04-queue-map-drawer.png` and `P4-04-signal-lost.png` were retaken on the fixed build (Ali, unverified, signal lost) | `P4-04-queue-map-drawer.png`, `P4-04-signal-lost.png` |
| **AC4**: same alert. A acknowledges with classification → Dispatch → On scene → Close. B = Karim. History | Moaz (Playwright-driven) | ✅ **Classify dialog:** pressing submit with no branch shows "Choose a branch for this unclassified SOS." and sends no POST. Ambulance → the type list is cut to the 4 ambulance codes. HEART_BREATHING → priority defaults to P1 ("Default for this type: P1"); set to P2 and back to P1 (editable). Result: `200` ACKNOWLEDGED, AMBULANCE / HEART_BREATHING / P1, "Handled by: You".<br>**Karim:** his server→client frames were held with `routeWebSocket`, so his console still showed RECEIVED. Acknowledge → Police → a **real `409 ALREADY_HANDLED_BY_OTHER`** through the UI. The console reloaded the alert: "Another dispatcher is handling this alert." is shown; Dispatch and False alarm are disabled with "Only the dispatcher handling this alert can do this."; Handled by shows "Another dispatcher". The only console error is Chromium's network line for that `409`. "Call citizen" stays enabled for Karim, which is correct: §19.8 lets any DISPATCHER call.<br>**A:** Dispatch `200` (seq 3) → On scene `200` (seq 4) → Close `200` (seq 6). The console got `alert.updated` seq 2, 3, 4, 6.<br>**Simulator:** `recv status` ACKNOWLEDGED, DISPATCHED, ON_SCENE, CLOSED, then `socket closed code=4000`.<br>**History:** the closed alert is first. Its read-only detail has no action bar and no call button. Timeline: New alert → Acknowledged → Unit dispatched → On scene → Closed. The row left the queue for Recent after 10 s.<br>**Unclassified run:** the simulator has `--branch UNCLASSIFIED`, which was used. A classified alert (AMBULANCE / HEART_BREATHING) opens the dialog pre-filled with priority P1 (§19.2).<br>**False alarm:** needs a reason (empty submit sends no POST), then `200` FALSE_ALARM and the simulator gets `4000` | `P4-04-classify.png`, `P4-04-other-dispatcher.png`, `P4-04-history.png` |
| **AC5a**: `docker compose exec -T emergency printenv VOICE_PROVIDER` → `fake`. New simulator run (`--linger -1`); A → `call-start` | Moaz (Playwright-driven) | ✅ `POST /call` → `202`. `data-call-status`, timed from the click (alert `a36f7e82`): QUEUED "Calling…" 0.33 s → RINGING "Ringing" 2.31 s → IN_PROGRESS "In call 00:00" 4.21 s, counting to 00:04 → COMPLETED "Call ended" 9.11 s. Frames received: `call.updated` QUEUED / RINGING / IN_PROGRESS / COMPLETED. Then closed as Dina (acknowledge → dispatch → on scene → close).<br>**Found:** the drawer's Calls list kept "No calls yet." after the call ended → fix `f0e12ff` (§5 #5).<br>**Rerun on the final build** (alert `c9664862`): Calling… 0.2 s → Ringing 1.5 s → In call 3.5 s → Call ended 8.4 s. Calls shows "Call ended … · 5 s" 1.6 s after COMPLETED, with no other action.<br>Mic prompt: see check 6a | `P4-04-call-panel.png` |
| **AC5b**: `VOICE_PROVIDER=webrtc docker compose up -d emergency` → `printenv` = `webrtc`. Simulator `--answer-calls --linger -1` (sends `call.reject` on `call.incoming`) | Moaz (Playwright-driven) | ✅ after fix `96a590d`.<br>**Run 1** (alert `dadce962`): Calling… → "No answer". Frames received: `call.updated` QUEUED (+102 ms), RINGING (+106 ms), NO_ANSWER (+115 ms), `call.reject` (+121 ms). "Ringing" was on screen for only 9 ms, because the simulator rejects at once. The simulator logged `recv call.incoming` and `sent call.reject` in the same ms.<br>**Run 2** (alert `c9664862`): the frames came **before the `202`**. The console then sent `call.offer` (+29 ms) and 7 `call.ice` (to +158 ms) after the decline, and Mute / Hang up stayed on: the mic was still open and later calls were blocked → fix `96a590d` (§5 #6).<br>**Final build** (alert `fca3ec70`, two calls in a row): each gives QUEUED, RINGING, NO_ANSWER and `call.reject` within 100 ms; **0 frames sent**; the panel returns to `call-start`; the 2nd call starts (lock released); Calls lists both "No answer".<br>**Also seen:** with the citizen offline → QUEUED → FAILED "Call failed" after 5.2 s + `call.hangup`. With a citizen who does not answer → RINGING → NO_ANSWER after 30.2 s; 1 offer + 7 ICE were relayed (the simulator received them).<br>Switched back with `docker compose up -d emergency` → `printenv` = `fake`. Alerts ended with False alarm | frame logs above |
| **Panic audio**: the API has `POST /{id}/audio-url` + `POST /{id}/audio` (P4-01 B) | Moaz (Playwright-driven) | ✅ The laptop has no ffmpeg. A 2 s 660 Hz tone was recorded with Chromium `MediaRecorder` (`audio/mp4;codecs=mp4a.40.2`, 32 131 bytes).<br>As Sara (alert `d3a48b46`): `audio-url` `200` (key `sos/<id>/audio.m4a`, `PUT`) → `PUT` to storage `200` → attach `204`.<br>A drawer: `audio-player` source origin `http://localhost:9000`, `readyState` 4, duration 1.90 s, playing (`currentTime` 1.14 → 1.76 s), no media error, **0 console / CSP errors**. Alerts without audio show `audio-unavailable` "Audio not available" | — |
| **AC7 screenshots** | Moaz | ✅ 6 files, all dark, 1440×900: `P4-04-queue-map-drawer.png`, `P4-04-signal-lost.png`, `P4-04-classify.png`, `P4-04-other-dispatcher.png`, `P4-04-history.png`, `P4-04-call-panel.png`. Checked one by one: no real name (only the seed persona "Dina Dispatcher" in the header), no phone number, no token; alert ids are 8-character prefixes; the location is the simulator's synthetic Cairo point. **Arabic screenshot waived until P6-02 (architect decision)** | `docs/m3/reports/assets/P4-04-*.png` |
| **6a. Real mic prompt**: normal (non-automated) Chrome at `http://localhost:8080/dispatcher`, call as Dina | Moaz | ✅ Chrome showed its microphone permission prompt — **confirmed by Moaz** | — |
| **6b. Sound**: one new alert (Nour) while the console is open in normal Chrome, sound enabled | Moaz | ✅ Tone heard once (two short beeps) — **confirmed by Moaz** | — |
| **Logs**: `docker compose logs emergency gateway \| grep -E "\+20[0-9]{9}\|eyJ\|a=candidate\|v=0" \| wc -l` | Moaz | ✅ **0** (151 lines). The fixes recreated the containers, so the scan was rerun right after a webrtc call whose offer and 7 ICE candidates were relayed to the simulator. Emergency logged only "call status" lines | — |

**Observations (not defects):**
- Restarting emergency closes the console socket with `1012`. The console backs off: four `503` handshakes, reconnected after 14.7 s.
- One reconnect got `429` from the gateway's `ws_ip` limit (10/min per IP). Locally, two consoles and the simulator share one IP, and once the simulator's own track socket was refused the same way (rerun after 60 s).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | RECEIVED rows would slide in but never pulse in the real build (jsdom could not show it) | The feature CSS is unlayered, so `.cp-row-in { animation }` beat Tailwind's layered `animate-cp-pulse`. Confirmed in `dist/assets/index-*.css` | One rule names both animations (`.cp-row-in.cp-row-pulse`). It uses its own `cp-row-pulse` keyframes. Under reduced motion, `cp-pulse-ring` still shows the static ring |
| 2 | Panic audio missing from storage would flip between the player and the text on every play | The block was keyed by `audio_url`. Each error refetched, the URL changed, and the block remounted | Errors are counted per opened alert above the block: one refetch, then "Audio not available" for good. Test `panic audio: one refetch…` |
| 3 | `GET /active` "replaces the store" would lose frames that arrive during the request and would wipe Recent | Race between the request and the socket | Replay buffer + seq ≥ merge + gone → Recent (approved notes 3a/3b) |
| 4 | Node string edits failed on some files | Some working-copy files are CRLF (`core.autocrlf=true`) | Switched to line-ending-safe edits; git normalises to LF |
| 5 | **Found in the live check (AC5a, Moaz):** after a call ended, the open drawer still said "Calls: No calls yet." It caught up only when an unrelated `alert.updated` refetched `GET /{id}` | Only `alert.updated` invalidated the detail query. `call.updated` fed only the call panel, and the archive writes the call to PostgreSQL about 1 s later (§19.5) | A terminal `call.updated` (COMPLETED / NO_ANSWER / FAILED) re-reads that alert after `CALL_ARCHIVE_LAG_MS` = 1.5 s; timers are cleared on unmount. Test first (failed before the fix): `DispatcherConsolePage.test.tsx` "a terminal call.updated re-reads the open alert once the archive has the call…". Live: the ended call is listed 1.6 s after COMPLETED. Commit **`f0e12ff`** |
| 6 | **Found in the live check (AC5b, Moaz):** after an instant decline, the console still sent `call.offer` and 7 `call.ice`. Mute / Hang up stayed on with the **mic open**, and every later call was silently refused ("one call at a time") until reload | `CallSession.handleFrame` dropped all frames while `callId` was unknown. The server pushes `call.updated` and `call.reject` over the WebSocket before the `202` of `POST /call` reaches the browser, so the session never learned the call had ended. Timing-dependent: run 1 lost the race the other way | While the POST is in flight, frames for the alert are buffered (max 16). Once the `202` names the call, the matching ones are replayed. If the call already ended: no peer, no offer, no hang-up, mic stopped. Frames for an older call id are ignored. Tests first (failed before the fix): `callSession.test.ts` "the call ends before the 202 arrives…", plus "non-terminal frames before the 202 do not stop the call" and "an early terminal frame of an older call … does not end the new call". Live: 0 frames sent, panel reset, a 2nd call starts. Commit **`96a590d`** |
| 7 | **Found in the live check (AC3, Moaz):** the queue row did not fit the 320 px rail. The sub-type label was **0 px wide in every row**. With an unverified citizen and signal lost, the row's signal-lost icon was 0 px, "ID not verified" wrapped, and the status badge overflowed by 58 px (clipped, horizontal scrollbar on the rail) | One 32 px line held the chip, branch tag, sub-type, KYC hint, icons, elapsed and status badge. The fixed items alone (32 + 107 + 39 + 92 px + gaps + padding) filled the 319 px row | Architect decision: two-line 48 px row. Line 1: chip, branch tag, elapsed, status badge; line 2: sub-type (ellipsis), KYC hint, icons. Measured in the live build: the worst line-1 pair, "Firefighters" (103 px) + "Unit dispatched" (128 px), is still ~31 px too wide. So the status badge never shrinks, and only the branch tag's label ellipsizes ("Fire…", icon and colour kept; `CpBranchTag` label in a `min-w-0 truncate` span). Test first (failed before the fix): `DispatcherConsolePage.test.tsx` "queue row: two 48 px lines…" (structure only: jsdom has no layout). Live (Ali, unverified, UNCLASSIFIED, signal lost): row 48 px; sub-type 203 px (181 px with the signal icon); KYC hint 84 × 16 px on one line; signal icon 14 px; no element outside the row; no horizontal scrollbar on the rail; pulse `cp-row-in, cp-row-pulse` kept. Same alert acknowledged as Fire and dispatched: badge 128 px, tag 72 px ("Fire…"), nothing overflows. Screenshots retaken. Commit **`b65e7ff`** |
| 8 | **Found in the live check (AC5a, Moaz):** pressing Call on an alert that already had a call showed the old status (e.g. "No answer") for about 100 ms before "Calling…". "No calls yet." had no test id | The panel took the status from the store's last `call.updated`, which still held the previous call's terminal status until the new QUEUED frame arrived | While this console's own call is active, a stored terminal status of another `call_id` is ignored, so "Calling…" shows at once. `calls-empty` test id added. Tests first: `CallPanel.test.tsx` "a new call shows 'Calling…' at once…" and the `calls-empty` assertions in the page test. Live: previous status COMPLETED → QUEUED 31 ms after the click, nothing in between. Commit **`1d7c0c2`** |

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
| 9 | ~~Queue row did not fit the 320 px rail (sub-type 0 px, status badge clipped)~~ | — | **Fixed** in `b65e7ff`: two-line 48 px row (§5 #7) |
| 10 | Live check: the dark console shows the light `liberty` basemap | Visual only | Not a defect: DS §7 says to keep `liberty` until a dark OpenFreeMap style is chosen (architecture open follow-up). One-line change in `shared/map/maplibre.ts` |
| 11 | ~~Pressing Call showed the previous call's status for about 100 ms~~ | — | **Fixed** in `1d7c0c2` (§5 #8) |
| 12 | Live check: `simulate_sos.py` on Windows prints an asyncio `ConnectionResetError` (Proactor) traceback after `socket closed code=4000` | None. The exit code is 0 and the run is complete | Not fixed: backend script, outside this task |
| 13 | ~~"No calls yet." had no test id~~ | — | **Fixed** in `1d7c0c2`: `calls-empty` (listed in §10) |
| 14 | Gateway `ws_ip` limit is 10/min per IP. When the console, the app and the simulator share one IP locally, reconnect storms (e.g. after restarting emergency) get `429` on the WebSocket handshake. The live check saw one console reconnect and once the simulator's track socket refused | Local / demo only: clients back off and reconnect; the simulator had to be rerun after 60 s | Architect to handle in the Phase 4 wrap-up |

## 7. Manual human steps needed
- [x] Moaz: run the §4b steps on this branch, save the screenshots to `docs/m3/reports/assets/P4-04-*.png` (no real names or phone numbers), and commit the §4b results before the merge.
- [x] Rebuild the gateway image (`docker compose up -d --build`) so the new CSP `media-src` is served.
- [x] For AC5b: `VOICE_PROVIDER=webrtc docker compose up -d emergency`. Afterwards switch back with `docker compose up -d emergency`.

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
   - Frames for the alert that arrive **before** the `202` (the WebSocket can beat the HTTP response) are held, then replayed once the `202` names the call; frames of another `call_id` are dropped.
   - If the call already ended before the `202` (`call.reject`, a terminal `call.updated` or `call.hangup`), the console sends **no offer, no ICE and no hangup** and releases the mic.
3. `{"type":"call.ice","id","call_id","candidate":{candidate, sdpMid, sdpMLineIndex, usernameFragment}}`, one per local candidate. The `null` end-of-candidates is not sent.
4. `{"type":"call.connected","id","call_id"}`, sent **once**, on `connectionState === "connected"`.
5. `{"type":"call.hangup","id","call_id"}`, sent on Hang up, page unmount, a refused frame or a setup failure. With `"reason":"ICE_FAILED"` when `connectionState === "failed"`.

Inbound handling:
- `call.answer` sets the remote description, then flushes the queued ICE.
- `call.ice` (object or string) is queued until the answer is set.
- `call.reject`, `call.hangup` (any reason) and `call.updated` COMPLETED / NO_ANSWER / FAILED close the peer and stop the mic.
- Frames with another `id` or `call_id` are ignored. One call per console.
- Frames that arrive while `POST /call` is in flight are held and replayed after the `202` (see step 2).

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
- **Queue:** `alert-queue` (listbox), `alert-row` (`data-alert-id`, `data-status`, `aria-selected`), `elapsed` (`data-stale`), `kyc-hint`, `row-signal-lost`, `row-line-1` / `row-line-2` (the two lines of a 48 px row), `recent-toggle`, `recent-row`.
- **Map:** `sos-marker` (`data-alert-id`, `data-selected`, `data-signal-lost`), `signal-lost-label`, `follow-toggle`.
- **Drawer:**
  - `alert-drawer-body` (`data-alert-id`), `handled-by`, `timeline`, `calls` (rendered only when the alert has calls) / `calls-empty` ("No calls yet."), `audio-player` / `audio-unavailable`;
  - `action-bar`, `action-acknowledge|dispatch|on-scene|close|false-alarm`, `action-hint`, `action-problem`;
  - `classify-submit` (selects labelled Branch / Emergency type / Priority), `false-alarm-submit` (textarea labelled Reason);
  - `call-panel`, `call-start`, `call-status` (`data-call-status`), `call-mute`, `call-hangup`, `call-error`.
- **Other:** `sound-toggle`, `sound-enable`, `connection-banner` (`data-state`), `history-open`, `history-list`, `history-row`, `history-more`.

### For P4-05 (app)
- The console sends `call.offer` right after the `202`, which comes after `call.incoming`.
- If the app rejects (`call.reject`) or the call ends (terminal `call.updated`, `call.hangup`) before the console has the `202`, the console holds those frames, then sends **no offer, no ICE and no hangup** and releases the mic. Expect no `call.offer` after an instant decline.
- It sends `call.connected` only once its own peer is connected.
- It ends with `call.hangup` (no `reason`, or `ICE_FAILED`).

### Test harness
`src/features/emergency-live/test/harness.tsx` has:
- `FakeSocket`, a hand-driven WebSocket;
- `fakeSocketFactory`, to pass as `useEmergencyLive({createSocket})` or `<DispatcherConsolePage liveOptions={…}>`;
- `fakeTone`;
- `renderWithProviders`.
