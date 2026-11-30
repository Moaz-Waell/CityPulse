# CityPulse M3 — Human Setup Guide (H-01 → H-05)

> **Repo path:** `docs/m3/M3_Human_Setup_Guide.md` · 29 Nov 2026 · Gate **G0 passed** → this is gate **GH**.
> No AI coding agent is used here; these are the hands-on steps people do. Each task ends with a **✅ Verify** block. Paste exactly those outputs back to the architect. Phase 0 prompts are issued only after all five are verified.

## Order and timing
```
29 Nov  H-01 GitHub (Moaz, ~45 min) ──┬──> H-03 Docs copy via PR (Shahd, ~45 min)
                                      └──> H-05 Skills + MCP via PR (Zeyad, ~45 min, then everyone verifies)
29–30   H-02 Accounts + shared VM (Moaz, ~2 h, in parallel)
29–30   H-04 Toolchain check (everyone, ~1–2 h, can start right now, needs no repo)
```
Merge order on `dev`: H-03 first (Moaz approves Shahd's PR), then H-05 (Moaz or Shahd approves). These two PRs are also your **first practice** of the review-and-squash workflow.

---

## H-01 — GitHub repository, branches, rulesets, CODEOWNERS (Moaz)

### Step 0 — Check the plan type (important)
Branch protection and rulesets on a **private** repo need GitHub **Pro/Team**. GitHub Free only protects **public** repos. Choose one:
- **(Recommended) Free Pro via GitHub Student Developer Pack:** education.github.com/pack → apply with university email (approval is often same day). The repo owner (Moaz) needs it.
- Make the repo **public** (fine for a course project; make sure no secrets are ever committed — our `.gitignore` handles that).
If neither is ready today, continue with every step except the ruleset, and add the ruleset the moment Pro is active.

### Step 1 — Collect GitHub usernames
Each member sends Moaz their **GitHub username** and confirms their **verified email** (github.com → Settings → Emails). Fill the tracker table.

### Step 2 — Collaborators
Repo → **Settings → Collaborators** → *Add people* → add Shahd, Youstina, Zeyad, David with **Write** access. Each accepts the email invite.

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
- ✅ Allow merge commits (default message: *Pull request title and description*)
- ✅ Allow squash merging (default message: *Pull request title and description*)
- ⬜ Allow rebase merging (**off**)
- ✅ Always suggest updating pull request branches
- ✅ Automatically delete head branches

Settings → General → **Default branch:** keep `main` (graders land here). Teammates always branch from `dev`.

### Step 5 — Rulesets (Settings → Rules → Rulesets → *New branch ruleset*)
Create **two** rulesets (two, because the allowed merge method differs).

**Ruleset 1 — `protect-dev`**
- Enforcement: **Active** · Bypass list: *empty*
- Target branches: *Include by pattern* → `dev`
- Rules:
  - ✅ Restrict deletions · ✅ Block force pushes · ✅ Require linear history
  - ✅ Require a pull request before merging → Required approvals **1** · ✅ Dismiss stale approvals when new commits are pushed · ✅ Require review from Code Owners · ✅ Require conversation resolution · Allowed merge methods: **Squash** only
  - ✅ Require status checks to pass → ✅ Require branches to be up to date. *(You can't pick checks until CI has run once. Leave the list empty now; after P0-02/P0-04/P0-05 add `backend`, `web`, `mobile`, `tokens`.)*

**Ruleset 2 — `protect-main`**
- Same as above, target `main`, but: ⬜ Require linear history (**off**), Allowed merge methods: **Merge** only.

Code-owner rule + 2 owners means: Shahd's PRs are approved by Moaz, Moaz's by Shahd, everyone else's by either.

### Step 6 — Actions + labels
- Settings → **Actions → General** → *Allow all actions and reusable workflows*; Workflow permissions: *Read repository contents* ✅ (default).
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

## H-02 — Accounts, secrets and the shared dev VM (Moaz)

### Secrets handling rule
Master copies live in **Moaz's password manager** (e.g., Bitwarden personal vault). To share one, send it with an **expiring, password-protected link** (Bitwarden *Send*, 7-day expiry) and send the password via a different channel. Never paste secrets in WhatsApp groups, issues, PRs, or the repo.

### 2.1 Twilio (≈ 20 min)
1. Sign up at twilio.com/try-twilio with Moaz's email and his **Egyptian mobile number** (+20…). Verify email and phone.
2. Console home → **Get phone number** → accept the trial number. Write it down (`TWILIO_FROM_NUMBER`).
3. **Verified caller IDs** (Phone Numbers → Manage → Verified Caller IDs → *Add a new Caller ID*): add Shahd, Youstina, Zeyad, David. Each reads the code they receive. Moaz's number is already verified → **5/5 used**.
4. **Geo permissions:** Messaging → Settings → *Geo permissions* → enable **Egypt**. Voice → Settings → *Geo permissions* → enable **Egypt** (Africa).
5. Credentials (Admin → Account management → API keys & tokens):
   - Live **Account SID** + **Auth Token** → `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`
   - **Test credentials** (Test Account SID + Test Auth Token) → `TWILIO_TEST_ACCOUNT_SID`, `TWILIO_TEST_AUTH_TOKEN` (used by CI contract tests)
6. **Reality test — this answers open issue O-03 early.** From the console's *Try SMS* page send one SMS to Shahd's phone; from *Try Voice* place one call to Zeyad's phone. Note for each: delivered? sender shown as? call connected? (Uses 1 SMS + ~1 min of the free units.)
> If menu names differ, use the console search box — Twilio renames menus often.

### 2.2 Mapbox (≈ 10 min)
1. Sign up at account.mapbox.com.
2. **Tokens → Create a token** (three tokens, default public scopes, no secret scopes needed):
   - `citypulse-web` — URL restrictions: `http://localhost:5173`, `http://localhost:8080`, and later the VM's `https://…sslip.io` → `VITE_MAPBOX_TOKEN`
   - `citypulse-mobile` — no URL restriction (mobile apps send no referrer) → `MAPBOX_PUBLIC_TOKEN`
   - `citypulse-geocoding-server` — no restriction, **server only**, never shipped in an app → `MAPBOX_GEOCODING_TOKEN`
   *(Correction to Kickoff Plan §1.5: geocoding works with a public token; no `sk.` token needed.)*
3. If Mapbox asks for a payment card and nobody can add one, stop and tell the architect (fallback: OSM tiles + self-limited Nominatim with `GEOCODER_PROVIDER`).

### 2.3 Firebase (≈ 15 min)
1. console.firebase.google.com → **Add project** → name `citypulse-7se2` → turn **off** Google Analytics → Create.
2. **Add app → Android**: package name **`com.group7se2.citypulse`** (exact — P0-05 uses it), nickname "CityPulse Android". Skip SHA-1. Download **`google-services.json`** → vault only.
3. Project settings → **Cloud Messaging**: confirm *Firebase Cloud Messaging API (V1)* = **Enabled**.
4. Project settings → **Service accounts → Generate new private key** → JSON file (`fcm-service-account.json`) → vault only (worker uses it).
5. No iOS app: iOS push needs an APNs key from a **paid** Apple Developer account. The optional iOS check (P7-06) builds and runs without push.

### 2.4 Shared dev VM — Azure for Students (≈ 45 min)
1. azure.microsoft.com/free/students → sign in with the **university email** → activate the student credit.
2. Portal → **Virtual machines → Create**:
   - Image **Ubuntu Server 24.04 LTS** · Size **Standard_B2ms (2 vCPU, 8 GiB)** (resize to 4 vCPU for the final demo/load tests) · Region: any region your subscription allows (closest to Egypt that is offered)
   - Authentication: **SSH public key**, username **`cp`**, use Moaz's key
   - OS disk **64 GB Standard SSD** · Public IP: **Static**
   - Inbound ports: **22, 80, 443**
   - Monitoring → Auto-shutdown: **off** (≈ US$2/day, fine for 11 days) · Cost Management → **budget alert at US$40**
3. SSH in and install Docker:
```bash
ssh cp@<VM_IP>
sudo apt-get update && sudo apt-get -y upgrade
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker cp && exit          # log out/in so the group applies
ssh cp@<VM_IP> 'docker version && docker compose version'
```
4. **Team SSH access** — each member on their laptop:
```bash
ssh-keygen -t ed25519 -C "<name>@citypulse"      # Enter for default path; set a passphrase
cat ~/.ssh/id_ed25519.pub                         # send this PUBLIC key to Moaz
```
   Moaz appends each public key as one line to `/home/cp/.ssh/authorized_keys` on the VM.
5. **Deploy key** (lets the VM pull the repo, read-only):
```bash
ssh cp@<VM_IP>
ssh-keygen -t ed25519 -f ~/.ssh/citypulse_deploy -N ""
cat ~/.ssh/citypulse_deploy.pub        # GitHub repo → Settings → Deploy keys → Add (read-only)
printf 'Host github.com\n  IdentityFile ~/.ssh/citypulse_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
git clone git@github.com:<owner>/CityPulse.git ~/citypulse && cd ~/citypulse && git switch dev
```
6. Hostname for HTTPS later: `https://<VM-IP-with-dashes>.sslip.io` (e.g., `20-55-1-9.sslip.io`) resolves to the VM with no DNS setup.

### 2.5 Secrets inventory (fill and keep in the vault)
| Secret | Used by | Shared with |
|---|---|---|
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | emergency, worker (shared VM + demo only) | Moaz, Shahd (P4-03), Youstina (P2-03) |
| `TWILIO_TEST_ACCOUNT_SID`, `TWILIO_TEST_AUTH_TOKEN` | CI contract tests, local tests | All (GitHub Actions secret later) |
| `MAPBOX_PUBLIC_TOKEN` / `VITE_MAPBOX_TOKEN` | mobile / web | All |
| `MAPBOX_GEOCODING_TOKEN` | identity | All (local dev) |
| `google-services.json` | mobile build | All |
| `fcm-service-account.json` | worker | Moaz, Youstina (P2-03), Shahd |
| VM IP + `cp` SSH access | shared env | All (own keys) |
| JWT/AES/HMAC/DB passwords | generated per machine by `make keys` (P0-01) | not shared |

### ✅ Verify H-02 (paste; **mask secrets** — show only the first 4 characters)
```bash
# Mapbox (each token)
curl -s "https://api.mapbox.com/search/geocode/v6/reverse?longitude=31.2357&latitude=30.0444&access_token=$MAPBOX_GEOCODING_TOKEN" | head -c 300
curl -s -o /dev/null -w "%{http_code}\n" "https://api.mapbox.com/styles/v1/mapbox/light-v11?access_token=$MAPBOX_PUBLIC_TOKEN"   # expect 200
# VM
ssh cp@<VM_IP> 'uname -a; docker version --format "{{.Server.Version}}"; docker compose version; free -h; df -h /'
# every teammate:
ssh cp@<VM_IP> 'echo ok-from-$(whoami)@$(hostname)'
```
Plus in words: Twilio trial number, 5/5 verified caller IDs, geo permissions on, **result of the SMS + call reality test**, Firebase project ID + Android package name, list of vault items created.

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
| Source | Repo path |
|---|---|
| Project Knowledge `architecture.md` (**after applying `G0_Sync_Patch` §A**) | `docs/project/architecture.md` |
| Project Knowledge `progress.md` (**after applying `G0_Sync_Patch` §B**) | `docs/project/progress.md` |
| Project Knowledge `project_overview.md`, `milestones_requirements.md` | `docs/project/` |
| 7 refined SAD files (see Step 3) | `docs/project/SAD.md` |
| M2 diagram sources (`*.mmd`, `*.puml`) + rendered PNGs from your M2 work | `docs/diagrams/` (PNGs in `docs/diagrams/png/`) |
| `CityPulse-Context-(C4level1)-Diagram.drawio.xml` | `docs/reference/` |
| Chat files: `CLAUDE.md` | repo root, **and** a copy named `AGENTS.md` |
| `M3_Kickoff_Plan.md`, `progress_implementation.md`, `M3_Human_Setup_Guide.md` | `docs/m3/` |
| `TASK_PROMPT_TEMPLATE.md`, `AGENT_REPORT_TEMPLATE.md` | `docs/templates/` |
| `DESIGN_SYSTEM.md` | `docs/design/` |
| `ADR-010-fr13-twilio-conference-bridge.md` | `docs/adr/` |
| `design-tokens.json`, `build_tokens.py` | `frontend/design-tokens/` |
| `tokens.css` | `frontend/web/src/shared/design-system/tokens.css` |
| `tokens.g.dart` | `frontend/mobile/lib/core/design_system/tokens.g.dart` |
| `check_env.sh`, `check_env.ps1` | `infra/scripts/` |
| M1 PDF, M2 PDF | keep in `docs/Milestones/` |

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
| Tool | Version target | Install |
|---|---|---|
| Git | 2.4x+ | git-scm.com (Windows: keep "Checkout as-is, commit Unix-style" or set `core.autocrlf input`) |
| GitHub CLI `gh` | latest | cli.github.com → then `gh auth login` |
| Docker Desktop | latest; Compose v2 | docker.com; Windows: **WSL 2 backend**. Settings → Resources: **8 GB RAM, 4 CPUs, 64 GB disk** |
| uv | latest | docs.astral.sh/uv → then `uv python install 3.15 3.14` |
| Node.js | current **LTS** | nodejs.org (or `nvm`/`fnm`) |
| Flutter | **3.50 stable** (Dart 3.14) | docs.flutter.dev → follow Kickoff Plan §3 steps 1–9 |
| Android Studio | latest stable | with SDK Command-line Tools, Platform-Tools, Emulator, a Google Play system image |
| Editor/agent | your choice | Claude Code CLI, Cursor, or Antigravity (VS Code optional) |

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
    "context7":   { "type": "http", "url": "https://mcp.context7.com/mcp" },
    "dart":       { "command": "dart", "args": ["mcp-server"] },
    "playwright": { "command": "npx",  "args": ["@playwright/mcp@latest"] }
  }
}
```
**`.cursor/mcp.json`** (Cursor):
```json
{
  "mcpServers": {
    "context7":   { "url": "https://mcp.context7.com/mcp" },
    "dart":       { "command": "dart", "args": ["mcp-server"] },
    "playwright": { "command": "npx",  "args": ["@playwright/mcp@latest"] }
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
Then in **your own** agent, inside the repo, ask: *"use context7 — what is the latest FastAPI release and the latest Flutter stable?"* It should answer FastAPI **0.163.x** and Flutter **3.50.x**. Cursor users: Settings → MCP shows green dots. Antigravity users: MCP panel shows the three servers. Paste the agent's answer (one line) and the two command outputs.

---

## What to send back to close gate GH
| From | Send |
|---|---|
| Moaz | H-01 verify outputs + push-rejection test result · H-02 verify outputs (masked) + Twilio reality-test result · own `check_env` + screenshots (incl. iOS if done) |
| Shahd | H-03 verify outputs · own `check_env` + screenshot |
| Zeyad | H-05 verify outputs + chosen Flutter skill name · own `check_env` + screenshot |
| Youstina, David | own `check_env` + screenshot + Context7 answer |
| Everyone | GitHub username + "email verified ✅" |

When all of this is in, I check it, mark H-01..H-05 in the tracker, and issue the five Phase 0 prompts (P0-01..P0-05).
