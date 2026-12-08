# Task Prompt Template (CityPulse M3)

> **Repo path:** `docs/templates/TASK_PROMPT_TEMPLATE.md`
> The architect (Claude Project) generates one prompt per task in this exact shape. The member saves it as `docs/m3/tasks/<TASK_ID>.md` and pastes it into their coding agent (Claude Code / Cursor / Antigravity) **from the repo root**.

---

```markdown
# <TASK_ID> — <Short imperative title>

| Field | Value |
|---|---|
| **Task ID** | <P#-##> |
| **Phase** | <Phase # — name> |
| **Assigned member** | <Name> (git identity: <github username>) |
| **Layer(s)** | <backend / worker / mobile / web / infra / tests> |
| **FRs / QAs covered** | <FR-xx, QA 5.x> |
| **Git branch** | `feat/<TASK_ID>-<slug>` — **create new** from `origin/dev` \| **reuse** existing branch `<name>` |
| **Depends on (must be merged in `dev`)** | <TASK_IDs or "none"> |
| **Runs in parallel with** | <TASK_IDs — files you must NOT touch: …> |
| **Recommended agent** | <Claude Code / Cursor / Antigravity> · skills to load: <list> |
| **Time box** | <e.g., 4–6 h> |
| **Live check by** | <member> — D-M3-22: on an 8 GB laptop the agent verifies offline only and another member runs the live stack (+ emulator) check into report §4b |

## 0. Before you start
1. `git fetch origin && git switch -c feat/<TASK_ID>-<slug> origin/dev` (or `git switch <branch> && git rebase origin/dev` if reusing).
2. Read `CLAUDE.md` fully. Then read the referenced docs below.
3. Reply with your plan (≤ 10 bullets) and the list of files you will create/edit **before coding**.

## 1. Referenced project docs / files (read these)
- `CLAUDE.md` §<sections>
- `docs/project/architecture.md` §<sections>
- `docs/project/SAD.md` — <Table/Figure numbers>
- `docs/design/DESIGN_SYSTEM.md` §<sections> (UI tasks)
- Existing code to read first: <paths>

## 2. Context (why this task exists)
<2–5 sentences: the user flow, where it sits in the architecture, what earlier tasks provided.>

## 3. Exact requirements
### 3.1 Files to create / edit (scope fence)
| Path | Action | Purpose |
|---|---|---|
| … | create / edit | … |

### 3.2 Behaviour
- R1 …
- R2 …
(Exact endpoints, request/response fields, states, error `code`s, stream names, keys, UI states — copied from the SAD, not paraphrased.)

### 3.3 Out of scope (do NOT do)
- …

## 4. Acceptance Criteria (each must be checkable)
- [ ] AC1 …
- [ ] AC2 …
- [ ] ACn All Verification Commands pass; report written.

## 5. Verification Commands (run all; paste results in the report)
```bash
# static
…
# tests
…
# mobile (format BEFORE codegen; build_runner 2.17.1 has no --delete-conflicting-outputs flag):
# cd frontend/mobile && flutter pub get && dart format --set-exit-if-changed . && dart run build_runner build && flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh
# runtime / manual check
…
```

## 6. Deliverable: completion report (mandatory)
When finished, create `docs/m3/reports/<TASK_ID>_REPORT.md` using `docs/templates/AGENT_REPORT_TEMPLATE.md`, commit it on the same branch (`docs(<scope>): add <TASK_ID> report [<TASK_ID>]`), rebase on `origin/dev`, rerun verification, and stop. Do not open or merge the PR — the member does that. No AI attribution in any commit (CLAUDE.md §10). After the member opens the PR, the report must be updated with the PR's CI results (all green).
```
