# P5-04 — Completion Report

| Field | Value |
|---|---|
| Task | P5-04 — Mobile citizen feedback: before/after on the ticket, Confirm & rate (speed + quality), Dispute with a fresh in-app photo, Phase 5 push routes, cold-start push tap |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P5-04-mobile-feedback` @ `6b0706e` (CI run) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/58 (base `dev`, not merged) |
| Rebased on `origin/dev` at | `44a1166` (P5-03 #55 merge; `git rebase origin/dev` → up to date before push) |
| Overall status | ✅ Complete (offline, live and PR CI green) |

## 1. Summary
- **Ticket detail (R1):** once a `COMPLETION` photo exists the detail shows `CpBeforeAfter` (earliest `INITIAL` vs newest `COMPLETION`, swipe, capture time, "Photo not available", tap = full size). The reporter of a RESOLVED ticket gets the banner "The city says this is fixed. Is it?" + **Confirm & rate** / **Dispute**; an upvoter sees "You're following this report" and no actions.
- **Confirm & rate (R2):** bottom sheet with `CpRatingStars` (speed + quality, both required, 40 dp amber stars, "N of 5 stars" a11y), optional comment ≤ 500 with counter, one request at a time; `201` → detail reloads to CLOSED_VERIFIED + toast.
- **Dispute (R3):** full-screen route `/tickets/:ticketId/dispute`: reason (1–500) → in-app camera (one `ReportCamera` back-lens lease for the whole flow, **no gallery**) → review/retake → compress → `upload-urls DISPUTE` → presigned `PUT` (no auth header) → `POST /disputes {reason, media_key}`; no location is sent.
- **Errors (R4):** `NOT_TICKET_REPORTER` hides the actions, `TICKET_INVALID_TRANSITION` / `DISPUTE_EXISTS` reload with a plain message, expired URL / `MEDIA_KEY_NOT_OWNED` → new URL once, `503`/`429`/offline → §18 wait rule with the same body, `422` field errors under the fields. A resend after a lost response that finds the target state counts as success (see §9).
- **Push (R5, R6):** the six Phase 5 templates route through `Routes` helpers; a foreground `TICKET_RESOLVED` shows a toast with **Open**; a notification tapped while the session is restoring (or signed out) is held and opened after restore/sign-in if the role allows it.

## 2. Files created / edited
All paths under `frontend/mobile/` unless noted.

| Path | Action | What changed |
|---|---|---|
| `lib/features/my_tickets/domain/ticket_feedback.dart` | created | `TicketStatuses` (12), `FeedbackProblemCodes`, `canAct`, `isFollower`, `RatingDraft`, `ConfirmationRequest`, `validDisputeReason`, `DisputeRequest`, `DisputeRecord`, `beforeAfter`, `photoTime` (pure Dart) |
| `lib/features/my_tickets/domain/feedback_flows.dart` | created | `FeedbackRepository` port, §18 wait helpers, `ConfirmFlow`, `DisputeFlow`, `FeedbackOutcome`/`FeedbackProgress` |
| `lib/features/my_tickets/data/feedback_api.dart` | created | confirmation, disputes, `upload-urls DISPUTE`, `DisputeOut` parser, `feedbackRepositoryProvider` |
| `lib/features/my_tickets/presentation/controllers/feedback_controllers.dart` | created | `ConfirmController`, `DisputeController`, `FeedbackBlocked`, `feedbackSleepProvider`, `applyFeedbackOutcome` |
| `lib/features/my_tickets/presentation/feedback_messages.dart` | created | outcome → toast, failure text, `422` field errors |
| `lib/features/my_tickets/presentation/widgets/confirm_sheet.dart` | created | Confirm & rate sheet |
| `lib/features/my_tickets/presentation/widgets/ticket_feedback_panel.dart` | created | banner + actions / follower note; `TicketBeforeAfter` |
| `lib/features/my_tickets/presentation/screens/dispute_screen.dart` | created | reason → camera → review → send |
| `lib/features/my_tickets/presentation/screens/ticket_detail_screen.dart` | edited | before/after, feedback panel, reload on a foreground `TICKET_*` push for this ticket |
| `lib/features/my_tickets/presentation/controllers/my_tickets_controller.dart` | edited | list refreshes on `TICKET_*` pushes too |
| `lib/core/design_system/components/cp_rating_stars.dart` | created | DS §6 `CpRatingStars` (+ `CpStarRow`) |
| `lib/core/design_system/components/cp_before_after.dart` | created | DS §6 `CpBeforeAfter` (mobile: swipe) |
| `lib/core/notifications/push_messages.dart` | edited | six Phase 5 templates, `workOrderId`/`ticketRef`/`status`/`decision`, `isTicket`/`isWorkOrder`/`isKyc`, routes via `Routes`, `showTicketResolvedNotice` |
| `lib/app/router/app_router.dart` | edited | dispute child route; `LaunchRouteHold` + `launchRedirect` (R6) |
| `lib/app/router/routes.dart` | edited | `ticketDisputePattern`, `ticketDispute(id)` |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | 50 keys appended (`feedback*`, `confirm*`, `rating*`, `dispute*`, `push*`) |
| `test/features/my_tickets/**` | created | domain, flows, API, controllers, widgets + `feedback_harness.dart` |
| `test/core/notifications/push_messages_test.dart` | edited | six templates |
| `test/core/notifications/push_launch_test.dart` | created | cold-start hold through the real app/router/session + foreground toast |
| `test/core/design_system/components/cp_feedback_components_test.dart` | created | `CpRatingStars`, `CpBeforeAfter` |
| `test/core/design_system/components/cp_feedback_test.dart` | edited | `CpToast` action |
| `docs/m3/reports/P5-04_REPORT.md`, `docs/m3/reports/assets/P5-04-*.png` (repo root) | created | this report + 14 screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/design_system/components/cp_toast.dart` | R5 needs an "Open" action on the toast; `CpToast.show` had none. Added optional `actionLabel` + `onAction` (additive; existing calls unchanged). Approved by Shahd. |
| `lib/app/app.dart` | One listener line for the foreground `TICKET_RESOLVED` toast (option (a), approved by Shahd). |

No existing router/app test needed a setup change (full suite green with the hold in place). `my_tickets` reuses civic_report pieces **read-only** (already a dependency of this feature since P3-03): `reportPhotoFilesProvider`, `photoSizeReaderProvider`, `civicMediaUploaderProvider`, `PhotoBudget`, `CivicIntakeApi.parseTarget`. `lib/core/media/**`, `lib/features/crew_work_orders/**`, `lib/features/civic_report/**`, `cp_photo_capture_tile.dart` were not edited.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: format (before codegen), `build_runner build`, `analyze`, `flutter test --exclude-tags golden`, `check_layers.sh` all green; R7 tests listed in §5 below the table |
| AC2 | ✅ | §4b rows 1–3: T1 resolved by Omar → Sara sees before/after + both actions → 5/4 → CLOSED_VERIFIED in app and on the web civic map |
| AC3 | ✅ | §4b rows 4–5: T2 disputed with an in-app camera photo → DISPUTED_ESCALATED; `GET /disputes` (Mona) has it with before/after/dispute photos |
| AC4 | ✅ | §4b rows 6–8: Nour (upvoter) sees no actions; worker `TICKET_UPDATED` log line; Firebase Console test message → notification → tap opens T1 |
| AC5 | ✅ | §4b row 9: app killed, `TICKET_RESOLVED` notification tapped → session restored → T1, not `/home` |
| AC6 | ✅ | `docs/m3/reports/assets/P5-04-*` (before/after, rating sheet, dispute camera, disputed status, Arabic detail, pushes, web map) — no real names, phone numbers, tokens or passwords |
| AC7 | ✅ | PR #58 CI: `mobile` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4); report written |

**R7 tests (where):**
- Domain rules — `test/features/my_tickets/domain/ticket_feedback_test.dart` (canAct for all 12 statuses, rating 1–5 + comment, reason 1–500, before/after pick, caption time).
- Flows incl. lost-response rule — `test/features/my_tickets/domain/feedback_flows_test.dart` (confirm: happy, 503 same body, resend→409 CLOSED_VERIFIED = done, across "Try again", first 409 = conflict, 403, 422; dispute: upload+submit, expired URL once, MEDIA_KEY_NOT_OWNED once, DISPUTE_EXISTS, resend→DISPUTE_EXISTS = done, resend→409 DISPUTED_ESCALATED = done, keeps uploaded key, 403/503 on upload-urls).
- API parsing — `test/features/my_tickets/data/feedback_api_test.dart` (exact P5-02 `DisputeOut`, request bodies, every R4 code, `Retry-After`).
- Controllers with a fake repository — `test/features/my_tickets/presentation/feedback_controllers_test.dart` (confirm happy path, double tap, NOT_TICKET_REPORTER, TICKET_INVALID_TRANSITION, Retry-After cooldown; dispute upload+submit, expired URL retry, upload failure + retry, DISPUTE_EXISTS, NOT_TICKET_REPORTER, retake, takePicture failure).
- Widgets — `test/features/my_tickets/presentation/ticket_feedback_test.dart` (reporter vs upvoter vs every other status, Disputed orange, foreground push reload, Arabic RTL, sheet: both required / 201 / double tap / each R4 code / 503 / 422; dispute: reason required, camera only + back lens, upload DISPUTE + PUT + body without location, one camera across retake, expired URL, DISPUTE_EXISTS, MEDIA_KEY_NOT_OWNED, lost response) and `test/core/design_system/components/cp_feedback_components_test.dart` (`CpRatingStars` both required, 40/48 dp, "3 of 5 stars", disabled; `CpBeforeAfter` swipe, missing photo, broken URL, full size, no URL in `toString`).
- Push mapping (six templates) — `test/core/notifications/push_messages_test.dart`.
- Cold-start hold — `test/core/notifications/push_launch_test.dart` (TICKET_RESOLVED during restore → ticket; **WORK_ORDER_ASSIGNED → a WORKER lands on the crew work-order detail**; signed out → login → held ticket; WORKER drops a citizen route; no push → `/home`; foreground toast + Open; pure `launchRedirect`).
- Goldens: none added (local-only rule).

## 4. Verification commands — real results
```text
cd frontend/mobile
flutter pub get                                  → Got dependencies!
dart format --set-exit-if-changed .              → Formatted 337 files (0 changed), exit 0
dart run build_runner build                      → Built with build_runner/aot; wrote outputs
flutter analyze                                  → No issues found!
flutter test --exclude-tags golden               → +1039: All tests passed!
bash tool/check_layers.sh                        → check_layers: OK (35 domain files checked)

Per area: my_tickets +84 · push_messages +12 · push_launch +9 · cp_feedback_components +10 · cp_feedback +6
```
After `git rebase origin/dev` (up to date) the sequence was run again with each exit code checked: pub get 0 · format 0 (0 changed) · build_runner 0 · analyze 0 (No issues found!) · test 0 (+1039: All tests passed!) · check_layers 0.

**PR CI (#58, head `6b0706e`):** `mobile` ✅ (10m52s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ · Graphify skipped (external app, billing cap; not a required check).

### 4b. Live verification (Shahd's laptop: stack + emulator, 2026-12-10)
Setup: `CIVIC_AUTO_CLOSE_AFTER_S=120 docker compose up -d --build` (worker env checked: `120`), `make android-ports`, AVD `citypulse_pixel` started with **`-camera-back emulated`** (synthetic scene, no person in frame), `flutter run -d emulator-5554 --dart-define-from-file=env/local.json`. Test data: T1 = CP-ECE9F6B6, T2 = CP-0362E192, reported by Sara with synthetic BEFORE images (generated JPEGs, no people), Nour upvoted T1 before it resolved, Mona assigned crew 1, Omar started travel/work and completed each with a synthetic AFTER image (API calls, presigned PUT without `Authorization`). Pushes: worker `PUSH_PROVIDER=log` (FCM blocker #10 still open) → Moaz sent Firebase Console test messages with the worker's `data` map to the emulator token.

| # | Step | Run by | Result | Evidence |
|---|---|---|---|---|
| 1 | T1 resolved by Omar → Sara opens T1: before/after (swipe), banner, Confirm & rate + Dispute | Shahd (agent-driven) | ✅ | `P5-04-before-after.png`, `P5-04-before-after-swiped.png` |
| 2 | Confirm 5/4 + comment → `POST /confirmation → 201` → CLOSED_VERIFIED, actions gone, toast | Shahd | ✅ | `P5-04-rating-sheet.png`, `P5-04-confirmed-toast.png`; app log `HTTP POST /api/civic/tickets/{id}/confirmation → 201` |
| 3 | Web console civic map (Mona): CP-ECE9F6B6 "Closed · verified", both photos; CP-0362E192 "Disputed" | Shahd | ✅ | `P5-04-web-civic-map-closed-verified.png` |
| 4 | T2 resolved → Dispute: reason → in-app camera (no gallery) → review → send: `upload-urls → 200`, PUT, `POST /disputes → 201` → orange "Disputed" + "A manager will review your dispute." | Shahd | ✅ | `P5-04-dispute-camera.png`, `P5-04-dispute-review.png`, `P5-04-disputed.png` |
| 5 | `GET /disputes?status=OPEN` as Mona: T2 dispute `OPEN`, ticket `DISPUTED_ESCALATED`, photos before `[INITIAL]`, after `[COMPLETION]`, dispute `DISPUTE`, all presigned | Shahd | ✅ | output below |
| 6 | Nour (upvoter) opens T1: no actions, "You're following this report"; Arabic, right-to-left | Shahd | ✅ | `P5-04-upvoter-following-ar.png`, `P5-04-detail-ar.png` |
| 7 | Worker log on Sara's confirm: `push sent (log)` `TICKET_UPDATED` to Nour (18:17:28Z) | Shahd | ✅ | log line below |
| 8 | AC4 FCM: Moaz's Firebase Console `TICKET_UPDATED` (data map below) → system notification "CP-ECE9F6B6 was updated" → tap opens T1 as Nour | Shahd + Moaz | ✅ (2nd send) | `P5-04-ac4-notification.png`, `P5-04-ac4-tap-opens-t1.png` |
| 9 | AC5: Sara signed in, app backgrounded and process killed (`am kill`, `pidof` empty before the tap) → Moaz's `TICKET_RESOLVED` → notification "CP-ECE9F6B6 is fixed — please check" → tap → `session: restored` → `GET /tickets/{id}` → T1, **not** `/home` | Shahd + Moaz | ✅ | `P5-04-ac5-notification.png`, `P5-04-ac5-cold-start-ticket.png` |

Row 5 output (presigned query strings not printed):
```text
mona GET /disputes?status=OPEN -> 200
{"id": "d4a26c65-801c-40ad-8636-17b64e0f1f06", "ticket_id": "0362e192-a8f3-4952-9a84-59108e119ce7",
 "status": "OPEN", "reason": "The hole is still there", "ticket.status": "DISPUTED_ESCALATED",
 "photos.before": ["INITIAL"], "photos.after": ["COMPLETION"], "photos.dispute": "DISPUTE", "urls_presigned": true}
```
Row 7 worker line:
```text
{"ts": "2026-12-10T18:17:28.102Z", "level": "INFO", "service": "worker", "msg": "push sent (log)", "logger": "worker.identity.notify", "template": "TICKET_UPDATED", "user_id": "7c1a0000-0000-4000-8000-000000000011"}
```
Firebase Console data maps (from civic `notifications.py` params + worker `handler.py` `data = {…params, template, deep_link}`):
```text
AC4: template=TICKET_UPDATED  ticket_ref=CP-ECE9F6B6 ticket_id=ece9f6b6-de6b-482e-8913-1bb85e8f044b status=CLOSED_VERIFIED deep_link=citypulse://tickets/ece9f6b6-de6b-482e-8913-1bb85e8f044b
AC5: template=TICKET_RESOLVED ticket_ref=CP-ECE9F6B6 ticket_id=ece9f6b6-de6b-482e-8913-1bb85e8f044b deep_link=citypulse://tickets/ece9f6b6-de6b-482e-8913-1bb85e8f044b
```
Notes:
- **AC4 first send:** delivered to the app (logcat 18:45:31Z, FirebaseMessaging in the app process) but not shown: `POST_NOTIFICATIONS` was not granted on this AVD. Granted with `adb shell pm grant com.citypulse android.permission.POST_NOTIFICATIONS`; Moaz re-sent; shown and tapped ✅.
- **AC5 kill method:** `adb shell am kill com.citypulse` after backgrounding, **not** `am force-stop`: force-stop puts the app in Android's "stopped" state, and FCM does not deliver to stopped apps until the user opens them, so the test would fail for a reason outside the app. `am kill` ends the process like the OS under memory pressure (`stopped=false`). The FCM receipt started a background process; it was killed again before the tap so the tap was a true cold start. Approved by Shahd.
- **Seed password file removed: yes** (`C:\Users\shahd\cp-seed.pw` deleted at the end of the live check). The password does not appear in this report, the screenshots, commits or the PR.
- T2's random test location landed on the Nile (test data only).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Controller tests lost state between calls | `@riverpod` controllers are auto-dispose; `container.read` without a listener disposes them | Tests listen like the sheet/screen do (setup only) |
| 2 | `CpBeforeAfter` test overflowed | Test surface 800 × 600 with a 4:3 pane at full width | Phone-width scrollable host in the test |
| 3 | Live: notification not shown (AC4 1st send) | `POST_NOTIFICATIONS` not granted on the AVD | `pm grant`; resent |
| 4 | Live: Escape closed the rating sheet | `keyevent 111` = back in a modal sheet | Re-entered without it |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `kyc_status_screen.dart` only skips `opened || isReport`, so a foreground `TICKET_*`/`WORK_ORDER_*` push would show its KYC toast | Only reachable by unverified citizens (no tickets) and never by a WORKER, so no real case today | Owner of onboarding: filter with the new `event.isKyc` (left unchanged, as agreed) |
| 2 | The lost-response memory lives in the auto-dispose confirm controller | "Try again" inside the sheet keeps it; closing the sheet after a failure and reopening loses it, so a resend then shows "already updated" instead of the success toast (the ticket is still correct) | Accept for M3 |
| 3 | DS §6 asks `CpBeforeAfter` for "distance from pin"; the photo items carry no capture location | Not shown | §9 |
| 4 | The app requests notification permission on sign-in, but the AVD had it denied | Live-check friction only | Demo runbook (P7-01): check `POST_NOTIFICATIONS` on the demo device |
| 5 | Language switch exists only in the debug Design kit and is not persisted | Arabic screenshot needed the Design kit | P6-02 (language switch) |

## 7. Manual human steps needed
- [ ] Demo device: make sure CityPulse notifications are allowed (Android 13+).
- [ ] FCM blocker #10 (key rotation) is still open; with `PUSH_PROVIDER=fcm` AC4/AC5 can be re-run without the Firebase Console.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD §4 and architecture §20.4/§20.6 exactly (no new endpoint, field or code)
- [x] Layer check (mobile) passes
- [x] No secrets or PII in code, logs, fixtures or commits; presigned URLs never logged or shown as text (`toString` redacted, `errorBuilder` on every image, the only new log line prints the exception class)
- [x] OpenAPI unchanged (no backend change)
- [x] Design System tokens only (no raw colours; `CpDataviz.ratingStar`, `CpSpace`, `CpSize`)
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by `shahd-soud`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Crew push routes use `Routes.crewWorkOrder(id)` / `Routes.crew` instead of the task file's literal strings | P5-03 merged the helpers; Shahd's task prompt asked for them (overrides the task file) | `docs/m3/tasks/P5-04.md` R5 wording |
| Quality star end labels "Very poor" / "Excellent" | DS §6 names only the speed labels ("Very slow" / "Very fast") | DESIGN_SYSTEM §6 `CpRatingStars` |
| No "distance from pin" on mobile `CpBeforeAfter` | §17 photo items have no capture location; showing it needs a new field | DESIGN_SYSTEM §6 `CpBeforeAfter` (or architecture §17 if wanted) |
| Lost-response rule for confirm/dispute (no `Idempotency-Key` on these endpoints): a **resend** answered `409 TICKET_INVALID_TRANSITION` with `current_status` = target counts as success; for disputes, a **resend** answered `409 DISPUTE_EXISTS` also counts (§20.4 checks `DISPUTE_EXISTS` before the status, so a lost dispute response can never come back as the transition `409`; `DISPUTE_EXISTS` carries no `current_status`) | Without it a lost `201` shows an error for a change that happened; on a first send both stay errors | architecture §20.7 (client rule) |
| `kyc_status_screen` push filter → `event.isKyc` | Unknown future templates should not reach the KYC toast | onboarding (P2-05 owner) |

## 10. Notes for the next task / reviewer (P7-05 integration tests)
**Push template → route (as built, `PushEvent.route`):**
| Template | Route | Fallback |
|---|---|---|
| `TICKET_RESOLVED`, `TICKET_UPDATED`, `TICKET_REJECTED`, `DISPUTE_DECIDED` | `Routes.ticket(ticket_id)` → `/tickets/{ticket_id}` | `/tickets` (missing / non-UUID id) |
| `WORK_ORDER_ASSIGNED` | `Routes.crewWorkOrder(work_order_id)` → `/crew/work-orders/{id}` | `Routes.crew` |
| `WORK_ORDER_CANCELLED` | `Routes.crew` → `/crew` | — |
| `REPORT_*`, `KYC_*` | unchanged (P3-03, P2-05) | — |
Foreground: only `TICKET_RESOLVED` shows a toast ("CP-… is fixed — please check" + Open); `TICKET_*` reloads the open detail and the My reports list. Cold start: `LaunchRouteHold` in `app_router.dart` holds a tapped route while restoring/signed out; `launchRedirect` opens it once the session is ready and `roleRedirect` allows it, else drops it.

**`integration_test` keys:**
- detail: `ticket.beforeAfter` (inner `beforeAfter.pages`, `beforeAfter.before`, `beforeAfter.after`, `beforeAfter.caption`, `beforeAfter.missing`, `beforeAfter.full`), `ticket.status`, `feedback.actions`, `feedback.confirm`, `feedback.dispute`, `feedback.following`, `feedback.notReporter`
- confirm sheet: `confirm.sheet`, `rating.speed` / `rating.quality` → `star.1`…`star.5`, `confirm.comment`, `confirm.status`, `confirm.send`
- dispute: `dispute.reason`, `dispute.next`, `dispute.camera`, `dispute.shutter`, `dispute.cameraDenied`, `dispute.cameraFailed`, `dispute.review`, `dispute.photo`, `dispute.status`, `dispute.error`, `dispute.send`, `dispute.retake`

**Seams for tests:** `feedbackRepositoryProvider`, `feedbackSleepProvider`, `civicMediaUploaderProvider`, `reportPhotoFilesProvider`, `photoSizeReaderProvider`, `imageCompressorProvider`, `captureCameraFactoryProvider`; `test/features/my_tickets/feedback_harness.dart` mounts list → detail → dispute over `FeedbackFakeApi` (P5-02 shapes).
