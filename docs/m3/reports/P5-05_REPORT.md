# P5-05 — Completion Report

| Field | Value |
|---|---|
| Task | P5-05 — Web console: triage & assignment (`/triage`) and disputes review (`/disputes`) with before/after/dispute photos, decision dialog and the 30 s disputes badge |
| Member | David Atif (`david-atef26`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P5-05-web-triage-disputes` @ `214979d` (last code commit; the report commits follow it) |
| PR | #57 https://github.com/Moaz-Waell/CityPulse/pull/57 (base `dev`, not merged) |
| Rebased on `origin/dev` at | `e248c43` (P5-02 merge, #56). `origin/dev` did not move during the task |
| Overall status | ✅ AC1, AC2, AC6 offline + PR CI; AC3–AC5 ✅ live check by Shahd (2026-12-10, §4b), with one small RTL fix (§5 #7) |

## 1. Summary
- **`/triage` (MANAGER, light):**
  - Radix tabs **New / Triaged / Reopened / Assigned**, kept in the URL as `?tab=`.
  - Category and zone filters. `GET /tickets?status=…&limit=50` with "Load more", refetched every 30 s while the browser tab is visible and after every action.
  - `CpDataTable` columns: ref, category by code, severity, status badge, zone, upvotes, age.
  - A row opens the detail drawer: facts, small map with a marker, photos, history, and the actions its status allows.
- **Dialogs:**
  - **Triage:** severity (defaults to the ticket's own) and a note of up to 500 characters with a counter.
  - **Reject:** reason required, filled danger confirm button.
  - **Assign / Reassign:** crews ordered Suggested → same department → others; inactive crews disabled; the crew of the ACTIVE work order is marked "Current". `409`/`422` show the R3 texts and reload, and `503` uses the §18 wait.
- **`/disputes` (MANAGER):**
  - OPEN / ACCEPTED / REJECTED chips with "Load more".
  - Each card shows ref, category, crew name, the citizen's reason as plain text, age, the Disputed badge, and **`CpBeforeAfter` with 3 panes**: Before, After (crew), Citizen's photo (orange frame).
  - The list refetches once on an image error; after that a failing photo shows "Photo not available". Click opens full size; Esc closes.
- **Decision dialog:** Accept → reopen / Reject → close, each with its plain consequence, reason required.
  - After a decision: a toast, and the list and badge refetch. Accept's toast has a **"Go to Triage"** link to `/triage?tab=reopened`.
  - `DISPUTE_ALREADY_DECIDED` reloads and shows "Another manager already decided this dispute".
- **Badge (R7, D-M3-31):**
  - `ConsoleLayout` shows the open-dispute count on "Disputes", for MANAGER only. It polls `GET /disputes?status=OPEN&limit=100` every 30 s, paused in a hidden tab, capped at `99+`, with `aria-label` "3 open disputes".
  - Each new dispute id after the first load gets one "New dispute on CP-…" toast with a "Review" button, and the open disputes list refetches so the new card appears.
  - A DISPATCHER never sends the request.
- **Shared pieces:** `CpBeforeAfter` (2 or 3 panes), an optional `CpToast` action, the §18 wait helper `shared/api/retryWait.ts` (pure function + countdown hook), and pure entity helpers (actions per status, crew order, current crew, category label by code, age). en and ar keys were appended only.

## 2. Files created / edited
All paths are under `frontend/web/`.

| Path | Action | What changed |
|---|---|---|
| `src/entities/ticket.ts` | edited | `allowedTicketActions` (all 12 statuses), `toSeverity`, `KNOWN_CATEGORY_CODES`, `categoryLabelKey`, `categoryLabel(t, categories, id)`, `ageParts` |
| `src/entities/crew.ts` | edited | `Crew` = generated `CrewOut`; `orderCrewsForTicket(crews, departmentId, zoneId)` → `{crew, group, assignable}` |
| `src/entities/workOrder.ts` | edited | `WorkOrderStatus` = generated enum (`ACTIVE`/`COMPLETED`/`CANCELLED`); `currentCrewId(work_order)` (ACTIVE only) |
| `src/entities/entities.test.ts` | edited | Tests for the helpers above, including `zone_id = null` |
| `src/features/civic-triage/api/{triageApi,queries}.ts` | created | Generated-type API calls (`/tickets`, `/tickets/{id}`, triage, reject, assignments, `/crews`, `/categories`, `/zones`). Infinite queue query (key `scope: 'triage'`), detail, crews cached 60 s, mutations that refresh the ticket and every ticket list |
| `src/features/civic-triage/model/{queue,problems,labels,useQueueParams}.ts` (+ `model.test.ts`) | created | Tab → status, URL params, query builder; problem → meaning (R3); zone and age labels |
| `src/features/civic-triage/ui/{TriageQueue,TriageDrawer,TriageDialog,RejectDialog,AssignDialog,ProblemNotice,useActionProblem}.tsx/.ts` (+ `TriageQueue.test.tsx`) | created | R1–R3 UI |
| `src/features/civic-triage/test/fixtures.ts`, `index.ts` | created / edited | Fixtures shaped like the P5-01/P5-02 JSON; public export `TriageQueue` |
| `src/features/disputes-review/api/{disputesApi,queries}.ts` | created | `GET /disputes`, `POST /disputes/{id}/decision`, crews, categories. List (infinite, `scope: 'list'`), badge poll (`scope: 'badge'`), decision mutation (refreshes `['civic','disputes']` and `['civic','tickets']`) |
| `src/features/disputes-review/model/{badge,problems}.ts` (+ `model.test.ts`) | created | `badgeText` (`99+`), `takeNewDisputes` (first load silent, then once per id), decision problem → meaning |
| `src/features/disputes-review/ui/{DisputesList,DisputeCard,DecisionDialog,DisputesNavBadge}.tsx` (+ `DisputesList.test.tsx`) | created | R5–R7 UI |
| `src/features/disputes-review/test/fixtures.ts`, `index.ts` | created / edited | Fixtures shaped exactly like P5-02 §10; public exports `DisputesList`, `DisputesNavBadge` |
| `src/pages/TriagePage.tsx`, `src/pages/DisputesPage.tsx` (+ tests) | edited / created | Compose the features under the page header |
| `src/app/layouts/ConsoleLayout.tsx` (+ `ConsoleLayout.test.tsx`) | edited / created | `DisputesNavBadge` on the Disputes nav item for MANAGER only (`key={user.id}`) |
| `src/shared/design-system/components/CpBeforeAfter.tsx` (+ test), `index.ts` | created / edited | DS §6 web variant: 2 or 3 panes, time, thumbnails, orange frame from the `DISPUTED_ESCALATED` token, "Photo not available", one refetch, full-size dialog |
| `src/shared/i18n/{en,ar}.json` | edited (insertions only) | `civic.categories.<5 codes>`, `triage.*`, `disputes.*` |
| `src/shared/api/generated/*` | regenerated only | `npm run gen:api`: no diff |
| `src/features/civic-triage/ui/{TriageDrawer,TriageDialog,RejectDialog}.tsx`, `src/features/disputes-review/ui/{DisputeCard,DecisionDialog}.tsx` (+ 1 test each in `TriageQueue.test.tsx`, `DisputesList.test.tsx`) | edited (live check, Shahd) | Fix #7 (§5): `dir="auto"` on free text |
| `docs/m3/reports/P5-05_REPORT.md`, `docs/m3/reports/assets/P5-05-*.png` | created / edited | This report; §4b live results and 8 screenshots (Shahd) |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `src/shared/design-system/components/CpToast.tsx` (+ `CpToast.test.tsx`) | **Approved by David.** R6 ("Go to Triage") and R7 ("Review") need a toast with an action. Added an optional, backward-compatible `action: {label, onClick}` (Radix `Toast.Action`). The toaster sits outside the router, so callers pass a captured `navigate` |
| `src/shared/api/retryWait.ts` (+ `retryWait.test.ts`) | **Approved by David** ("add one small helper with a test under `src/shared/api`"). Shared had no §18 helper (only a private copy in `emergency-live`, which was not touched). Holds `retryWaitSeconds` and the `useRetryCountdown` hook used by both new features |
| `src/shared/i18n/i18n.test.ts` | Not in the scope list. Appended 2 tests that pin the new keys: the 5 category codes in en+ar, and the exact R3/R6 texts. Only new `it` blocks; nothing else changed |
| `src/app/router.test.tsx` | Approved only if needed. **Not needed:** the badge polling did not break it, and the file is unchanged |

`src/features/civic-map/**`, `src/features/emergency-live/**`, `src/shared/api/generated/**`, `backend/**` and `frontend/mobile/**` were not edited. Changing `Crew` / `WorkOrderStatus` broke nothing outside `entities/` (no other file imports them).

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 offline green, no boundaries violation, generated types current, no hand-written response types | ✅ | §4: lint 0 problems (includes `eslint-plugin-boundaries`), typecheck clean, 45 files / 605 tests, build OK, `git diff --stat src/shared/api/generated` empty. Every response/request type is an alias of `components['schemas'][…]` |
| AC2 R9 tests listed | ✅ | §5 below |
| AC3 live triage → assign → reassign → 409 | ✅ | Live check by Shahd, §4b AC3.1–AC3.4 |
| AC4 live badge + 3 photos + Accept/Reject | ✅ | Live check by Shahd, §4b AC4.1–AC4.4 |
| AC5 screenshots | ✅ | 8 files in `docs/m3/reports/assets/P5-05-*` (one in Arabic), §4b |
| AC6 PR CI green, report written | ✅ | PR #57: `web` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4) |

## 4. Verification commands — real results
```text
$ cd frontend/web && npm ci
found 0 vulnerabilities

$ npm run gen:api && git diff --stat src/shared/api/generated
gen:api: wrote src/shared/api/generated/openapi-civic.ts
gen:api: wrote src/shared/api/generated/openapi-emergency.ts
gen:api: wrote src/shared/api/generated/openapi-identity.ts
(no diff)

$ npm run lint
> eslint . --max-warnings 0          (0 problems)

$ npm run typecheck
> tsc -b --noEmit                    (no errors)

$ npm test -- --run
 Test Files  45 passed (45)
      Tests  605 passed (605)

$ npm run build
✓ built in 1.66s   (only the existing >500 kB chunk warning: MapLibre, accepted in §18)
```
Docker / `make smoke` were **not** run (8 GB laptop, D-M3-22).

**PR CI (PR #57, after the last code push `fbfb469`):** `web` ✅ (1m7s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. Run links: web https://github.com/Moaz-Waell/CityPulse/actions/runs/48575976398 · repo checks https://github.com/Moaz-Waell/CityPulse/actions/runs/48575976646

**After fix #7 (Shahd, 2026-12-10)**, in `frontend/web`: `npm run lint` → 0 problems · `npm run typecheck` → clean · `npm test -- --run` → **45 files, 607 tests passed** · `npm run build` → `✓ built` (same MapLibre chunk warning).

### 4b. Live verification by proxy (D-M3-22)
Run as Mona (`+201000000001` / `SEED_USER_PASSWORD`) at `http://localhost:8080`, light theme, after `docker compose up -d --build && make smoke`. For AC4, `CIVIC_AUTO_CLOSE_AFTER_S` must stay at its default (or ≥ 600), so the RESOLVED ticket isn't auto-closed before it is disputed.

| Step | Run by | Result | Evidence |
|---|---|---|---|
| AC3.1 A ticket Sara reported is in **New** → Triage → HIGH + note → toast, ticket moves to **Triaged** | Shahd | ✅ pass. Sara's report CP-5AB67C03 (Roads, Downtown) at the top of **New**, age "0 min". Triage → High + note "Deep pothole on a busy lane" → toast; drawer shows Triaged / High, and the note is in the history; the row left **New** | `assets/P5-05-triage-queue.png` |
| AC3.2 Triaged → Assign crew: "Downtown Roads Crew" (crew 1) is first and marked **Suggested** → Assign → toast "Assigned to Downtown Roads Crew", ticket in **Assigned** | Shahd | ✅ pass. Group "Suggested" holds only Downtown Roads Crew; the other 4 crews are under "Other crews". Toast "Assigned to Downtown Roads Crew"; drawer status Assigned, Current crew = Downtown Roads Crew; the button now reads **Reassign** | `assets/P5-05-assign-suggested.png` |
| AC3.3 Assigned tab → Reassign: crew 1 is "Current" (disabled) → pick crew 5 → toast; Reassign again → back to crew 1 | Shahd | ✅ pass (Reassign from the same open drawer, status Assigned; the Assigned tab itself was not opened). Crew 1 "Suggested · Current", disabled → Downtown Parks Crew → toast "Assigned to Downtown Parks Crew". Reassign again: crew 5 now "Current" (disabled), crew 1 selectable → toast "Assigned to Downtown Roads Crew" | — |
| AC3.4 `409` text. Open the ASSIGNED ticket's drawer and the **Reassign** dialog *first*, pick crew 5, then let Omar press **Start travel** in the crew app (P5-03, or the P5-01 curl), *then* press Reassign → expect "A crew is already working on this ticket" and the drawer refreshes to EN_ROUTE | Shahd | ✅ pass, in this order: Reassign dialog open + crew 5 picked → Omar `POST /work-orders/{id}/status {START_TRAVEL}` (P5-01 API, `200`, `EN_ROUTE`) → Assign. Response `409`; the dialog shows "A crew is already working on this ticket" (`role="alert"`) and the drawer behind it refreshed to "Crew en route" with "No triage action for this status." | `assets/P5-05-reassign-409.png` |
| AC4.1 After a completion (P5-03 app or P5-01 curl) and a dispute by Sara (P5-04 app or P5-02 curl): within 30 s the Disputes badge shows **1** and the toast "New dispute on CP-…" appears; "Review" opens `/disputes` (and if `/disputes` is already open, the card appears without a reload) | Shahd | ✅ pass. Completion and disputes through the API (Omar START_WORK + completion 5 m from the pin; Sara dispute with a new photo). Dispute 1 (15:38:04 UTC) → badge "1", `aria-label` "1 open dispute", toast "New dispute on CP-5AB67C03" by 15:38:17 (13 s). Dispute 2 (15:39:51) → badge 1 + toast "New dispute on CP-0C264E87" at 15:40:13 (22 s); "Review" opened `/disputes` and the card was there. Badge was 0 before each | `assets/P5-05-badge.png` |
| AC4.2 The card shows all 3 photos (Before, After (crew), Citizen's photo with the orange frame); clicking one opens it full size, Esc closes | Shahd | ✅ pass. Ref, category, Disputed badge, "Crew: Downtown Roads Crew", the quoted reason, and 3 panes with times; the citizen's pane has the orange frame. "After (crew)" opened full size in a dialog; Esc closed it | `assets/P5-05-dispute-card.png` |
| AC4.3 Decide → Accept + reason → toast with "Go to Triage" → `/triage?tab=reopened` lists the ticket | Shahd | ✅ pass. The dialog shows both choices with their consequences; Save stays disabled until a reason is typed. Accept → toast "Dispute accepted — CP-5AB67C03 reopened" with "Go to Triage"; the card left Open and the badge cleared at once. `/triage?tab=reopened` → Reopened tab selected, CP-5AB67C03 listed (High). API: ticket `REOPENED` | `assets/P5-05-decision-dialog.png` |
| AC4.4 A second dispute → Reject + reason → ticket CLOSED_BY_MANAGER (REJECTED chip shows the decision); the badge returns to **0** (within 30 s, or at once after the decision) | Shahd | ✅ pass. Second ticket CP-0C264E87 (Sara, ~600 m away; triaged + assigned to crew 1 through the API, then started and completed by Omar) disputed → Reject + reason → toast "Dispute rejected — CP-0C264E87 closed" (no link); badge gone at once. REJECTED chip shows the card with "Manager's decision: …". API: ticket `CLOSED_BY_MANAGER`, history ends `RESOLVED → DISPUTED_ESCALATED → CLOSED_BY_MANAGER` | `assets/P5-05-disputes-rejected.png` |
| AC5 Screenshots in `docs/m3/reports/assets/P5-05-*` (triage queue, assign dialog with Suggested, disputes card with 3 panes, decision dialog, badge; **one in Arabic**). No real names or phone numbers | Shahd | ✅ pass. 8 screenshots, 1440×900, light theme: `triage-queue`, `assign-suggested`, `reassign-409`, `badge`, `dispute-card`, `decision-dialog`, `disputes-rejected`, `disputes-ar` (Arabic, RTL, after fix #7). Only seeded placeholder names (Mona Manager, crew names), no phone numbers, tokens or URLs; photos are synthetic colour cards labelled BEFORE/AFTER/DISPUTE | `assets/P5-05-*` |

**How the live check was run (Shahd, 2026-12-10):** branch at `f1aff37` + fix #7, `docker compose up -d --build` then `make smoke` → `smoke: done` (the first `make smoke` ran while the services were still starting and got `503`s; rerun once all were healthy: every check passed). The console was driven in Chromium (Playwright) as Mona at `http://localhost:8080`, 1440×900, light theme. Sara's reports, Omar's status changes and completions, and Sara's disputes went through the API with a scratch script (same endpoints as the apps: presigned `PUT` of a synthetic JPEG, `POST /tickets` with `Idempotency-Key`, `/work-orders/{id}/status`, `/completion`, `/disputes`). Arabic: no language switch exists yet, so `i18n.changeLanguage('ar')` + `dir="rtl"` was set from the browser, like `setLanguage('ar')`. After fix #7 the gateway was rebuilt (`docker compose up -d --build gateway`) and the Arabic screen re-checked.

**Observations (not bugs, no change):**
- The toasts close after 4 s (DS §6: "4 s, max one at a time"; Radix pauses the timer on hover/focus). Enough for a person; a Playwright test (P7-04) must click "Review" / "Go to Triage" quickly.
- The open ticket drawer does not poll: only the queue does (photo URLs would be re-signed). A drawer left open while the crew moved the ticket showed "Crew en route" after it was already Disputed; closing and reopening it, or any action, refreshes it (an action on a moved ticket gets the `409` path seen in AC3.4). R1's "refetch every 30 s" is read as the queue only.
- The drawer is a modal: the nav (e.g. Disputes) cannot be clicked until it is closed (Esc). As designed (DS overlay rules).

## 5. Problems faced & how they were fixed
**R9 tests by name** (Vitest, mocked `fetch`):

| R9 item | Test (file › name) |
|---|---|
| Queue tabs → query params | `civic-triage/model/model.test.ts` › "tab %s asks for status=%s&limit=50" (4 tabs), "adds category, zone and cursor". `TriageQueue.test.tsx` › "New tab asks for SUBMITTED, 50 per page…", "%s → ?tab=%s and status=%s" (3 tabs), "opens the tab named in the URL", "category and zone filters go to the URL and the request", "\"Load more\" follows next_cursor" |
| Allowed actions per status (all 12) | `entities.test.ts` › "allowed console actions per status" (12 `it.each` rows + "only offers actions whose target state the transition table allows"). `TriageQueue.test.tsx` › "%s shows the actions %j" (5 statuses in the drawer) |
| Triage / reject / assign request bodies | `TriageQueue.test.tsx` › "triage sends the chosen severity and the trimmed note…", "triage without a note sends only the severity", "reject needs a reason and sends it trimmed with a filled danger button", "lists Suggested crews first, inactive disabled, and assigns with crew_id" |
| Suggested-crew ordering | `entities.test.ts` › "puts dept + zone first (Suggested)…", "has no Suggested group for a ticket outside all zones (zone_id = null)", "without a known category every crew is \"other\"", "does not change the input array", "current crew is the crew of an ACTIVE work order only". `TriageQueue.test.tsx` › "on an ASSIGNED ticket reads Reassign and marks the ACTIVE crew Current (disabled)", "on a REOPENED ticket the old (COMPLETED) crew can be picked again" |
| R3 error mappings | `civic-triage/model/model.test.ts` › "409 ACTIVE_WORK_ORDER_EXISTS…", "422 CREW_INACTIVE…", "409 TICKET_INVALID_TRANSITION…", "503 → the §18 wait…". `TriageQueue.test.tsx` › the same three end to end, "any other problem shows its plain-language detail", "a 503 shows \"Wait N s\" (Retry-After) and keeps submit disabled" |
| R6 error mappings | `disputes-review/model/model.test.ts` › "409 DISPUTE_ALREADY_DECIDED…", "409 TICKET_INVALID_TRANSITION and 404 NOT_FOUND reload too", "503 waits…". `DisputesList.test.tsx` › "409 DISPUTE_ALREADY_DECIDED → reload + …", "a 503 keeps the dialog open with \"Wait N s\" on the button" |
| Disputes list: 3 panes, missing photo, one refetch | `DisputesList.test.tsx` › "asks for OPEN disputes, 20 per page, and renders the card with 3 photo panes", "shows the reason as plain text (never HTML) and no presigned URL as text", "a missing dispute photo shows \"Photo not available\"", "refetches the list once on an image error, then shows \"Photo not available\"", "filter chips ask for ACCEPTED / REJECTED…", "\"Load more\" follows next_cursor", "opens a photo full size and Esc closes it". `CpBeforeAfter.test.tsx` (7 tests) |
| Decision flow both ways | `DisputesList.test.tsx` › "Accept sends ACCEPT + trimmed reason, toasts with \"Go to Triage\", refetches list and badge" (also checks the link works after the card unmounts), "Reject sends REJECT and toasts \"closed\" without a link" |
| Badge: count, `99+`, new-dispute toast once per id, no polling for DISPATCHER | `ConsoleLayout.test.tsx` › "MANAGER: polls … every 30 s, paused in a hidden tab", "caps the count at 99+ and says \"1 open dispute\" for one", "shows no badge for 0 open disputes", "toasts \"New dispute on CP-…\" once per new id…; Review opens /disputes", "DISPATCHER: never polls disputes and shows no badge", "the badge poll brings the new card into the open list". `disputes-review/model/model.test.ts` › badge tests (3) |
| Category label fallback | `civic-triage/model/model.test.ts` › "names a seeded category by code, an unknown code by the API name, a missing one by id", "uses Arabic labels in Arabic". `entities.test.ts` › "category labels by code". `i18n.test.ts` › "names the 5 seeded category codes in English and Arabic" |
| Pages render with mocked queries | `TriagePage.test.tsx`, `DisputesPage.test.tsx` |

Test counts in the touched files: entities 46, civic-triage 40, disputes-review 17, ConsoleLayout 6, CpBeforeAfter 7, CpToast 4, retryWait 5, i18n 16, pages 2.

| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `h-48`, `h-64`, `max-h-96`, `w-32` and `ps-7` produced no CSS | `index.css` resets Tailwind spacing to the 4-pt token steps only | Used `aspect-video`, token steps (`h-6 w-20`, `ps-6`) and no height cap on the crew list |
| 2 | Crew order in the dialog differed from the helper | Grouping by fieldset put an inactive crew inside "Suggested" | Inactive crews get their own last section, matching the helper (§9) |
| 3 | A new dispute did not show up in an already open `/disputes` list | The list does not poll (a refetch re-signs every photo URL); only the badge polls | When the badge sees a new id it also refreshes the disputes list queries (`scope: 'list'`). Test confirmed to fail without the fix |
| 4 | `TypeError: target.hasPointerCapture is not a function` in a test | jsdom lacks pointer capture; Radix toast swipe handles pointer events | Toast action buttons are clicked with `element.click()` in tests (as in `CpToast.test.tsx`) |
| 5 | "Wait N s" countdown stalled under fake timers | The effect re-armed `setTimeout` only after each render | `setInterval` while waiting |
| 6 | i18n rewrite reformatted existing lines | `JSON.stringify` of the whole file | Inserted the new blocks as text; the diff is insertions only |
| 7 | **Live check (Shahd):** in Arabic, an English reason showed its full stop at the wrong end (".Still broken, …"), same for the manager's decision text | Free text typed by a person took the page's RTL direction | `dir="auto"` on the citizen's reason, the decision reason (`<bdi>`), the landmark and history notes in the drawer, and the triage / reject / decision text areas (each text keeps its own direction; numbers and dates are unchanged). Tests `TriageQueue.test.tsx` › "free text (landmark, history note) takes its own direction…" and `DisputesList.test.tsx` › "free text (citizen reason, decision reason) takes its own direction…", both failed before the fix. Re-checked live in Arabic |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | Photos show the time only, no "distance from pin" | DS §6 mentions distance; `PhotoOut` has no capture location | If wanted, the architect could add a capture position to `PhotoOut` (a contract change) in a later phase |
| 2 | When several new disputes arrive in one poll, only the newest gets a toast | DS: one toast at a time. Every new id is still counted, and none toasts twice | None needed |
| 3 | The badge counts at most 100 (`limit=100`), shown as `99+` | As specified (§20.6) | — |
| 4 | `pages.triage.empty*` / `pages.disputes.empty*` keys are no longer used | Dead strings only | Remove in the P6 i18n clean-up |
| 5 | Live AC3–AC5 | Done by Shahd on 2026-12-10, all pass (§4b) | — |

## 7. Manual human steps needed
- [x] Shahd: run §4b on the PR branch and commit the screenshots to `docs/m3/reports/assets/P5-05-*` (one in Arabic: switch language in the browser dev tools, `i18next` `setLanguage('ar')`, or the P6 language switch when it exists).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 and architecture §20.3–20.4 (no new field, code or state; only the generated types)
- [x] eslint boundaries pass (pages/app reach features only through `index.ts`; the features never import each other; test-only fixture imports carry the same `eslint-disable` as `CivicMapPage.test.tsx`)
- [x] No secrets or PII. Presigned URLs only ever reach `<img src>`: never text, `title`, `aria-*` or logs (tested). Fixtures use synthetic ids and the seeded crew names
- [x] OpenAPI unchanged (web-only task); `gen:api` gives no diff
- [x] Design-system tokens only: no hex, no arbitrary values (`guard.test.ts` passes), 4-pt steps, overlay layers via `CpDialog`/`CpDrawer` (z-40) and `CpToast` (z-50)
- [x] No AI attribution in any commit (`git log --format=%B origin/dev..HEAD | grep -iE "co-authored|generated with|claude|anthropic"` → empty)
- [x] Commits authored by `david-atef26`

## 9. Proposed design changes / deviations (for the architect)
| Proposal / deviation | Reason | Affected docs |
|---|---|---|
| **PR opened by the agent.** The task file §6 says "Do not open or merge the PR"; David's run instructions say open it (never merge) | David's explicit instruction overrides the task file. Not merged | `docs/m3/tasks/P5-05.md` §6 |
| **Crew order follows R3**: active (dept **and** zone) → dept, other zones → others (same zone first); inactive last, in their own "Inactive" section | §20.7 says "same department, then same zone". The task (R3) is more specific and ranks higher. Approved by David | architecture §20.7 |
| `entities/crew.ts` `Crew.id` was `string`; now the generated `CrewOut` (`id: number`). `WorkOrderStatus` now includes `COMPLETED`/`CANCELLED` | Match the API; no other file used them | — |
| `categoryLabel` lives in `entities/ticket.ts` (takes `t` as a parameter) | Both new features need it, and features may not import each other | — |
| `CpBeforeAfter.onImageError` returns a boolean ("refetch started") | A list of cards refetches **once** for all cards; a later card failure shows "Photo not available" at once | DESIGN_SYSTEM §6 `CpBeforeAfter` (could note it) |
| `TICKET_INVALID_TRANSITION` / `TICKET_NOT_FOUND` (triage) and `DISPUTE_ALREADY_DECIDED` / `TICKET_INVALID_TRANSITION` / `NOT_FOUND` (decision) close the dialog, reload and show a toast. `ACTIVE_WORK_ORDER_EXISTS` (reload) and `CREW_INACTIVE` (crews reloaded) stay inline in the dialog | The first group means the action no longer applies. For the second, the manager can pick another crew | — |
| Disputes cards reuse the `triage.age.*` keys for "Disputed 3 h ago" | Avoid duplicate strings | — |
| No distance on photos (time only); approved by David | `PhotoOut` has no capture position | DESIGN_SYSTEM §6 |
| One toast for several new disputes in one poll (the newest) | DS: one toast at a time | architecture §20.6 |

## 10. Notes for the next task / reviewer (P6-03, P7-04 Playwright)
**`data-testid` selectors**

| Area | Selector | Notes |
|---|---|---|
| Queue tabs | `triage-tabs`, `triage-tab-new`, `triage-tab-triaged`, `triage-tab-reopened`, `triage-tab-assigned` | Radix `aria-selected` on the active tab; URL `?tab=` |
| Queue filters | `triage-filter-category`, `triage-filter-zone` | `<select>`; value = id |
| Queue rows | `triage-open-<ticket uuid>` | The ref button in the row (Tab + Enter opens the drawer) |
| Load more | `triage-load-more`, `disputes-load-more` | Only shown while `next_cursor` is set |
| Drawer | `triage-drawer` | Inside it: `triage-action-triage`, `triage-action-reject`, `triage-action-assign`, `triage-action-reassign` |
| Triage dialog | `triage-dialog`, `triage-severity-LOW`/`MEDIUM`/`HIGH`, `triage-note`, `triage-submit` | |
| Reject dialog | `reject-dialog`, `reject-reason`, `reject-submit` | |
| Assign dialog | `assign-dialog`, `assign-crew-<crew id>` (attribute `data-group` = `suggested`/`department`/`other`), `assign-submit` | "Suggested", "Current" and "Inactive" are text tags inside the crew row |
| Inline problem | `triage-problem`, `disputes-problem` | `role="alert"` |
| Disputes chips | `disputes-filter-OPEN`, `disputes-filter-ACCEPTED`, `disputes-filter-REJECTED` | `aria-pressed` |
| Dispute card | `dispute-card-<dispute uuid>`, `dispute-decide-<dispute uuid>` | |
| Photo panes | `cp-before-after` (`data-panes` = 2/3), `cp-before-after-pane-before`, `-after`, `-dispute` (`data-disputed="true"`) | |
| Decision dialog | `decision-dialog`, `decision-accept`, `decision-reject`, `decision-reason`, `decision-submit` | |
| Nav badge | `nav-disputes-badge` | Accessible name "N open disputes" / "1 open dispute"; MANAGER only |

- Query keys: triage list = `['civic','tickets',{scope:'triage',…}]`; disputes list = `['civic','disputes',{scope:'list',status}]`; badge = `['civic','disputes',{scope:'badge'}]`. Invalidate `['civic','disputes']` to refresh both list and badge.
- Toasts with an action: `toast({ …, action: { label, onClick } })`; capture `navigate` in the caller (the toaster is outside the router).
- §18 wait in any console dialog: `useRetryCountdown()` from `@/shared/api/retryWait` (`start(error)` on `503`, `reset()` on success, `seconds` for "Wait N s").
