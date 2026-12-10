# P5-03 — Completion Report

| Field | Value |
|---|---|
| Task | P5-03 — Mobile field crew: work orders by distance, work-order detail, Start travel / Start work, in-app completion camera with a live geofence (no gallery, fresh GPS fix, mock-location block) |
| Member | Moaz Wael |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P5-03-mobile-crew`, rebased 2026-12-10 (CI run in §4c) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/55 |
| Rebased on `origin/dev` at | `4093323` (P5-05 #57; includes P5-02 #56, P4-06 #54, P5-01 A #52 and B #53). First rebase on 2026-12-09 was at `81f0cfd` |
| Overall status | ✅ Complete (AC5 checked live on 2026-12-10, after P5-04 #58 was merged) |

## 1. Summary
- `/crew` now lists the crew's ACTIVE work orders from `GET /work-orders/mine`, nearest first. It sends the current fix, or no `lat`/`lng` when there is none. The list refreshes on open, on pull-to-refresh, every 30 s while the route is visible and the app is in the foreground, and when the route comes back on top. Each work order is a `CpWorkOrderCard` (category, status badge, distance in tnum or "—", 2-line landmark, `CP-XXXXXXXX` in mono). The empty, error and 503 "Wait N s" states are covered.
- `/crew/work-orders/:workOrderId` shows:
  - a map with the pin (`CpMap`, attribution visible), "Open in Maps" (`geo:` intent), the landmark, the INITIAL photos and the history;
  - one primary action: **Start travel** → **Start work** → **Complete**.

  `409` reloads and shows "This job changed — refreshed". `403 NOT_ASSIGNED_CREW`, or an id that is not in `mine` (cold start from a push), shows "This job is no longer assigned to your crew" with a way back to the list.
- `/crew/work-orders/:workOrderId/complete` uses the in-app camera only (a `ReportCamera` lease on the back lens; there is no gallery entry anywhere). A live `CpGeofenceHint` shows green ≤ 50 m, amber > 50 m (still allowed to try) and the GPS accuracy. A mocked fix blocks the shutter with "Turn off mock location to continue" (R-11).
- The shutter records `captured_at` and takes the picture. If the newest fix is more than 10 s old, it races the next stream fix against a one-shot fix for up to 5 s; if neither arrives, it shows "Waiting for GPS…" and sends nothing. It then compresses (1920×1080, q80), gets `upload-urls COMPLETION`, `PUT`s without the auth header, and sends `POST …/completion`, with progress shown.
- Errors are shown as plain-language l10n texts keyed on `code` (en + ar). `OUTSIDE_GEOFENCE` uses the server's `distance_m`; `PHOTO_TOO_OLD` → Retake; an expired URL or `MEDIA_KEY_NOT_OWNED` → new URL once; `503`/`429`/network → the §18 wait, resending the same body.
- **Lost-response rule (the member's adjustment 1):** a resend answered `409` whose `current_status` already equals the action's target counts as success. That is `RESOLVED` for completion and EN_ROUTE / IN_PROGRESS for the status actions. This also applies to "Try again" after a failed run, which reuses the same upload and body.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `lib/features/crew_work_orders/domain/work_order.dart` | created | `WorkSite`, `WorkOrder` (WorkOrderOut + WorkOrderItem fields, `mergeOut`), `WorkOrderStatusAction` (wire, from, to), `CrewTicket`/`CrewPhoto`/`CrewHistoryEntry`/`TicketWorkOrderRef`, `UploadSlot`, `CompletionProof.toJson()`, `ticketRefFor` |
| `lib/features/crew_work_orders/domain/work_order_rules.dart` | created | `distanceMeters` (haversine, hint only), `isFresh` (≤ 10 s), `canComplete`, `geofenceHint` (noFix / inside / outside / mocked), `primaryActionFor` |
| `lib/features/crew_work_orders/domain/work_orders_repository.dart` | created | Ports `WorkOrdersRepository`, `CompletionUploader`, `CrewPositionPort`; `CrewProblemCodes`; `UploadExpired` / `UploadFailed` |
| `lib/features/crew_work_orders/domain/work_order_flows.dart` | created | §18 wait rule (`waitBeforeRetry`, `isWaitable`), `StatusActionFlow`, `CompletionFlow` and their sealed outcomes / progress |
| `lib/features/crew_work_orders/data/work_orders_api.dart` | created | `WorkOrdersApi` (5 endpoints, exact §20.3 / B10 names, `work_order` nullable or missing), `PresignedCompletionUploader`, `LocationCrewPositions` (`allowMocked: true`), providers |
| `lib/features/crew_work_orders/{data,domain}/.gitkeep` | deleted | Folders now hold code |
| `lib/features/crew_work_orders/presentation/controllers/crew_providers.dart` | created | Injectable clock, sleep, 30 s interval, 5 s fix wait, `CompletionPhotoFiles` (pixel size + delete the EXIF original) |
| `lib/features/crew_work_orders/presentation/controllers/work_orders_controller.dart` | created | `crewWorkOrdersProvider` (list, `refresh` shared in flight, `settled`, `remove`, `replace`) |
| `lib/features/crew_work_orders/presentation/controllers/work_order_detail_controller.dart` | created | `workOrderDetailProvider(id)` (load from the list / fresh `mine`, ticket, `act()` → `DetailEvent`) |
| `lib/features/crew_work_orders/presentation/controllers/completion_controller.dart` | created | `completionProvider(id)` (fix stream, shutter, fresh-fix race, compression, `CompletionFlow`, retake / try again) |
| `lib/features/crew_work_orders/presentation/crew_messages.dart` | created | Distance format and code → l10n text |
| `lib/features/crew_work_orders/presentation/screens/crew_home_screen.dart` | edited | The placeholder becomes the real list |
| `lib/features/crew_work_orders/presentation/screens/work_order_detail_screen.dart` | created | Detail screen; injectable `crewMapBuilderProvider` and `crewGeoLauncherProvider` |
| `lib/features/crew_work_orders/presentation/screens/completion_camera_screen.dart` | created | Completion camera screen |
| `lib/features/crew_work_orders/presentation/widgets/{cp_work_order_card,cp_geofence_hint,crew_problem_view}.dart` | created | DS §6 `CpWorkOrderCard`, `CpGeofenceHint`; error state with the §18 countdown |
| `lib/app/router/routes.dart` | edited | **Crew lines only:** `crewWorkOrderPattern`, `crewWorkOrder(id)`, `crewCompletionPattern`, `crewCompletion(id)` |
| `lib/app/router/app_router.dart` | edited | **Crew lines only:** two child routes under `/crew` + 2 imports |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | 46 keys `crew*` / `workOrder*` / `completion*` appended at the end |
| `test/features/crew_work_orders/**` | created | Fakes, harness, 105 tests + 2 local-only goldens (`goldens/crew_completion_mocked.png`, `goldens/crew_list_ar.png`) |
| `docs/m3/reports/P5-03_REPORT.md`, `docs/m3/reports/assets/P5-03-*.png` | created | This report + 12 screenshots (`P5-03-push-cold-start.png` added for AC5 on 2026-12-10) |

`lib/core/design_system/components/cp_photo_capture_tile.dart` is **not edited**. Its completion variant (`cameraOnly` → "In-app camera only", `gpsAccuracyM` → "GPS ± N m") already meets DS §6. It is used on the completion result screen, and `crew_widgets_test.dart` covers it (adjustment 5).

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `test/app/router/app_router_test.dart` | 2 override lines + 2 imports. The router test signs in a WORKER and calls `pumpAndSettle`. The real `/crew` list now starts a network request that never finishes under fake async, so its spinner never settles and 2 tests timed out. The test now overrides `workOrdersRepositoryProvider` and `crewPositionsProvider` with the crew fakes. Assertions are unchanged |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 offline checks, R9 tests | ✅ | §4: format → codegen → analyze "No issues found!" → `flutter test --exclude-tags golden` **934 passed** → `check_layers: OK (33 domain files checked)`. R9 tests are listed in §5b |
| AC2 live: list with distance, Start travel → Start work, console updates | ✅ | §4b rows 1–4; `P5-03-list.png` (296 m), `P5-03-detail.png`, `P5-03-web-en-route.png`, `P5-03-web-in-progress.png` |
| AC3 live: ~80 m → amber → `OUTSIDE_GEOFENCE` with the server's `distance_m`; ~10 m → `200`, RESOLVED, photo in `GET /tickets/{id}` and the web drawer | ✅ | §4b rows 5–8; `P5-03-camera-amber.png`, `P5-03-geofence-error.png` ("You are 79.8 m …"), `P5-03-camera-green.png`, `P5-03-completed.png`, `P5-03-web-resolved.png` |
| AC4 live: mock provider → shutter disabled; no gallery anywhere | ✅ | §4b row 9: an `adb shell cmd location` test provider **is** reported as mocked on this emulator image (API 37). `P5-03-mock-blocked.png`; nothing was sent (`photos=['INITIAL']`). Gallery: the crew screens import no picker, and `crew_screens_test` asserts no "gallery" text |
| AC5 cold-start push tap | ✅ | §4b row 10 (2026-12-10, `dev` at `7ce8d52` with P5-04 #58). A tap on the `WORK_ORDER_ASSIGNED` notification with the app process killed opens `/crew/work-orders/{work_order_id}` for the right job; `P5-03-push-cold-start.png`. Unit coverage: `crew_screens_test` "cold start with an unknown id", `crew_controllers_test` "cold start (from a push): refetches mine" |
| AC6 screenshots, no real names or phones | ✅ | `docs/m3/reports/assets/P5-03-{list,detail,camera-amber,camera-green,geofence-error,completed,mock-blocked,list-ar,web-en-route,web-in-progress,web-resolved}.png`. Seed data only; the console shows roles ("by Field crew"), not names; the photos are an emulated camera scene and a generated grey image |
| AC7 PR CI green, report written | ✅ | §4c: `mobile`, `agent-docs`, `protected-docs`, `no-ai-attribution` all pass |

## 4. Verification commands — real results
```text
# 2026-12-10, after `git rebase origin/dev` onto 4093323 (P5-05 #57) — "Successfully rebased", no conflicts.
# The new dev commits (P5-02 #56 backend/worker, P5-05 #57 web) change no file under frontend/mobile.
# Clean worktree of the rebased head, same order as .github/workflows/mobile.yml (format before codegen).
$ cd frontend/mobile && flutter pub get
Got dependencies!

$ dart format --set-exit-if-changed .
Formatted 265 files (0 changed) in 4.46 seconds.        (exit 0)

$ dart run build_runner build --delete-conflicting-outputs && flutter gen-l10n
Built with build_runner/aot in 72s; wrote 104 outputs.

$ flutter analyze
No issues found! (ran in 4.8s)

$ flutter test --exclude-tags golden
00:54 +934: All tests passed!                            (exit 0)

$ bash tool/check_layers.sh
check_layers: OK (33 domain files checked)               (exit 0)

# Note: in a checkout that already holds generated *.g.dart / l10n files, `dart format .` reports them as
# "changed" (generated code is not formatted). They are gitignored; CI formats before codegen, as above.

$ flutter test --tags golden test/features/crew_work_orders     (main checkout, local only)
+2: All tests passed!
```
Reuse of civic_report helpers (adjustment 4): the presentation layer imports `civicCategoriesProvider`, `ReportMessages` (category name/icon, status badge) and `CivicCategory`, all read-only. `check_layers.sh` passes, and nothing in `civic_report/**` was edited. The domain uses its own `ticketRefFor`, so `crew_work_orders/domain` imports nothing from another feature.

### 4c. PR CI (#55, https://github.com/Moaz-Waell/CityPulse/pull/55)
After the 2026-12-10 rebase on `4093323` (head `1e60fde`):

| Check | Result | Time |
|---|---|---|
| mobile | ✅ pass (re-run) | 7m27s |
| agent-docs | ✅ pass | 8s |
| protected-docs | ✅ pass | 7s |
| no-ai-attribution | ✅ pass | 8s |

The first `mobile` run (job 149301514685) passed Format, Generate code, Analyze, Layer check and Test, then failed in "Build debug APK": the runner's NDK 28.2.13676358 download was corrupt (`Error reading Zip content from a SeekableByteChannel`, `sdkmanager` exit 1). That is a runner download fault, not a code problem. A re-run of the failed job (149305880886) passed with no change.

First round (2026-12-09, base `81f0cfd`, head `d6f5796`): mobile ✅ 8m4s, agent-docs ✅, protected-docs ✅, no-ai-attribution ✅.

`backend` and `web` did not run (no backend or web file changed).

### 4b. Live verification (Moaz's laptop: stack + emulator, 2026-12-09)
AC2–AC4 were done on 2026-12-09 at base `81f0cfd` and were not repeated after the 2026-12-10 rebase. The rebase brought in only P5-02 (backend + worker: confirm/rate, disputes, auto-close) and P5-05 (web console). Neither changes the crew endpoints (`/work-orders/mine`, `/status`, `/completion`) or any mobile file, and the offline suite above is green on the new base. AC5 stays **pending — after P5-04 merge**.

Stack: `docker compose up -d --build` from the main repo folder at `81f0cfd` + this branch's app; `make android-ports`; `flutter run -d emulator-5554 --dart-define-from-file=env/local.json`; emulator `Medium_Phone_API_37.0` started with `-camera-back emulated -camera-front emulated` (the default back camera is the laptop webcam, which showed a person, so that screenshot was deleted and never saved). Tickets were created and assigned through the gateway with seed users (Sara reports, Mona triages + assigns crew 1). The web triage UI (P5-05) is not on `dev` yet. Phones are masked, and tokens and presigned URLs were never printed.

| # | Step | Result | Evidence |
|---|---|---|---|
| 1 | Sara reports at a fresh spot (30.06137, 31.24781) → receipt ACCEPTED → Mona triage HIGH → assign crew 1 | ✅ `202` → `ACCEPTED` → `200 TRIAGED` → `201 ACTIVE / ASSIGNED`, ticket `CP-9B3067AB` | script output |
| 2 | Omar (`+201*******04`) signs in; `adb emu geo fix 31.2478 30.0587` (~300 m away) | ✅ the list shows the job, "296 m", Assigned | `P5-03-list.png` |
| 3 | Open the job → Start travel | ✅ server `EN_ROUTE`; app shows "Start work"; console drawer "Crew en route", history row "by Field crew" | `P5-03-detail.png`, `P5-03-web-en-route.png` |
| 4 | Start work | ✅ server `IN_PROGRESS`; app shows "Complete"; console drawer "In progress", history "Crew en route → In progress · by Field crew" | `P5-03-web-in-progress.png` |
| 5 | `adb emu geo fix 31.24781 30.06209` (~80 m) → Complete | ✅ amber hint "80 m away. Move closer to the reported spot · ± 5 m" | `P5-03-camera-amber.png` |
| 6 | Shutter at ~80 m | ✅ `422 OUTSIDE_GEOFENCE` → "You are 79.8 m from the reported spot (limit 50 m). Move closer and retake." + Retake | `P5-03-geofence-error.png` |
| 7 | `adb emu geo fix 31.24781 30.06146` (~10 m) → Retake | ✅ green hint "10 m from the reported spot · ± 5 m" | `P5-03-camera-green.png` |
| 8 | Shutter at ~10 m | ✅ `200`; "Job completed — the citizen will be asked to confirm"; back to the list → empty. `GET /tickets/{id}` → `RESOLVED`, `work_order.status = COMPLETED`, `photos = [INITIAL, COMPLETION]`. Console drawer: "Fixed – confirm?", both photos, history Assigned → Crew en route → In progress → Fixed | `P5-03-completed.png`, `P5-03-web-resolved.png` |
| 9 | AC4: second job (`CP-CD4999B4`, IN_PROGRESS via API); `adb shell appops set com.android.shell android:mock_location allow`, `cmd location providers add-test-provider gps`, `set-test-provider-enabled gps true`, `set-test-provider-location gps --location 30.05415,31.25563 --accuracy 5` → Complete | ✅ red "Turn off mock location to continue"; shutter disabled; a tap sends nothing (`photos = ['INITIAL']`). Provider removed and the appop set back to `deny` afterwards | `P5-03-mock-blocked.png` |
| 10 | AC5 (2026-12-10, `dev` at `7ce8d52`, after P5-04 #58): Sara reports a fresh spot (30.0470, 31.2480) → `ACCEPTED`; Mona triage HIGH → `200 TRIAGED`; assign crew 1 → `201 ACTIVE / ASSIGNED`, ticket `CP-E76C44D0`. The worker logs `push sent (log)`, `template: WORK_ORDER_ASSIGNED` for Omar's user id (`PUSH_PROVIDER=log`). `POST_NOTIFICATIONS` granted; Omar signed in (device token registered); HOME, then `adb shell am kill com.citypulse` → `pidof` empty. A Firebase Console message to Omar's device token with the `data` map below; tap on the notification | ✅ `ActivityTaskManager: START … cmp=com.citypulse/.MainActivity (has extras)` from the notification, `Start proc … for next-top-activity` (new process = cold start); session restored (WORKER) → `GET /work-orders/mine` → `GET /tickets/{id}`; the screen is the crew work-order detail for `CP-E76C44D0` (map, Assigned, history, **Start travel**). The notification was cleared on tap | `P5-03-push-cold-start.png` |
| 11 | Arabic: `adb shell cmd locale set-app-locales com.citypulse --locales ar` | ✅ the list is RTL, Arabic labels, "0 م", the sign-out icon mirrored | `P5-03-list-ar.png` |

**AC5 notes (row 10).**
- **Data map.** With `PUSH_PROVIDER=log`, the worker log line names only `template` and `user_id`, so the Firebase Console message used the `data` map the worker builds for FCM. It comes from `worker/identity/notify/handler.py` (`_handle_push`: params + `template` + `deep_link`) and `civic/domain/notifications.py` (`work_order_pushes`, `work_order_link`), filled in with the real work order id:
  `template=WORK_ORDER_ASSIGNED`, `deep_link=citypulse://work-orders/9b6e7f03-efbc-4b84-b244-ee27123434bd`, `ticket_ref=CP-E76C44D0`, `work_order_id=9b6e7f03-efbc-4b84-b244-ee27123434bd`. Title and body are the server texts: "New job CP-E76C44D0" / "Open it to see the location."
- **Token.** The device token was read from `identity_db.device_tokens` and given only to the member. It is not in this report, the screenshots or any log.
- **First try.** The message arrived while the app was killed, and Android started the process only for the FCM broadcast (`FlutterFirebaseMessagingReceiver`). The first tap did not register (the notification stayed in the tray and no activity started). The process was killed again (`am kill`, `pidof` empty) with the notification still in the tray. The second tap opened the detail screen from a cold start, as recorded in row 10.

App log during the run: path templates and status codes only (`HTTP POST /api/civic/work-orders/{id}/completion → 422`). There are no coordinates, keys, URLs or phones (grep for `+20`, `30.06`, `uploads/`: 0 hits).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `app_router_test` worker tests timed out in `pumpAndSettle` | The real `/crew` list now loads from the network; under fake async that request never completes, so the spinner animates forever | Crew fakes overridden in that test (§2 out-of-scope edit) |
| 2 | `ref.exists` is deprecated in Riverpod 3.5, and its replacement (`provider.exist`) is not in 3.5.0 | — | Detail and completion keep the list provider alive with `ref.listen` and read work orders only through it (`settled()` / `refresh()`). No second `mine` parser, no `exists` |
| 3 | The emulator's back camera was the laptop webcam (a real person in frame) | AVD default `webcam0` | Restarted the emulator with `-camera-back emulated` (command-line flag only, AVD config unchanged); the webcam screenshot was deleted |
| 4 | Appending l10n keys through a JSON rewrite reformatted the whole `app_en.arb` | `json.dumps` re-indents | Reverted; keys appended as text, so the diff is append-only |
| 5 | The first `git add` aborted on a missing `.gitkeep` path | Pathspec error aborts the whole `add` | Local commits reset (not pushed) and redone |

### 5b. R9 tests (105 + 2 goldens)
- `domain/work_order_rules_test.dart` (20): haversine, freshness 10 s / 11 s / skew / null, hint inside / outside 80 m / mocked / noFix, action per status, `canComplete` (mocked, stale, accuracy outside 0–10 000, NaN), `CompletionProof` JSON with `Z`, ticket ref.
- `domain/work_order_flows_test.dart` (21): §18 wait (2/4/8 s, Retry-After wins, 30 s cap, waitable codes); status: 200, 409 conflict, 403, 503 resend, **lost response 409 = target → changed**, 409 other status after a resend → conflict, 3 waits then failed; completion: happy path (shutter fix/time), OUTSIDE_GEOFENCE `distance_m`, PHOTO_TOO_OLD, 409 first send, 403, expired URL once / twice, MEDIA_KEY_NOT_OWNED renew, 503 same body, **lost response 409 RESOLVED → done**, **Try again → 409 RESOLVED → done without a new upload**, other 422.
- `data/work_orders_api_test.dart` (11): B10 `WorkOrderItem` / `WorkOrderOut`, no-position query, malformed item, status body, `TICKET_INVALID_TRANSITION` `current_status`, completion body + `OUTSIDE_GEOFENCE` `distance_m` / `errors[0].field`, ticket detail with `work_order` object / null / missing, upload-urls body, uploader 403/500 mapping and no `Authorization`.
- `presentation/crew_controllers_test.dart` (21): list refresh with/without fix, problem keeps items; detail cold start, unknown id, Start travel, 409 refresh, **status lost-response rule**, 403; completion happy path, OUTSIDE_GEOFENCE + retake, PHOTO_TOO_OLD, stale fix waits for a fresh one, stale fix no fix → noFix, mocked fix blocks, **completion lost-response rule**, 409 conflict, Try again without a new upload, unknown work order, double tap sends once.
- `presentation/crew_screens_test.dart` (21): list cards / tap / "—" / empty / 503 countdown / non-retryable / 30 s timer only while visible / pull-to-refresh / Arabic RTL; detail map + photos + history + actions, Complete route, 409 toast, 403 + back, cold-start unknown id, Open in Maps + failure toast; completion green → done → list empty (no gallery text, shutter semantics label), amber → OUTSIDE_GEOFENCE text → Retake, PHOTO_TOO_OLD, mocked blocks the shutter, stale fix → "Waiting for GPS", 409 → detail, network → Try again → done.
- `presentation/crew_widgets_test.dart` (11): card (tnum, 2 lines, ≥ 48 dp, one tap, semantics label), hint inside / outside / mocked / noFix live label / Arabic, `CpPhotoCaptureTile` completion variant, role guard (WORKER allowed on both paths, CITIZEN → `/home`, signed out → `/login`), route builders.
- `presentation/crew_goldens_test.dart` (2, `--tags golden`, local only): mocked-fix camera screen, Arabic list.

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The detail map shows the ticket pin only, not the crew's own position | R2 says "and, when known, the crew's position". `CpMap` (core, out of scope) exposes only `onMapCreated`; maplibre_gl 0.28.1 skips annotations until the style loads, and that callback is not reachable through `CpMap`. The distance ("296 m away") is shown as text instead | Add an `onStyleLoaded` pass-through to `CpMap` in a later task (P7 polish), then a `addCircle` for the crew fix |
| 2 | A distance just over 50 m may read "50.0 m (limit 50 m)" | Server rounds the shown value (P5-01 B6 #3); the app shows the server's number | None (accepted in P5-01) |
| 3 | `distance_m` in the list comes from the server; the completion hint uses haversine on the device | They can differ by a few metres; the server decides | None |
| 4 | Retrying the list after a `503` hides "Try again" while "Wait N s" counts down (`CpErrorState` shows the button only when `retryable`) | Same result as "disabled"; the countdown text is shown | None |
| 5 | Second live ticket `CP-CD4999B4` stays IN_PROGRESS in the local DB | Local data only | `make reset` if wanted |

## 7. Manual human steps needed
- [x] AC5 after P5-04 is merged: tap a `WORK_ORDER_ASSIGNED` notification with the app killed and confirm `/crew/work-orders/{work_order_id}` opens (row 10 of §4b) — done 2026-12-10.
- [ ] Live checks on an emulator: start it with `-camera-back emulated` so no real person is in the frame.

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes are those of §20.3 / P5-01 B10: `GET /work-orders/mine?lat&lng`, `POST /work-orders/{id}/status {action}`, `POST /work-orders/{id}/completion {media_key, capture_location {lat, lng, accuracy_m}, captured_at}`, `GET /tickets/{id}` (`work_order` nullable), `POST /media/upload-urls {media_type: COMPLETION, count: 1, ticket_id}`; codes `NOT_ASSIGNED_CREW`, `TICKET_INVALID_TRANSITION` (`current_status`), `OUTSIDE_GEOFENCE` (`distance_m`), `PHOTO_TOO_OLD`, `MEDIA_KEY_NOT_OWNED`, `TICKET_NOT_FOUND`
- [x] Mobile layer check passes; `crew_work_orders/domain` is pure Dart
- [x] No secrets or PII: no phone or name in code, fixtures or logs; `toString` of `WorkSite`, `UploadSlot`, `CompletionProof`, `CrewPhoto` redacts
- [x] No OpenAPI change (no backend or web file touched)
- [x] Design-system tokens only (`CpSpace`, `CpRadius`, `CpSize`, `CpText`, semantic colours); Phosphor icons; direction-matched icons only
- [x] No AI attribution in commits (checked with `git log --format=%B`); the PR text is exactly the one requested
- [x] Commits by the member's own git identity (Moaz Wael)
- [x] Not edited: `lib/core/{media,location,notifications}/**`, `lib/features/{my_tickets,civic_report}/**`, `role_guard.dart`, Android manifest

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| `CpMap` gains an optional `onStyleLoaded` callback | Lets features add annotations (crew position on the work-order map, §6 #1) without forking the map widget | DESIGN_SYSTEM §7 (maps) |

## 10. Notes for P5-04 (push routes) and P7-05 (integration tests)
**Route paths** (`lib/app/router/routes.dart`):
- `Routes.crewWorkOrder(workOrderId)` → `/crew/work-orders/{workOrderId}` (pattern `Routes.crewWorkOrderPattern`). Use it for `WORK_ORDER_ASSIGNED` (`params.work_order_id`).
- `Routes.crew` → `/crew` for `WORK_ORDER_CANCELLED`.
- `Routes.crewCompletion(workOrderId)` → `/crew/work-orders/{workOrderId}/complete` (camera; not a push target).

Both are child routes of `/crew`, so `context.go(Routes.crewWorkOrder(id))` keeps `/crew` underneath and the role guard needs no change. A cold start with only the id works: the detail waits for the list's first `mine` and refetches once if the id is missing; still missing → "no longer assigned".

**Providers** (Riverpod code-gen):
- `crewWorkOrdersProvider` (`CrewWorkOrders`: `refresh()`, `settled()`, `remove(id)`, `replace(order)`). On a `WORK_ORDER_*` push in the foreground, P5-04 can call `ref.read(crewWorkOrdersProvider.notifier).refresh()`.
- `workOrderDetailProvider(workOrderId)` (`load()`, `reload()`, `act()` → `DetailEvent`).
- `completionProvider(workOrderId)` (`shoot(takePicture)`, `tryAgain()`, `retake()`; `CompletionPhase`).
- Overridable seams: `workOrdersRepositoryProvider`, `completionUploaderProvider`, `crewPositionsProvider`, `crewClockProvider`, `crewSleepProvider`, `crewRefreshIntervalProvider`, `crewFixWaitProvider`, `completionPhotoFilesProvider`, `crewMapBuilderProvider`, `crewGeoLauncherProvider`.

**`integration_test` keys (list → detail → complete):**
- list: `crew.list`, `workOrder.card.<workOrderId>`, `crew.empty`, `crew.error`, `crew.refreshFailed`
- detail: `workOrder.detail`, `workOrder.status`, `workOrder.photos`, `workOrder.openMaps`, `workOrder.action` (Start travel / Start work / Complete), `workOrder.notAssigned`
- completion: `completion.hint` (`CpGeofenceHint`; inner `geofence.inside|outside|mocked|noFix`), `completion.shutter`, `completion.waitingGps`, `completion.photo`, `completion.sending`, `completion.error`, `completion.retake`, `completion.tryAgain`, `completion.done`, `completion.notAssigned`, `completion.cameraDenied`, `completion.cameraFailed`

For tests on fakes, `test/features/crew_work_orders/presentation/crew_harness.dart` mounts the exact nested crew routes over `crew_fakes.dart`.
