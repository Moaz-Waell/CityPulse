# P3-03 — Completion Report

| Field | Value |
|---|---|
| Task | P3-03 — Mobile civic reporting: category, 1–3 photos + compression, presigned upload, map pin + landmark, 30 m nearby → upvote, submit + receipt polling, My tickets |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P3-03-mobile-civic-report` @ `b362e0d` (+ this report commit) |
| PR | not opened yet (task says stop before the PR) |
| Rebased on `origin/dev` at | `04fd773` (P3-04 merged, PR #37; built on `eb8da45`, P3-02) |
| Overall status | ⚠️ AC1–AC7 ✅ (AC5–AC7 live check by Shahd, 2026-12-07). AC8 partial: AC8a "Upvoted" chip by widget test (live recheck at Gate G4), AC8b/c skipped (blocker #10). Live findings §6 #9–#11 to fix by David. AC9 = PR CI (PR not opened yet) |

## 1. Summary
- **Report flow (`/report`).** Four steps, all driven by one Riverpod notifier (`ReportFlowController`):
  1. **Category.** Seeded codes get localised names and a Phosphor icon; unknown codes fall back to `name`. A load error shows `CpErrorState` with "Try again".
  2. **Photos (1–3).** The in-app camera stays open for the whole step through one `ReportCamera` controller. "Choose from gallery" is allowed (`image_picker` 1.2.4, pinned). Each photo goes through `ImageCompressor.compressFile` (≤ 1920 × 1080, EXIF removed) at quality 80, then 70, then 60 until it is ≤ 1,048,576 bytes; otherwise the app says "Photo is too large, take it again". The raw file is deleted right after.
  3. **Location.** A fixed centre pin starts at the GPS fix. A mocked fix is rejected with a message. There is a "Use my location" chip, a hint when the pin is outside Egypt (Continue disabled), and an optional landmark field (≤ 200 characters, with counter).
  4. **Review.** Back navigation keeps every field. Leaving with data asks before discarding. The SOS bar is on every step.
- **Nearby check (30 m).** `GET /tickets/nearby` runs when the step is entered and 600 ms after the map stops moving. On first entry it waits for the start position (the GPS fix, or "no fix"), so it never offers a ticket near the Cairo default pin.
  - A match opens a sheet with the photo (a placeholder when `null` or broken), the status badge, "{n} m away · {upvotes}", **Upvote this report**, and "It's a different problem". The second option explains that the worker may still merge the report.
  - A failed check is logged by code only and never blocks the flow.
- **Submit (`ReportSubmitFlow`, pure Dart).** Upload URLs → direct `PUT`s (no `Authorization` header) → `POST /tickets` with `Idempotency-Key`.
  - The key is a UUID v4 from `Random.secure()`, using the existing `uuidV4`; no new package. It is created when Submit is first tapped and kept in the flow state.
  - All nine rules from the task are implemented and each has its own test (§3, AC4). A retry after a 503 never uploads again.
- **Receipt (`/report/receipt/:receiptId`).**
  - `CpReceiptTracker` shows "Sending…" → "Received" / "Added as upvote" / "Not sent", with the receipt id in mono.
  - Polling runs every 2 s for 20 s, then every 5 s up to 2 min. It stops on a final state, on `404` ("Check My reports"), or when the screen is left. A `REPORT_*` push re-polls at once.
  - FAILED shows plain text for each of the 4 `failure_code`s, plus "Try again". It keeps category, pin and landmark, asks for new photos on `MEDIA_MISSING`, re-picks the category on `CATEGORY_INACTIVE`, and turns a closed upvote target into a new report.
- **My reports (`/tickets`, `/tickets/:ticketId`).**
  - The list uses `next_cursor` infinite scroll and pull to refresh. Each row shows the category, `ticket_ref`, the status badge, a "Reported"/"Upvoted" chip, the relative time and the upvote count.
  - The list has an empty state, and it refreshes on `REPORT_*` pushes.
  - The detail screen shows a photo pager (a broken photo refetches the detail **once** for fresh URLs), the status, a map with `CpMapPin`, the landmark, the upvotes and a history timeline. `404` shows a friendly not-found screen.
- **Push and logging.**
  - `PushTemplate` gains `REPORT_ACCEPTED`, `REPORT_MERGED` and `REPORT_FAILED`. The first two route to `/tickets/{ticket_id}` (UUID-checked), the third to `/tickets`; existing `app.dart` tap handling opens them.
  - `TraceInterceptor` now logs the **path template** only: ids become `{id}` and the query string is dropped (no coordinates from `/nearby`).

## 2. Files created / edited
| Path (under `frontend/mobile/`) | Action | What changed |
|---|---|---|
| `lib/features/civic_report/domain/{civic_models,report_draft,civic_repository,report_submit_flow,receipt_poller,photo_budget}.dart` | created | Pure Dart: models + `ticketRef`, draft + body rules, ports, submit rules, poll policy + poller, size loop |
| `lib/features/civic_report/data/civic_intake_api.dart` | created | Categories, upload-urls, nearby, `POST /tickets` (+ `Idempotency-Key`), receipts; `CivicPresignedUploader` over `PresignedUploader` |
| `lib/features/civic_report/presentation/controllers/{report_flow_controller,categories_controller,receipt_controller}.dart` | created | Flow state + submit, categories cache, receipt polling |
| `lib/features/civic_report/presentation/screens/{report_screen,report_category_step,report_photos_step,report_location_step,report_review_step,receipt_screen}.dart` | created | R1–R7 screens |
| `lib/features/civic_report/presentation/widgets/{report_pin_map,nearby_match_sheet}.dart`, `report_messages.dart` | created | Fixed-pin map (MapLibre + visible OSM attribution), nearby sheet, texts/icons/status mapping |
| `lib/features/civic_report/presentation/screens/citizen_home_screen.dart` | edited | "Report a problem" + "My reports" entries (keeps `CpSosBar`) |
| `lib/features/my_tickets/{domain/my_tickets,data/tickets_api}.dart` | created | Ticket read models + port; `/tickets/mine`, `/tickets/{id}` |
| `lib/features/my_tickets/presentation/{controllers/my_tickets_controller,screens/my_tickets_screen,screens/ticket_detail_screen,ticket_labels}.dart` | created | R8 |
| `lib/core/design_system/components/{cp_photo_capture_tile,cp_receipt_tracker}.dart` | created | DS §6 components (tokens only) |
| `lib/core/media/report_camera.dart` | created | One-camera-per-flow controller copied from the `KycCamera` pattern (KYC code not refactored) |
| `lib/core/notifications/push_messages.dart` | edited | `REPORT_*` templates, `ticketId`, `failureCode`, `isReport`, `route` |
| `lib/core/network/trace_interceptor.dart` | edited | `pathTemplate()`: ids → `{id}`, no query string |
| `lib/app/router/{routes,app_router,role_guard}.dart` | edited | `/report`, `/report/receipt/:receiptId` (top level), `/tickets`, `/tickets/:ticketId`; VERIFIED citizens may open `/home`, `/report/**`, `/tickets/**` |
| `lib/core/l10n/app_en.arb`, `app_ar.arb` | edited | 104 keys `report*` / `receipt*` / `tickets*` appended at the end (EN + AR) |
| `pubspec.yaml`, `pubspec.lock` | edited | `image_picker: 1.2.4` (exact pin; lock only adds packages, nothing upgraded) |
| `test/features/civic_report/**`, `test/features/my_tickets/**` | created | R10 (incl. the `FakeCivicApi` helper in `test/features/civic_report/civic_fakes.dart`) |
| `test/core/{design_system/components/cp_civic_components_test,media/report_camera_test,notifications/push_messages_test}.dart` | created | Components, camera, push |
| `test/core/{network/trace_interceptor_test,media/image_compressor_test}.dart`, `test/app/router/role_guard_test.dart` | edited | Nearby/path-template, quality param, civic routes |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `lib/core/media/image_compressor.dart` | R2 needs quality 70 / 60. I added an optional `jpegQuality` parameter (default 80) to `compressFile`, so KYC behaviour does not change. Copying the compressor would have meant a second EXIF guard |
| `lib/features/onboarding/kyc/presentation/screens/kyc_status_screen.dart`, `.../controllers/kyc_status_controller.dart` | One-line guard each: `if (event.isReport) return/skip`. Without it, a `REPORT_*` push would show the KYC toast ("Your identity check needs attention") and poke the KYC watcher |
| `lib/app/router/role_guard.dart` | The task gives me `lib/app/router/*`. The guard sent every VERIFIED citizen path except `/home` back to `/home`, so `/report` and `/tickets` would have been unreachable |
| `test/app/router/role_guard_test.dart` | `test/app/**` is not in the task's test list; it gets 18 cases for the new civic routes (verified opens them; unverified → `/onboarding`; worker → `/crew`; signed out → `/login`; `/sos` still open) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: `dart format --set-exit-if-changed .` 0 changed; `build_runner` OK; `flutter analyze` no issues; `flutter test --exclude-tags golden` **684 passed**; `check_layers: OK (21 domain files checked)` |
| AC2 | ✅ | `no_raw_colors_test` green (part of the 684). Icons are Phosphor only. 104 keys in both ARB files (`l10n_test` green). Badges reuse `CpStatus` with the DESIGN_SYSTEM §3.1 labels: `cp_civic_components_test` checks "Sending…", "Received", "Added as upvote" and "Not sent", and the screens check "Submitted" and "In progress". The Arabic "upvote" wording uses the existing term تأييد |
| AC3 | ✅ | Grep below + log-capture test `AC3: no URL, storage key, token, idempotency key or coordinate in any log line` (captures `TraceInterceptor` and `debugPrint` lines through nearby, a storage 403, a 503 and the receipt) + `P3-03: the nearby URL logs its path only, never the coordinates (AC3)` |
| AC4 | ✅ | `report_submit_flow_test.dart`: **`AC4: one submission keeps the same Idempotency-Key and body across 503 retries and "Try again", and never uploads twice`**: passed (5 POSTs, 1 key, 1 upload-urls call, 2 PUTs). Also in the UI: `503 during submit: retry UI, then "Try again" succeeds with the same key and one upload`: passed |
| AC5 | ✅ | Live check by Shahd 2026-12-07 (§4b) |
| AC6 | ✅ | Live check by Shahd 2026-12-07 (§4b) |
| AC7 | ✅ | Live check by Shahd 2026-12-07 (§4b); AC7b used `adb reverse --remove tcp:9000` because airplane mode does not cut `adb reverse` traffic |
| AC8 | ◐ | Live check by Shahd (§4b): AC8a partial ("Upvoted" chip covered by widget test, live recheck at Gate G4 with a second VERIFIED seed citizen); AC8b/c skipped, blocker #10 |
| AC9 | ⏳ | PR not opened yet (task: stop before the PR). CI results go here after the push |

**AC3 grep** (every log call in new/changed code):
```text
report_flow_controller.dart:49:  AppLog.warn('report: temp photo could not be deleted');
report_flow_controller.dart:229: AppLog.warn('report: photo not kept (${e.runtimeType})');
report_flow_controller.dart:307: AppLog.warn('report: submit crashed (${e.runtimeType})');
report_flow_controller.dart:317: AppLog.warn('report: session refresh failed (${e.runtimeType})');
report_flow_controller.dart:324: AppLog.info('report: submitted (${draft.kind.name}, ${draft.photos.length} photos)');
report_flow_controller.dart:327: AppLog.info('report: submit ended (${outcome.runtimeType})');
report_location_step.dart:107:   AppLog.info('report: nearby check skipped (${p.code})');
report_location_step.dart:110:   AppLog.info('report: nearby check skipped (${e.runtimeType})');
report_photos_step.dart:68:      AppLog.warn('report: gallery failed (${e.runtimeType})');
report_camera.dart:162:          AppLog.warn('report camera: open failed (${e.runtimeType})');
trace_interceptor.dart:          'HTTP <METHOD> <path template> → <status>'   (ids → {id}, no query)
```
Types, codes and counts only. `toString()` of `ReportLocation`, `MediaUploadTarget`, `TicketPhoto`, `SubmitSession`, `NearbyMatch` and `IntakeReceipt` never includes coordinates, URLs, storage keys or the idempotency key (tested).

## 4. Verification commands — real results
```text
# first run: branch on origin/dev eb8da45 — David's laptop, no Docker, no emulator
cd frontend/mobile
flutter clean                                      → build/ removed (see §5 #1)
flutter pub get                                    → Got dependencies (exit 0)
dart format --set-exit-if-changed .                → Formatted 242 files (0 changed); exit 0
dart run build_runner build --delete-conflicting-outputs → Built with build_runner/aot in 42s; wrote 78 outputs
flutter analyze                                    → No issues found!
flutter test --exclude-tags golden                 → 01:19 +684: All tests passed!
bash tool/check_layers.sh                          → check_layers: OK (21 domain files checked)

# rerun after rebasing on origin/dev 04fd773 (P3-04: web + nginx only, no mobile files), commit b362e0d
flutter pub get                                    → Got dependencies!
dart format --set-exit-if-changed .                → exit 1: the 37 changed files are all gitignored *.g.dart left by the previous build_runner; 0 tracked files (see note)
dart run build_runner build --delete-conflicting-outputs → Built with build_runner/aot; wrote 37 outputs
flutter analyze                                    → No issues found!
flutter test --exclude-tags golden                 → 01:05 +684: All tests passed!
bash tool/check_layers.sh                          → check_layers: OK (21 domain files checked)

# rerun for the live-check fixes §6 #9–#11 (on Shahd's 1920432) — David's laptop, no Docker, no emulator
rm -rf build                                       → the APK build output from the compile check (see §5 #1)
dart format --set-exit-if-changed .                → exit 1: the 38 changed files are all gitignored *.g.dart from the previous build_runner; tracked files: 200 checked, 0 changed (see note)
dart run build_runner build                        → Built with build_runner/aot in 13s
flutter analyze                                    → No issues found!
flutter test --exclude-tags golden                 → 01:08 +687: All tests passed!
bash tool/check_layers.sh                          → check_layers: OK (21 domain files checked)
```
Live-check fix tests (`report_flow_screen_test`, +3 and 1 changed): "§6 #10 (D6-3): with the nearby sheet open the SOS bar is visible and tappable → SOS"; "§6 #11: a network error keeps the connection text"; the existing "503 during submit" test now expects "Reporting is temporarily unavailable"; "§6 #9: after Retry-After, "Try again" is disabled while "Please wait N s" shows, then enables". With the `lib/` changes reverted, the #9, #10 and 503 tests fail; with them, all pass.

Android compile check (CI's `mobile` job does not build an APK; Gradle only, no emulator, D-M3-22):
```text
flutter build apk --debug --dart-define-from-file=env/local.json → ✓ Built buildpp\outputslutter-apkpp-debug.apk (assembleDebug 180.6 s; only javac deprecation notes)
```
No manifest change was needed for `image_picker` 1.2.4.

Format note: in the CLAUDE.md order (format **before** codegen, as CI runs it on a fresh checkout), `dart format --set-exit-if-changed .` exits 0. After `build_runner`, a dry run flags exactly 37 files, **all `*.g.dart`**. These are gitignored generated files that `build_runner` writes unformatted. `dart format --output=none . | grep Changed | grep -v '\.g\.dart$'` prints nothing.
New or extended tests: `report_submit_flow_test` (14), `receipt_poller_test` (7), `report_draft_test` (7), `civic_api_parsing_test` (5), `report_flow_screen_test` (14), `receipt_screen_test` (11), `my_tickets_screen_test` (7), `cp_civic_components_test` (8), `report_camera_test` (4), `push_messages_test` (5), `trace_interceptor_test` (+2), `image_compressor_test` (+1), `role_guard_test` (+18).

**PR CI:** not run yet (PR not opened).

### 4b. Live verification by proxy (D-M3-22)
Stack + emulator (or USB phone with `make android-ports`) on Shahd's or Moaz's laptop, with P3-01 + P3-02 merged (`dev` @ `eb8da45`) and this branch. Commands: task §5.

**Run 2026-12-07 by Shahd.** Branch @ `b24f988` (on `dev` @ `04fd773`: P3-01 + P3-02 + P3-04 merged). Emulator `citypulse_pixel` (`user` build, Play services), `make android-ports` (8080 + 9000). `docker compose up -d --build` → `SMOKE_STRICT=1 make smoke` → `smoke: done` (again after AC7a). `flutter pub get`, `build_runner` (78 outputs), `flutter run --dart-define-from-file=env/local.json`. Nothing was fixed during the run. GPS was set with `adb emu geo fix`. Sara already had Roads ticket `CP-3B01A648` exactly at Tahrir from the P3-01/P3-02 checks, so the test points were computed with PostGIS `ST_Project`: A = 200 m at 200° from Tahrir (AC5), B = A + 10 m E (AC6 upvote), B2 = A + 12 m N (AC6 different problem), C = 200 m W of Tahrir (AC7). Each fresh point was ≥ 189 m from every existing ticket. Screenshots: `docs/m3/reports/assets/P3-03-live-*.png` (12).

**Setup before AC5:**
- **Emulator location.** Set it to Tahrir in the emulator's extended controls (Location → 30.0444, 31.2357). The default emulator fix is in California: the app would jump there, show "outside Egypt" and disable Continue.
- **Mock location.** If the app shows "Turn off mock location" (some images flag the emulator fix), drag the map to Tahrir by hand or use a USB phone.
- **Second citizen for AC8.** Only Sara is a seeded VERIFIED citizen. AC5–AC6 alone produce one ticket shown as "Reported": Sara's second reports merge into her own ticket, and §17 adds no `UPVOTE` row for that (§6 #7). For the "Upvoted" chip, a second VERIFIED citizen reports a Roads problem near Tahrir first. Use, for example, the account verified with the demo card in the P2-05 live check. Sara then upvotes that report from the nearby sheet.

| Step (Task Prompt AC5–AC8) | Run by | Result | Evidence |
|---|---|---|---|
| AC5: Sara → Report → Roads → 2 photos → pin at Tahrir → submit → receipt `ACCEPTED` → ticket detail shows both photos; `make android-ports` used | Shahd | ✅ | Worker `civic intake done` receipt `c81d0351…` **ACCEPTED** `CP-537221BF` (828 ms, 9 lock cells); `civic.tickets` +1 with 2 `ticket_media` rows, 0.1 m from point A. No nearby sheet (nearest same-category ticket ~200 m). Ticket detail: "Swipe to see all 2 photos", Submitted badge, map pin + OSM attribution; swiped through every photo, all load (`P3-03-live-ac5-ticket-detail.png`). No AC5 receipt screenshot: ACCEPTED comes from the worker line (`P3-03-live-ac7a-accepted.png` shows the same Received screen) |
| AC6: second report, same category, 10 m away → nearby sheet → Upvote → `MERGED` (Sara upvoting her own report → `MERGED`, count unchanged, expected); "different problem" path → also `MERGED` by the worker, shown correctly | Shahd | ✅ | Sheet: photo, Submitted, "10 m away · No upvotes", Upvote / It's a different problem + worker hint (`P3-03-live-ac6-nearby-sheet.png`). Review "Upvoting report CP-537221BF" (`P3-03-live-ac6-review-upvote.png`) → app `report: submitted (upvote, 1 photos)` → worker `d1d44778…` **MERGED** `CP-537221BF` (`P3-03-live-ac6-receipt-merged.png`). "Different problem": app `report: submitted (report, 1 photos)` → worker `4cf8873c…` **MERGED** `CP-537221BF` (`P3-03-live-ac6-diff-merged.png`). Tickets stay 12, `upvote_count` 0, subscribers REPORTER only, media 2 → 4 |
| AC7a: `docker compose stop redis` during submit → retry UI ("Trying again in N s", then "Try again"); `start redis` → "Try again" succeeds with the same key and **one** ticket | Shahd | ✅ | Redis stopped on the review screen (`upload-urls` signs locally, so only `POST /tickets` is hit). `upload-urls` 200 + 1 PUT, once. `POST /api/civic/tickets` → **503 × 4** (1 + 3 auto retries; gaps ≈ 13/13/16 s = back-off 5/5/8 s from §6 #1 + ~8 s for each request to fail) → `submit ended (SubmitFailed)`; UI "Your report could not be sent… it will not be sent twice. Please wait 5 s before trying again." + Try again (`P3-03-live-ac7a-retry.png`). `start redis` → Try again → **202**, no new `upload-urls` → worker `4a775a56…` **ACCEPTED** `CP-D40447B7` (`P3-03-live-ac7a-accepted.png`). `redis-cli --scan --pattern 'civic:idem:7c1a0000-0000-4000-8000-000000000009:*' \| wc -l`: **9 → 10 (+1)**; `civic.tickets` **12 → 13 (+1)**. Worker reconnected by itself; smoke green afterwards. With Redis down no 503 attempt could store a key, so the live run proves one stored submission and no duplicate ticket; the same-key property itself is the AC4 unit test |
| AC7b: airplane mode during upload → clear error, no crash | Shahd | ✅ (substitute) | Airplane mode alone does not cut emulator traffic (it goes through `adb reverse`): the submit went through (`airplane_mode_on=1`, worker `3ffd6577…` MERGED, `P3-03-live-ac7b-airplane-noeffect.png`). Substitute: `adb reverse --remove tcp:9000` (storage unreachable, API reachable) → `upload-urls` 200, `WARN upload: network error (connectionError) after 3 tries`, `submit ended (SubmitFailed)`, **no `POST /tickets`**; UI "The photos could not be uploaded. Check your connection and try again." + Try again, photos kept, **no crash** (`P3-03-live-ac7b-upload-error.png`). Ports restored with `make android-ports` |
| AC7c: a photo from the gallery works (system photo picker) | Shahd | ✅ | A non-ID test image was pushed to the emulator gallery. Choose from gallery → `upload-urls` 200 → `POST` 202, `report: submitted (report, 1 photos)` → worker `f253a13d…` **MERGED** `CP-D40447B7`, `ticket_media` +1 (`P3-03-live-ac7c-gallery-receipt.png`). Swiping CP-D40447B7's photos shows the gallery image loading from storage |
| AC7d: Arabic UI screenshot of the receipt screen | Shahd | ✅ | System locale `ar-EG`; the receipt stays open across the change (`configChanges` has `locale`): RTL mirrored, tracker right → left, badge "أُضيف كتأييد", "رقم الإيصال" + id in Latin mono, "عرض البلاغ", SOS "استغاثة طارئة" (`P3-03-live-receipt-ar.png`) |
| AC8a: My reports lists Sara's own ticket ("Reported") and the second citizen's ticket she upvoted ("Upvoted") — see setup | Shahd | ◐ partial: "Upvoted" chip covered by widget test, live recheck at Gate G4 with a second VERIFIED seed citizen | 3 rows, all **Reported**: CP-D40447B7, CP-537221BF, CP-3B01A648, each Submitted + "No upvotes" + relative time; matches `civic.ticket_subscribers` (3 × REPORTER, `upvote_count` 0) (`P3-03-live-ac8a-my-reports.png`). No second VERIFIED citizen exists on this laptop (the P2-05 VERIFIED account and demo card are Moaz's; the emulator camera cannot photograph a card), see §6 #7. The chip is covered by `my_tickets_screen_test.dart` ("rows: … Reported / Upvoted chip …", `source: 'UPVOTE'` → "Upvoted") |
| AC8b: tap a `REPORT_ACCEPTED` push with the app **in the background** → the ticket opens (`PUSH_PROVIDER=fcm`, or skip with a note if FCM keys are not rotated yet — blocker #10) | Shahd | ⏭ skipped, blocker #10 | Worker runs `PUSH_PROVIDER=log`. It logged `push handled` / `push sent (log)` for `REPORT_ACCEPTED` × 2 and `REPORT_MERGED` × 4, one per receipt above |
| AC8c: same tap with the app **killed** → note where it lands (the ticket, or `/home`; see §6 #8) | Shahd | ⏭ skipped, blocker #10 | As AC8b; §6 #8 stays open |

Things worth watching live:
- the mock-location toast (use a real fix);
- the camera released when leaving the photos step;
- no `Unhandled Exception` / `setState() called after dispose` in logcat;
- app log lines never contain `localhost:9000`, `X-Amz`, `uploads/` or coordinates.

**Watched live (whole run):** logcat (app pid) + `flutter run` output, 8,007 lines, scanned after every step for `Unhandled Exception`, `setState() called after dispose`, `localhost:9000`, `X-Amz`, `uploads/`, `Idempotency-Key`, `Bearer `, `+20` and coordinates → **0 hits each**. Request lines carry the path template only (`HTTP GET /api/civic/receipts/{id} → 200`). R7: going back past the first step shows "Discard this report?" and Discard works. Backend: 6 × `civic intake done` (2 ACCEPTED, 4 MERGED); the only backend errors were during the planned Redis stop. New live findings: §6 #9–#11.

**Backend notes (P3-01, outside this branch):** with Redis stopped each `POST /tickets` took ~8 s to return 503, so Try again appeared ~43 s after Send; civic logged `Future exception was never retrieved … gaierror(-2, 'Name or service not known')` twice (a Redis connection future nobody awaited), which stopped once Redis was back. The worker's `stream read failed` / `reclaim failed: ConnectionError` lines in that window are expected.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `dart format .` crashed with `PathNotFoundException` under `build/flutter_image_compress_common/.transforms/…` | A 2.9 GB gitignored Android build cache whose paths are too long for Windows (P2-05 hit the same) | `flutter clean` (regenerable output only), then the exact task commands in order |
| 2 | Category / ticket-detail error states never showed in tests | Riverpod 3 retries failed providers on its own | `@Riverpod(retry: _noRetry)` on both providers (the screens have their own "Try again"; same pattern as `onboardingHasAddress`) |
| 3 | Receipt / My reports widget tests hung at the end | The test harness closed the broadcast push stream before disposing the container that listened to it (`close()` waits for listeners) | Tear-downs registered in the right order |
| 4 | Review findings fixed before tests were written | Location step wrote to a provider during build; the first nearby check ran on the Cairo default pin; 3 × 112 dp tiles overflowed a 360 dp phone; categories stayed cached after `CATEGORY_INACTIVE`; `KYC_REQUIRED` → `/onboarding` was bounced by the guard while the token still said VERIFIED; Android back on the receipt left the app | Post-frame write; check only after the start position is known; tiles sized from the width (test at 360 dp); invalidate categories on `start()` and `CATEGORY_INACTIVE`; `SessionController.refresh()` before going to onboarding; `PopScope` → `/home` |
| 5 | **Live check §6 #10:** the nearby sheet hid the SOS bar (D6-3) | `showModalBottomSheet` puts a barrier over the whole screen, including the screen's `CpSosBar` | Smaller change: the sheet now ends with its own `CpSosBar` (`nearby.sos`). It closes the sheet with `NearbyChoice.sos` and the location step opens `/sos`. SOS is not an answer to the sheet, so the draft and the nearby question stay as they were. Test at 360 × 640 dp: the bar is hit-testable with the sheet open, and the tap lands on SOS |
| 6 | **Live check §6 #11:** `503 INTAKE_UNAVAILABLE` showed the connection text | `ReportMessages.submitFailed` mapped every 503 to `reportSendFailed` | `INTAKE_UNAVAILABLE` → new ARB key `reportIntakeUnavailable` (EN + AR, appended): "Reporting is temporarily unavailable. Please try again in a few minutes; your report will not be sent twice." Network errors and other 503s keep the connection text. Both are tested |
| 7 | **Live check §6 #9:** "Try again" was enabled during "Please wait N s" | The review screen showed `Retry-After` but did not gate the button | `ReportFlowState.retryWaitSeconds`: after a retryable failure with `Retry-After`, Submit / "Try again" is disabled and "Please wait N s" shows. The wait uses the injected `reportSubmitSleepProvider` (a generation counter stops an old wait from ending a newer one), and `submit()` refuses during the wait. The wait survives moving between steps. Test: the button is disabled and a tap sends nothing; after the wait it enables and succeeds with the same `Idempotency-Key` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Two sources disagree on the 503 back-off.** The task says 2 s, 4 s, 8 s. CLAUDE.md §7.1 and the P3-01 note say to honour `Retry-After`, and the real `503 INTAKE_UNAVAILABLE` sends `Retry-After: 5`. I wait `max(back-off step, Retry-After)`, capped at 30 s. | Against the real server the waits are 5 s, 5 s, 8 s. Without the header they are exactly 2 s, 4 s, 8 s (both are tested) | Architect to confirm (§9) |
| 2 | **The mock-location message was new text.** There was no ARB key for it, only the P1-05 note "Turn off mock location". | Added `reportMockLocation` ("Turn off mock location to use your position. You can still move the map yourself.") | Reuse it for the crew completion photo (P5-03) |
| 3 | **The `REPORT_FAILED` push carries no receipt or ticket id.** So any `REPORT_*` push re-polls the open receipt. | One extra `GET /receipts/{id}` per unrelated push while the screen is open | None needed |
| 4 | **The "storage 403 → refetch once" rule on ticket detail fires on any image error.** `Image.network` does not expose the HTTP status. | At most one extra `GET /tickets/{id}` per screen visit | None needed |
| 5 | **The receipt poll timeout is tested only on the poller.** The 2-minute timeout and the 2 s / 5 s schedule are tested with a fake clock on `ReceiptPoller`. The screen uses a real `Stopwatch`. | None at runtime | — |
| 6 | **Offline queueing is out of scope.** With no network the app shows the error and "Try again". | As specified | — |
| 7 | **AC8's "Upvoted" chip cannot come from Sara alone (sources disagree).** AC6 has Sara upvote her own report. Architecture §17 says a reporter merging into their own ticket adds no `UPVOTE` subscriber row, so `source` stays `REPORTER`. | AC8 needs a second VERIFIED citizen (§4b setup); seeded Ali is UNVERIFIED | Architect: add a second VERIFIED demo citizen to `infra/seed`, or reword AC8 |
| 8 | **A push tapped while the app is killed may land on `/home`.** `app.dart` (outside this task's files) calls `router.go(route)` as soon as the launch notification is read. That may happen during session restore, when the guard sends every path to `/splash` and then to the role's home. This is pre-existing (same for KYC pushes). | The first tap after a cold start may open `/home` instead of the ticket; background taps are fine | Live check AC8c. If confirmed, a later task holds the launch route until the session is restored |
| 9 | ✅ **Fixed (§5 #7).** **"Wait N s" has no countdown — found in live check, fix by David.** After a failed submit with `Retry-After`, the review screen shows "Please wait N s before trying again", but "Try again" is enabled at once. The automatic retries do wait. Confirmed live in AC7a ("Please wait 5 s" with Try again enabled, `P3-03-live-ac7a-retry.png`) | A citizen can tap early. The server then answers 429/503 again, and the same key keeps it safe | David: disable the button for `retryAfter` seconds |
| 10 | ✅ **Fixed (§5 #5).** **The nearby sheet hides the SOS bar — found in live check, fix by David.** The "Same issue reported nearby" bottom sheet is modal and covers `CpSosBar` while open (`P3-03-live-ac6-nearby-sheet.png`); the bar comes back when the sheet is dismissed | R7 / D6-3 say SOS stays reachable from every step | David: keep the SOS bar visible above the sheet (or put the SOS action on the sheet) |
| 11 | ✅ **Fixed (§5 #6).** **`503 INTAKE_UNAVAILABLE` shows generic text — found in live check, fix by David.** The review screen says "Your report could not be sent. Check your connection and try again…", not the problem's title "Reporting is temporarily unavailable" (`P3-03-live-ac7a-retry.png`) | Misleading when the network is fine and the service is down (CLAUDE.md §7.1: show the problem `title`/`detail`) | David: show the problem `title`/`detail` for 503 problem responses, keep the connection text for real network errors |

## 7. Manual human steps needed
- [ ] Shahd or Moaz runs §4b on a laptop with enough RAM: `docker compose up -d --build && SMOKE_STRICT=1 make smoke`, `make android-ports`, `flutter run --dart-define-from-file=env/local.json`. Then David adds the results and screenshots in one commit, `docs(mobile): add P3-03 live check [P3-03]`.
- [ ] Live check setup (§4b):
  - set the emulator location to Tahrir;
  - have a second VERIFIED citizen ready for the "Upvoted" chip.
- [ ] After `git pull`, run `flutter pub get && dart run build_runner build --delete-conflicting-outputs`. This adds `image_picker`; no Android manifest change is needed, because image_picker uses the system photo picker / `GET_CONTENT`.
- [ ] Open the PR, then paste the CI checks into §4 / AC9.

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes match SAD Table 4.4 and architecture §17, and the JSON matches the P3-01 report §10:
  - endpoints: `categories`, `media/upload-urls`, `tickets/nearby`, `POST /tickets`, `receipts/{id}`, `tickets/mine`, `tickets/{id}`;
  - codes: `INTAKE_UNAVAILABLE`, `IDEMPOTENCY_KEY_REUSED`, `MEDIA_KEY_NOT_OWNED`, `KYC_REQUIRED`, `RECEIPT_NOT_FOUND`, `TICKET_NOT_FOUND`, and the 4 `failure_code`s.
  - No new endpoint, field or code.
- [x] Mobile layer check passes (21 domain files). The domain imports only `core/network/problem.dart`, which is pure Dart, as the KYC domain does.
- [x] No secrets or PII in code, logs, fixtures or commits:
  - fixtures use synthetic UUIDs and generated bytes;
  - logs show path templates, codes and counts only.
- [x] OpenAPI is not affected (mobile only).
- [x] Design System tokens only (`no_raw_colors` green); Phosphor icons; status badges use the shared vocabulary.
- [x] No AI attribution in any commit (checked with `git log --format=%B`).
- [x] Commits are authored by `david-atef26`.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| State in architecture §17 / SAD Table 4.9 that a client waits `max(back-off step, Retry-After)` on `503 INTAKE_UNAVAILABLE` | The task's 2/4/8 s and CLAUDE.md §7.1's "honour Retry-After" disagree when the server sends `Retry-After: 5` (§6 #1) | architecture §17, SAD Table 4.9 |
| Optionally add `receipt_id` to the `REPORT_*` push params | Lets the receipt screen ignore pushes for other reports (§6 #3) | architecture §17 push templates, worker `templates.py` |

## 10. Notes for the next task / reviewer (P5-03 / P5-04)
**Report camera (`lib/core/media/report_camera.dart`).** This is a copy of the `KycCamera` rules, without frames: one controller per flow; serialized open/close; the old lens's `dispose()` is awaited; release on `inactive`, reopen on `resumed`; it closes one frame after the last lease is released.

```dart
final camera = ref.read(reportCameraProvider.notifier);
final lease = camera.acquire();                 // CameraFacing.back by default; opens or takes over
final path = await camera.takePicture(lease);   // throws CameraUnavailable if not the newest lease / not open
camera.release(lease);                          // in dispose(): closes after a frame if nobody re-acquired
await camera.retry();                           // "Try again" after ReportCameraStatus.failed
ref.watch(reportCameraProvider)                 // ReportCameraState{status, facing, camera, error(denied), generation}; .readyFor(facing)?.buildPreview()
```
For completion photos (P5-03), use the same provider, or copy it as a crew camera. Keep the photo files out of the gallery (`galleryPickerProvider` is for the initial report only).

**Design System components.**
```dart
CpPhotoCaptureTile({required int index, Uint8List? image, VoidCallback? onTap, VoidCallback? onRemove,
                    bool cameraOnly = false, double? gpsAccuracyM, double dimension = CpPhotoCaptureTile.defaultSize /* 112 */})
// empty = dashed borderStrong + camera icon (onTap); filled = thumbnail + × (onRemove);
// cameraOnly: adds "In-app camera only" + "GPS ± n m" (completion / dispute photos)
CpReceiptTracker({required CpStatus status /* queued|accepted|merged|failed */, required String receiptId})
```

**`FakeCivicApi`** (`test/features/civic_report/civic_fakes.dart`):
- It answers every civic endpoint with the P3-01 §10 JSON, plus MinIO `PUT`s (`storage`).
- Script answers with the lists `categoriesReplies`, `uploadUrlReplies`, `submitReplies`, `receiptReplies`, `nearbyReplies`, `storageReplies`, `mineReplies` and `detailReplies`. For default answers, set `nearbyMatch`, `receiptStatus` and `receiptTicketId`.
- It records `requests`, `submitBodies`, `submitKeys`, `uploadUrlCounts`, `storagePuts`, `mineCursors` and the call counters.
- Helpers: `FakeCivicApi.intakeUnavailable()` (503 + `Retry-After: 5`), `receiptJson`, `mineItem`, `detailJson`.
- `CivicHarness().pump(tester, initial: …, locale: …, size: …)` wires the API, storage, fake camera (`FakeCaptureCamera`), fake GPS (`FakeGeo`/`position()`), compressor, gallery, instant sleeps, the push stream (`h.pushes.add(...)`) and fake maps.
- `h.location` is the top-most route.

**Push routes** (`PushEvent.route`):
- `REPORT_ACCEPTED` / `REPORT_MERGED` (`ticket_id`, UUID-checked) → `/tickets/{ticket_id}`;
- `REPORT_FAILED` → `/tickets`;
- KYC templates → `/onboarding/kyc/status`;
- `PushEvent.isReport` separates civic events from KYC ones.
- P5-04 adds its templates to `PushTemplate` and to the two `switch`es in `PushEvent`; the compiler lists every place that must handle them.

**Other notes.**
- **Routes.** `Routes.receipt(id)` is a top-level route, so the finished flow is not underneath it, and system back goes home. `Routes.ticket(id)` is nested under `/tickets`.
- **Problem codes.** `CivicProblemCodes` holds the civic problem codes and `ReceiptFailureCodes` the receipt codes. `ReportMessages.ticketStatus(wire)` maps all 12 ticket states to `CpStatus`.
