# CityPulse M3 — Human Setup Guide (H-01 → H-05)

> **Repo path:** `docs/m3/M3_Human_Setup_Guide.md` · 29 Nov 2026 · Gate **G0 passed** → this is gate **GH**.
> No AI coding agent is used here; these are the hands-on steps people do. Each task ends with a **✅ Verify** block. Paste exactly those outputs back to the architect. Phase 0 prompts are issued only after all five are verified.

## Order and timing

```
29 Nov  H-01 GitHub (Moaz, ~45 min) ──┬──> H-03 Docs copy via PR (Shahd, ~45 min)
                                      └──> H-05 Skills + MCP via PR (Zeyad, ~45 min, then everyone verifies)
29–30 H-02 Accounts + shared VM (Moaz, ~2 h, in parallel)
1–2 Dec H-02 Zero-cost accounts: Firebase (done) + SMS gateway phone (Moaz, ~30 min)
```

Merge order on `dev`: H-03 first (Moaz approves Shahd's PR), then H-05 (Moaz or Shahd approves). These two PRs are also your **first practice** of the review-and-squash workflow.

---

## H-01 — GitHub repository, branches, rulesets, CODEOWNERS (Moaz)

### Step 0 — Check the plan type (important)

Branch protection and rulesets on a **private** repo need GitHub **Pro/Team**. GitHub Free only protects **public** repos. Choose one:

- **(Recommended) Free Pro via GitHub Student Developer Pack:** education.github.com/pack → apply with university email (approval is often same day). The repo owner (Moaz) needs it.
- Make the repo **public** (fine for a course project; make sure no secrets are ever committed — our `.gitignore` handles that).
  If neither is ready today, continue with every step except the ruleset, and add the ruleset the moment Pro is active.
  **Decision 1 Dec:** repo is public (Student Pack not granted). Rulesets are active.

### Step 1 — Collect GitHub usernames

Each member sends Moaz their **GitHub username** and confirms their **verified email** (github.com → Settings → Emails). Fill the tracker table.

### Step 2 — Collaborators

Repo → **Settings → Collaborators** → _Add people_ → add Shahd, Youstina, Zeyad, David with **Write** access. Each accepts the email invite.

### Step 3 — Initial commit on `main` (repo-hygiene files)

On Moaz's laptop:

```bash
git clone git@github.com:<owner>/CityPulse.git && cd CityPulse
mkdir -p .github
```

Create these files exactly:

**`.gitattributes`**

```
* text=auto
*.sh   text eol=lf
*.bash text eol=lf
Dockerfile text eol=lf
*.conf text eol=lf
*.sql  text eol=lf
*.ps1  text eol=crlf
*.png  binary
*.jpg  binary
*.pdf  binary
*.ttf  binary
*.otf  binary
```

**`.gitignore`**

```
# secrets — never commit
.env
.env.*
!.env.example
infra/secrets/*
!infra/secrets/.gitkeep
!infra/secrets/README.md
**/google-services.json
**/GoogleService-Info.plist
*service-account*.json
*.pem
*.key

# python
__pycache__/
*.py[cod]
.venv/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/

# node / web
node_modules/
dist/
.vite/
coverage/
playwright-report/
test-results/

# flutter / android / ios
frontend/mobile/.dart_tool/
frontend/mobile/build/
frontend/mobile/.flutter-plugins*
frontend/mobile/android/.gradle/
frontend/mobile/android/local.properties
frontend/mobile/ios/Pods/
frontend/mobile/ios/.symlinks/
*.iml

# OS / editors
.DS_Store
Thumbs.db
.idea/
.vscode/*
!.vscode/extensions.json

# load-test output
tests/load/results/
```

**`.editorconfig`**

```
root = true
[*]
charset = utf-8
end_of_line = lf
insert_final_newline = true
indent_style = space
indent_size = 2
trim_trailing_whitespace = true
[*.py]
indent_size = 4
[*.md]
trim_trailing_whitespace = false
[*.ps1]
end_of_line = crlf
```

**`.github/CODEOWNERS`** (replace with real usernames)

```
# Every PR needs approval from Moaz or Shahd (D-M3-1)
* @<moaz-username> @<shahd-username>
```

**`.github/pull_request_template.md`**

```markdown
## Task

- Task ID: P#-## — <title>
- Prompt: `docs/m3/tasks/<TASK_ID>.md`
- Report: `docs/m3/reports/<TASK_ID>_REPORT.md`
- Architect verification: ⬜ pending / ✅ verified (link to chat note)

## What changed (3–6 bullets)

-

## Checks

- [ ] Rebased on latest `origin/dev`
- [ ] All Verification Commands from the prompt pass locally (output in report §4)
- [ ] Only files inside the task's scope fence changed (or listed under "Out-of-scope edits")
- [ ] No secrets / PII / `.env` / `google-services.json` in the diff
- [ ] OpenAPI export updated (if routes changed) · tokens regenerated (if tokens changed)
- [ ] Screenshots / GIF attached for UI changes

## Reviewer (Moaz or Shahd)

- [ ] Report verified by architect · [ ] Diff reviewed · [ ] CI green
```

Commit and push, then create `dev` from `main`:

```bash
git add -A
git commit -m "chore(repo): add repo hygiene files, CODEOWNERS, PR template [H-01]"
git push origin main
git switch -c dev && git push -u origin dev
```

### Step 4 — Merge settings

Repo → **Settings → General → Pull Requests**:

- ✅ Allow merge commits (default message: _Pull request title and description_)
- ✅ Allow squash merging (default message: _Pull request title and description_)
- ⬜ Allow rebase merging (**off**)
- ✅ Always suggest updating pull request branches
- ✅ Automatically delete head branches

Settings → General → **Default branch:** keep `main` (graders land here). Teammates always branch from `dev`.

### Step 5 — Rulesets (Settings → Rules → Rulesets → _New branch ruleset_)

Create **two** rulesets (two, because the allowed merge method differs).

**Ruleset 1 — `protect-dev`**

- Enforcement: **Active** · Bypass list: _empty_
- Target branches: _Include by pattern_ → `dev`
- Rules:
  - ✅ Restrict deletions · ✅ Block force pushes · ✅ Require linear history
  - ✅ Require a pull request before merging → Required approvals **1** · ✅ Dismiss stale approvals when new commits are pushed · ✅ Require review from Code Owners · ✅ Require conversation resolution · Allowed merge methods: **Squash** only
  - ✅ Require status checks to pass → ✅ Require branches to be up to date. _(You can't pick checks until CI has run once. Leave the list empty now; after P0-02/P0-04/P0-05 add `backend`, `web`, `mobile`, `tokens`.)_

**Ruleset 2 — `protect-main`**

- Same as above, target `main`, but: ⬜ Require linear history (**off**), Allowed merge methods: **Merge** only.

Code-owner rule + 2 owners means: Shahd's PRs are approved by Moaz, Moaz's by Shahd, everyone else's by either.

### Step 6 — Actions + labels

- Settings → **Actions → General** → _Allow all actions and reusable workflows_; Workflow permissions: _Read repository contents_ ✅ (default).
- Labels (optional but useful; needs `gh` CLI):

```bash
for p in 0 1 2 3 4 5 6 7; do gh label create "phase-$p" --color 1D4F94; done
for l in backend worker mobile web infra tests docs db; do gh label create "layer:$l" --color C9D0DA; done
gh label create "changes-requested" --color B54708
gh label create "architect-verified" --color 1E7F4F
```

### ✅ Verify H-01 (paste these outputs)

```bash
git ls-remote --heads origin                       # shows main and dev
gh api repos/<owner>/CityPulse/rulesets --jq '.[] | {name, enforcement}'
gh api repos/<owner>/CityPulse/collaborators --jq '.[].login'
gh api repos/<owner>/CityPulse --jq '{private, allow_squash_merge, allow_merge_commit, allow_rebase_merge, delete_branch_on_merge}'
```

**Live test:** a teammate runs `git switch dev && git commit --allow-empty -m "test" && git push origin dev` → it must be **rejected** (protected). Then `git reset --hard origin/dev`.

---

## H-02 — Zero-cost external services (Moaz) — revised 1 Dec 2026

> No Twilio, no Mapbox, no cloud VM, no password manager (ADR-011, ADR-012, ADR-013). Every service below is free and needs **no payment card**.

### Secrets handling rule

One private text file, **`citypulse-secrets.txt`**, kept **outside** the repo folder (e.g., `Documents/CityPulse-private/`). Moaz is the master copy. Share it offline between the 5 members (USB, in person, or a private 1-to-1 message — not a group chat, issue, PR or the repo). If it ever leaks, regenerate the affected item (new Firebase key, new SMS gateway password).

### 2.1 Firebase (done ✅)

1. Project created, Android app `com.group7se2.citypulse`, FCM V1 enabled.
2. **File locations** (create the folders only after P0-01/P0-05 have merged, or create them now — both paths are gitignored):
   | File | Path | Used by |
   |---|---|---|
   | `google-services.json` | `frontend/mobile/android/app/google-services.json` | Flutter Android build (push). The app builds without it; push is then off |
   | `fcm-service-account.json` | `infra/secrets/fcm-service-account.json` | worker, mounted as Docker secret `fcm_service_account` → `/run/secrets/fcm_service_account` |
3. Each member copies both files to the same paths on their laptop. They are never committed.

### 2.2 SMS Gateway for Android (≈ 20 min)

1. Pick **one Android phone** with an Egyptian SIM that has SMS credit or an SMS bundle (Moaz's spare phone is ideal; it must stay charged on demo day).
2. Install **SMS Gateway for Android** (open source, `capcom6/android-sms-gateway`) from its GitHub releases page (or the store listing linked from `docs.sms-gate.app`).
3. Open the app → enable **Cloud server** mode (works from any laptop over the internet) → **Online**. The app shows a **username** and **password**. _(Local server mode also works if laptop and phone share the same Wi-Fi; then the URL is `http://<phone-IP>:8080`.)_
4. Add to `citypulse-secrets.txt`: `SMS_GATEWAY_URL` (cloud: `https://api.sms-gate.app/3rdparty/v1`), `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD`.
5. **Reality test** — send one SMS to Shahd's phone (PowerShell users: run it in Git Bash):

```bash
curl -s -u "$SMS_GATEWAY_USERNAME:$SMS_GATEWAY_PASSWORD" \
  -H "Content-Type: application/json" \
  -d '{"textMessage":{"text":"CityPulse test 1234"},"phoneNumbers":["+2010XXXXXXXX"]}' \
  "$SMS_GATEWAY_URL/messages"
```

Expect a JSON reply with an `id` and state `Pending`/`Sent`, and the SMS on Shahd's phone within a minute. _(If the endpoint path differs in the current app version, use the one in the app's API docs and tell the architect.)_

### 2.3 Maps and geocoding — nothing to create

- Tiles: `https://tiles.openfreemap.org/styles/liberty` (no key).
- Reverse geocoding: public Nominatim. Only a contact email is needed for the `User-Agent` → put the team email in `citypulse-secrets.txt` as `NOMINATIM_CONTACT_EMAIL` (not secret, but keeps it out of the repo).

### 2.4 FR-13 voice — nothing to create

In-app WebRTC (ADR-011). Public STUN, no account. Test it in Phase 4.

### 2.5 Cloud VM — dropped

No VM, no SSH keys, no deploy key (ADR-013). The demo runs on Moaz's laptop (`compose.demo.yaml`); Shahd rehearses it on hers as backup.

### 2.6 Minimal secrets inventory (`citypulse-secrets.txt`)

| Item                                                              | Used by                                 | Needed by                                   | Required?     |
| ----------------------------------------------------------------- | --------------------------------------- | ------------------------------------------- | ------------- |
| `google-services.json` (file)                                     | mobile build (push)                     | All                                         | For push only |
| `fcm-service-account.json` (file)                                 | worker (`PUSH_PROVIDER=fcm`)            | All (local push tests); Moaz on demo laptop | For push only |
| `SMS_GATEWAY_URL`, `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD` | worker (`SMS_PROVIDER=android_gateway`) | Moaz (demo), Youstina (P2-03 manual test)   | Demo only     |
| `NOMINATIM_CONTACT_EMAIL`                                         | identity (`User-Agent`)                 | All                                         | Recommended   |
| JWT keys, AES/HMAC keys, DB + Redis + MinIO passwords             | generated per laptop by `make keys`     | not shared                                  | Auto          |
| _(optional)_ GitHub Actions secret `GOOGLE_SERVICES_JSON_B64`     | mobile CI push build                    | Moaz sets it                                | Optional      |

Public config (not secrets): `MAP_STYLE_URL`, `WEBRTC_ICE_SERVERS` (STUN).

### ✅ Verify H-02 (paste; mask secrets)

```bash
# 1. gitignore protects both Firebase files and the secrets txt (run in the repo root)
git check-ignore -v frontend/mobile/android/app/google-services.json infra/secrets/fcm-service-account.json citypulse-secrets.txt
#    → every path must print the .gitignore rule that matches it
# 2. SMS gateway reality test: the JSON reply (id + state) + "received on Shahd's phone: yes/no"
# 3. Firebase: project ID + Android package name (no keys)
```

---

## H-03 — Copy project docs into the repo (Shahd)

### Step 1 — Branch

```bash
git clone git@github.com:<owner>/CityPulse.git && cd CityPulse   # if not cloned yet
git switch dev && git pull
git switch -c docs/H-03-project-docs
mkdir -p docs/project docs/design docs/adr docs/api docs/m3/tasks docs/m3/reports docs/m3/qa docs/templates docs/diagrams docs/reference frontend/design-tokens infra/scripts .cursor/rules
```

### Step 2 — Put every file in place

| Source                                                                        | Repo path                                              |
| ----------------------------------------------------------------------------- | ------------------------------------------------------ |
| Project Knowledge `architecture.md` (**after applying `G0_Sync_Patch` §A**)   | `docs/project/architecture.md`                         |
| Project Knowledge `progress.md` (**after applying `G0_Sync_Patch` §B**)       | `docs/project/progress.md`                             |
| Project Knowledge `project_overview.md`, `milestones_requirements.md`         | `docs/project/`                                        |
| 7 refined SAD files (see Step 3)                                              | `docs/project/SAD.md`                                  |
| M2 diagram sources (`*.mmd`, `*.puml`) + rendered PNGs from your M2 work      | `docs/diagrams/` (PNGs in `docs/diagrams/png/`)        |
| `CityPulse-Context-(C4level1)-Diagram.drawio.xml`                             | `docs/reference/`                                      |
| Chat files: `CLAUDE.md`                                                       | repo root, **and** a copy named `AGENTS.md`            |
| `M3_Kickoff_Plan.md`, `progress_implementation.md`, `M3_Human_Setup_Guide.md` | `docs/m3/`                                             |
| `TASK_PROMPT_TEMPLATE.md`, `AGENT_REPORT_TEMPLATE.md`                         | `docs/templates/`                                      |
| `DESIGN_SYSTEM.md`                                                            | `docs/design/`                                         |
| `ADR-010-fr13-twilio-conference-bridge.md`                                    | `docs/adr/`                                            |
| `design-tokens.json`, `build_tokens.py`                                       | `frontend/design-tokens/`                              |
| `tokens.css`                                                                  | `frontend/web/src/shared/design-system/tokens.css`     |
| `tokens.g.dart`                                                               | `frontend/mobile/lib/core/design_system/tokens.g.dart` |
| `check_env.sh`, `check_env.ps1`                                               | `infra/scripts/`                                       |
| M1 PDF, M2 PDF                                                                | keep in `docs/Milestones/`                             |

Create **`.cursor/rules/00-citypulse.mdc`**:

```markdown
---
description: CityPulse project rules
alwaysApply: true
---

Read and follow `CLAUDE.md` in the repository root before doing anything. It is the single source of truth for architecture boundaries, versions, API/error contracts, the Design System, testing and git rules. Your task instructions come from `docs/m3/tasks/<TASK_ID>.md`, and you must finish by writing `docs/m3/reports/<TASK_ID>_REPORT.md`.
```

### Step 3 — Build `docs/project/SAD.md` (the M2 final text agents can search)

Download the 7 refined files from the Project (`claude/M2_Refine_Section1_DRAFT.md` … `Section6_7`) into a temp folder, then:

macOS / Linux / Git Bash:

```bash
cd /path/to/downloads
{ echo "# CityPulse — Software Architecture Document (M2 final text, submitted 27 Nov 2026)"; echo;
  for f in M2_Refine_Section1_DRAFT.md M2_Refine_Section2_DRAFT.md M2_Refine_Section3_1_3_3_DRAFT.md \
           M2_Refine_Section3_4_3_6_DRAFT.md M2_Refine_Section4_DRAFT.md M2_Refine_Section5_DRAFT.md \
           M2_Refine_Section6_7_DRAFT.md; do cat "$f"; printf '\n\n---\n\n'; done; } > /path/to/CityPulse/docs/project/SAD.md
```

PowerShell:

```powershell
$files = "M2_Refine_Section1_DRAFT.md","M2_Refine_Section2_DRAFT.md","M2_Refine_Section3_1_3_3_DRAFT.md","M2_Refine_Section3_4_3_6_DRAFT.md","M2_Refine_Section4_DRAFT.md","M2_Refine_Section5_DRAFT.md","M2_Refine_Section6_7_DRAFT.md"
$out = "C:\path\to\CityPulse\docs\project\SAD.md"
"# CityPulse — Software Architecture Document (M2 final text, submitted 27 Nov 2026)`n" | Set-Content $out -Encoding utf8
foreach ($f in $files) { Get-Content $f -Raw -Encoding utf8 | Add-Content $out -Encoding utf8; "`n`n---`n" | Add-Content $out -Encoding utf8 }
```

If the M2 diagram sources were never committed, commit them now — M2 required sources in the repo and M3 graders will look for them.

### Step 4 — Commit, PR, review

```bash
python3 frontend/design-tokens/build_tokens.py --check     # must print nothing and exit 0
git add -A
git commit -m "docs(docs): add project docs, SAD text, M3 plan, templates, design system, tokens [H-03]"
git push -u origin docs/H-03-project-docs
gh pr create --base dev --title "docs(docs): project docs, SAD, M3 kit [H-03]" --body "Human task H-03. No code."
```

Moaz reviews and **squash-merges**.

### ✅ Verify H-03 (paste)

```bash
git switch dev && git pull
git log --oneline -3 --format="%h %an <%ae> %s"          # squash commit authored by Shahd
ls docs/project docs/m3 docs/templates docs/design docs/adr docs/diagrams | head -60
diff -q CLAUDE.md AGENTS.md && echo "AGENTS.md identical"
grep -c "^## " docs/project/SAD.md                        # number of level-2 headings
grep -n "Last synced: 2026-11-29" docs/project/architecture.md
grep -n "ADR-010" docs/project/architecture.md | head
python3 frontend/design-tokens/build_tokens.py --check && echo "tokens up to date"
```

---

## H-04 — Toolchain, Git identity, Docker, Flutter (everyone)

### Step 1 — Install / update

| Tool            | Version target              | Install                                                                                        |
| --------------- | --------------------------- | ---------------------------------------------------------------------------------------------- |
| Git             | 2.4x+                       | git-scm.com (Windows: keep "Checkout as-is, commit Unix-style" or set `core.autocrlf input`)   |
| GitHub CLI `gh` | latest                      | cli.github.com → then `gh auth login`                                                          |
| Docker Desktop  | latest; Compose v2          | docker.com; Windows: **WSL 2 backend**. Settings → Resources: **8 GB RAM, 4 CPUs, 64 GB disk** |
| uv              | latest                      | docs.astral.sh/uv → then `uv python install 3.15 3.14`                                         |
| Node.js         | current **LTS**             | nodejs.org (or `nvm`/`fnm`)                                                                    |
| Flutter         | **3.50 stable** (Dart 3.14) | docs.flutter.dev → follow Kickoff Plan §3 steps 1–9                                            |
| Android Studio  | latest stable               | with SDK Command-line Tools, Platform-Tools, Emulator, a Google Play system image              |
| Editor/agent    | your choice                 | Claude Code CLI, Cursor, or Antigravity (VS Code optional)                                     |

### Step 2 — Git identity (contributions only count if this matches GitHub)

```bash
git config --global user.name  "<Full Name>"
git config --global user.email "<email verified on your GitHub account>"
git config --global pull.rebase true
git config --global init.defaultBranch main
# Windows only:
git config --global core.autocrlf input
```

### Step 3 — Emulator

Do Kickoff Plan **§3 steps 1–9** (create `citypulse_pixel`, run the throwaway `cp_smoke` app, test GPS + camera). Take one screenshot of the counter app on the emulator.

### Step 4 — Moaz only: optional iOS check on the Mac

```bash
xcode-select --install                     # if prompted
sudo xcodebuild -runFirstLaunch
flutter config --enable-swift-package-manager
flutter doctor -v                          # Xcode line must be ✓
open -a Simulator                          # pick an iPhone
cd ~ && flutter create cp_smoke_ios && cd cp_smoke_ios && flutter run -d "iPhone"
```

(No Apple Developer account needed for the simulator.)

### Step 5 — Run the check script and send the output

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File .\check_env.ps1 *> check_env_<name>.txt
```

macOS / Linux / Git Bash:

```bash
bash check_env.sh > check_env_<name>.txt 2>&1
```

(Before H-03 is merged, run the script from wherever you downloaded it; afterwards it's in `infra/scripts/`.)

### ✅ Verify H-04 (each member sends)

1. `check_env_<name>.txt`
2. Screenshot of `cp_smoke` running on the emulator (Moaz: plus the iOS Simulator one, if done)
3. Confirmation: "my `user.email` is verified on GitHub"

---

## H-05 — Agent skills + MCP servers (Zeyad sets up, everyone verifies)

### Step 1 — Branch

```bash
git switch dev && git pull && git switch -c chore/H-05-agent-skills
```

### Step 2 — Discover, then install skills at **project scope** for all three agents

First list what each repo actually contains (names can change), then install:

```bash
npx skills add anthropics/skills --list
npx skills add vercel-labs/agent-skills --list
npx skills add obra/superpowers --list
npx skills add supabase/agent-skills --list

npx skills add anthropics/skills       --skill frontend-design -a claude-code -a cursor -a antigravity -y
npx skills add vercel-labs/agent-skills --skill web-design-guidelines --skill vercel-react-best-practices -a claude-code -a cursor -a antigravity -y
npx skills add obra/superpowers        --skill test-driven-development --skill systematic-debugging --skill verification-before-completion -a claude-code -a cursor -a antigravity -y
npx skills add supabase/agent-skills   --skill supabase-postgres-best-practices -a claude-code -a cursor -a antigravity -y

npx skills find flutter
npx skills find riverpod
# pick ONE Flutter skill that targets Riverpod + go_router + clean architecture (prefer the most-installed); install it the same way
```

Use the exact names the `--list` command shows if they differ from the ones above. **Do not** use `-g` (global) — we want the skills committed so all 5 agents behave the same.

### Step 3 — MCP servers (project scope)

**`.mcp.json`** (Claude Code, repo root):

```json
{
  "mcpServers": {
    "context7": { "type": "http", "url": "https://mcp.context7.com/mcp" },
    "dart": { "command": "dart", "args": ["mcp-server"] },
    "playwright": { "command": "npx", "args": ["@playwright/mcp@latest"] }
  }
}
```

**`.cursor/mcp.json`** (Cursor):

```json
{
  "mcpServers": {
    "context7": { "url": "https://mcp.context7.com/mcp" },
    "dart": { "command": "dart", "args": ["mcp-server"] },
    "playwright": { "command": "npx", "args": ["@playwright/mcp@latest"] }
  }
}
```

**Antigravity:** MCP config is per user, not in the repo. Each Antigravity user adds the same three servers from its MCP settings (use its MCP store entry for Context7 if offered; otherwise edit the raw MCP config with the values above).
No API keys go into these files. (Context7 works without a key; if someone adds a personal key, it goes in their own user config.)

### Step 4 — Claude Code safety settings (committed) — **`.claude/settings.json`**

```json
{
  "permissions": {
    "deny": [
      "Read(./infra/secrets/**)",
      "Read(./.env)",
      "Read(./.env.*)",
      "Read(./**/google-services.json)",
      "Read(./**/*service-account*.json)",
      "Bash(git push origin main:*)",
      "Bash(git push origin dev:*)",
      "Bash(git push --force:*)"
    ]
  }
}
```

### Step 5 — Commit + PR

```bash
npx skills ls
git add -A
git commit -m "chore(docs): add project-scope agent skills, MCP config, Claude settings [H-05]"
git push -u origin chore/H-05-agent-skills
gh pr create --base dev --title "chore: agent skills + MCP [H-05]" --body "Human task H-05."
```

Moaz or Shahd squash-merges.

### ✅ Verify H-05 (Zeyad + every member after pulling `dev`)

```bash
git switch dev && git pull
npx skills ls                              # lists the installed project skills
claude mcp list                            # Claude Code users: context7, dart, playwright → connected
```

Then in **your own** agent, inside the repo, ask: _"use context7 — what is the latest FastAPI release and the latest Flutter stable?"_ It should answer FastAPI **0.163.x** and Flutter **3.50.x**. Cursor users: Settings → MCP shows green dots. Antigravity users: MCP panel shows the three servers. Paste the agent's answer (one line) and the two command outputs.

---

## What to send back to close gate GH

| From            | Send                                                                                            |
| --------------- | ----------------------------------------------------------------------------------------------- |
| Moaz            | H-01 collaborator re-check · H-02 verify (git check-ignore + SMS test) · own docker image check |
| Shahd           | H-03 verify outputs · own `check_env` + screenshot                                              |
| Zeyad           | H-05 verify outputs + chosen Flutter skill name · own `check_env` + screenshot                  |
| Youstina, David | own `check_env` + screenshot + Context7 answer                                                  |
| Everyone        | GitHub username + "email verified ✅"                                                           |

When all of this is in, I check it, mark H-01..H-05 in the tracker, and issue the five Phase 0 prompts (P0-01..P0-05).
