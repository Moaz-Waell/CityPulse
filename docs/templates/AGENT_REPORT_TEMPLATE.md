# Agent Completion Report Template (CityPulse M3)

> **Repo path:** `docs/templates/AGENT_REPORT_TEMPLATE.md`
> Every coding agent writes `docs/m3/reports/<TASK_ID>_REPORT.md` in this shape at the end of its task. The member pastes the file (plus the PR link) back to the architect for verification. Be factual and complete — an honest "not done" is better than a wrong "done".

---

```markdown
# <TASK_ID> — Completion Report

| Field | Value |
|---|---|
| Task | <TASK_ID> — <title> |
| Member | <name> |
| Agent / model | <Claude Code / Cursor / Antigravity> — <model> |
| Branch | `feat/<TASK_ID>-<slug>` @ `<short commit sha>` |
| PR | <link or "not opened yet"> |
| Rebased on `origin/dev` at | <sha> |
| Overall status | ✅ Complete · ⚠️ Complete with open issues · ❌ Blocked |

## 1. Summary (3–6 bullets)
- What was built, in plain words.

## 2. Files created / edited
| Path | Action (created / edited / deleted) | What changed |
|---|---|---|
| … | … | … |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none / … | … |

## 3. Acceptance Criteria check
| AC | Status (✅ / ⚠️ / ❌) | Evidence (test name, command output line, screenshot path) |
|---|---|---|
| AC1 | | |
| AC2 | | |

## 4. Verification commands — real results
```text
<command>
<trimmed output: pass/fail counts, lint result, build result>
```
(Every command from the Task Prompt. If one was skipped, say why.)

**PR CI (mandatory, D-M3-17):** paste the PR's checks after the last push, e.g. `backend ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅` (only the ones that ran). A red or missing check = task not done.

### 4b. Live verification by proxy (D-M3-22, only when the member's laptop cannot run the stack + emulator)
| Step (from the Task Prompt's live checks) | Run by | Result | Evidence (screenshot path / output) |
|---|---|---|---|
| e.g. sign-up with console OTP on the emulator | Shahd | ✅ / ❌ / pending | `docs/m3/reports/assets/<TASK_ID>-live-*.png` |
(Until Shahd has run it, write **"pending — live check by Shahd"**. The PR is not merged while a row is pending.)

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | | | |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | | | |

## 7. Manual human steps needed
- [ ] e.g., add `MAPBOX_SECRET_TOKEN` to `infra/secrets/…`
- [ ] e.g., run `adb reverse tcp:8080 tcp:8080` before testing on device
(Write "None" if none.)

## 8. Contract & architecture checks
- [ ] Endpoints / fields / error codes match SAD Section 4 exactly (list any difference)
- [ ] `uv run lint-imports` (backend) / layer check (mobile) / eslint boundaries (web) pass
- [ ] No secrets or PII in code, logs, fixtures, or commits
- [ ] OpenAPI export updated (`docs/api/…`) if routes changed
- [ ] Design System tokens used (no raw hex / ad-hoc sizes) for UI work
- [ ] No AI attribution in any commit or the PR text (no `Co-Authored-By` AI trailer, no "Generated with …", no session link) — CLAUDE.md §10
- [ ] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs (SAD sections, diagrams, architecture.md) |
|---|---|---|
| none / … | | |

## 10. Notes for the next task / reviewer
- …
```
