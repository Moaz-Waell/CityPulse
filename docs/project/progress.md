# CityPulse — Progress & Change Tracker

**Current Active Phase:** Milestone 4 — **ATAM evaluation + evolution scenario APPROVED 2026-12-16** (`docs/Milestones/` M4 PDF). M3 approved 2026-12-16 (tags `m3-phase-7`, `m3-submission`)  
**Next Stage:** Release `dev` → `main` + tag `m4-submission` · Final presentation  
**Deadlines:** Milestone 2: Nov 27, 2026 (submitted) | Milestones 3 & 4: originally Dec 9, 2026 — M3 and M4 both approved 2026-12-16  
**Cover page:** Group 7SE2 · TA: **Eng. Mohamad Israfil** · Dr. Nada Mahmoud
**M3 task tracker:** `docs/m3/progress_implementation.md` (Project copy: `claude/progress_implementation.md`)

## Working Rules (agreed 2026-11-24)

- **Humanizer per section:** each section is humanized and output as PDF-ready text (Markdown + Word) as soon as the team approves it, not at the end.
- **Refinement pass style (agreed 2026-11-25):** table cells are short phrases, not sentences (aim for 1–2 lines per row); narrative paragraphs become short bullets; every ID, metric, state, error code and DB/table name is kept; humanized; one section per approval. Shorthand allowed: "FR-06, 07", "Final", "Dispatcher" with a note.
- **Diagram tooling (changed 2026-11-24, updated 2026-11-25):** **Mermaid `.mmd` for C4 L1/L2/L3 and the Deployment diagram** (flowchart TB + classDef + subgraphs + in-diagram legend; deployment adds UML stereotypes in labels); **PlantUML `.puml` for State, Sequence and ERD**. Structurizr DSL dropped; `deployment.puml` retired.
- **Diagram layout-quality rule:** explicit arrow directions, short labels, wide spacing, side end-nodes, no notes attached to elements, legend clear of arrows; every Mermaid diagram is rendered with `mmdc` and crossing-checked before delivery (L3: geometric check of SVG paths, label boxes and edge-through-node); see `architecture.md` §5. PlantUML diagrams that Claude cannot render in its workspace are flagged and render-checked by the team.
- **Mermaid C4 tip (2026-11-24):** do **not** put `direction` inside a subgraph that has links to outside nodes — Mermaid then clips those edges at the boundary. Keep `direction` only in the Legend subgraph.
- **Section 3 order in the PDF = Dr. Nada's rubric order (agreed 2026-11-24):** 3.1 Context · 3.2 Container · 3.3 Component (L3) · 3.4 Dynamic · 3.5 Deployment · 3.6 Data View. _Work order differs:_ Data View (3.6) was designed first so table names and ownership were fixed before L3 and Interfaces.
- **Repo layout:** M2 sources in `docs/diagrams/`; M1 draw.io L1 archived in `docs/reference/`; M3 generated OpenAPI files in `docs/api/`.
- **PDF change log:** only real architectural/requirement changes; internal cleanups (naming, tooling, modelling fixes) are fixed silently.
- **Tech versions:** latest stable, verified and pinned in `architecture.md` §2.1.

## Figure & Table Numbering (SAD) — FINAL 2026-11-25 (Sections 1–2 renumbered in refinement pass)

- **Figures (1–15, one sequence):** 1 Civic ticket lifecycle · 2 Emergency lifecycle (§1.4) · 3 C4 L1 · 4 C4 L2 · 5–7 C4 L3 Civic/Emergency/Identity · 8–11 sequences (SOS, civic report, e-KYC, repair loop) · 12 Deployment · 13–15 ERDs (identity, civic, emergency)
- **Tables, Section 1 (renumbered 2026-11-25):** 1.1 ASR recap · 1.2 Changes since M1 · 1.3 Civic ticket states · 1.4 Emergency SOS states
- **Tables, Section 2 (captioned 2026-11-25):** 2.1 Candidate styles · 2.2 Styles vs. ASRs · 2.3 Containers · 2.4 Patterns and tactics
- **Tables, Sections 3–7:** sequential per section: 3.1–3.3 (L1/L2) · 3.4–3.6 (L3) · 3.7–3.8 (dynamic) · 3.9–3.12 (deployment) · **3.13–3.19 (Data View, former D1–D7)** · 4.1–4.12 · ADRs by ADR number · 6.1–6.3 · 7.1–7.3
- **Cross-references updated:** Table 3.4 State Machine row → "Table 1.3"; Table 3.5 State Machine row → "Table 1.4"; Table 3.6 Geocoding Client → "Table 2.4 row 13"
- Full list with titles: `claude/M2_Final_Assembly.md` (updated 2026-11-25; matches the refined text)

---

## Milestone 1: Proposal & Architectural Requirements — [COMPLETED]

- [x] Project Idea Approval Checklist (4 Roles, 3 Competing QA Pairs, Integrations, Deployable Parts, 5-Person Scope)
- [x] Section 1: System Overview & Why It Is Architecturally Interesting
- [x] Section 2: Stakeholders & Concerns (6 Stakeholders)
- [x] Section 3: System Context Diagram (C4 Level 1 Draw.io + Mermaid)
- [x] Section 4: 14 Functional Requirements (MoSCoW + M3 Scope marked)
- [x] Section 5: 5 Quality Attribute Scenarios (6-part form)
- [x] Section 6: 5 Architectural Constraints
- [x] Section 7: 4 ASRs & Prioritization Matrix
- [x] Final PDF (`CityPulse_M1_Final.pdf`) Submitted & Defense Study Guide Completed

---

## Milestone 2: Software Architecture Document (SAD) — [COMPLETED — 100% REFINED & FINAL, 2026-11-25]

> PDF text source = the 7 `claude/M2_Refine_*` files; front/back matter + submission checklist = `claude/M2_Final_Assembly.md` (Part 5). Due 27 Nov 2026.

- [x] **1. Updated Requirements Summary:** FINAL, humanized, **placed in M2 document** (ASR-01..05, change log C-01..C-09, Table 1.4 civic states, **Table 1.5 emergency states** added by team). **Refined 2026-11-25:** tables now 1.1–1.4; C-09 (prototype scope, all 14 FRs) restored in the refined Section 1
- [x] **2. Architectural Styles & Patterns:** FINAL, humanized, **placed in M2 document**. **Refined 2026-11-25:** tables 2.1–2.4
- [x] **State Machine Diagrams (PlantUML v2):** Figure 1 `state-ticket-lifecycle.puml`, Figure 2 `state-emergency-lifecycle.puml`
- [x] **3. Architectural Views (rubric order; Mermaid `.mmd` for C4 + Deployment · PlantUML for State/Sequence/ERD · Legend + Element Catalog prose each):**
  - [x] **3.1 C4 Level 1: System Context** — `c4-level1-context.mmd` (Figure 3, 0 crossings) + Table 3.1 — FINAL, humanized, **render-verified and placed in M2 document**
  - [x] **3.2 C4 Level 2: Containers** — `c4-level2-container.mmd` (Figure 4, 12 containers) + Tables 3.2, 3.3 — FINAL, humanized, **render-verified and placed in M2 document**
    - [x] Team edit: in 3.2, change "the deployment view in Section 3.6" → "**Section 3.5**" — **done in refinement draft 2026-11-25**
  - [x] **3.3 C4 Level 3: Component views** — **FINAL, humanized 2026-11-24** (`claude/M2_Section3_3_FINAL.md` + Word): Figures 5–7 (`c4-level3-civic.mmd` 1 explained crossing, `c4-level3-emergency.mmd` 0, `c4-level3-identity.mmd` 0), Tables 3.4–3.6. D5-1..D5-5 approved. **Re-issued 2026-11-24 with D6-5/D6-6/D6-9 wording (Table 3.4 Intake row; Table 3.5 Auth Guard and Feed Hub rows).** Team: place in M2 document.
  - [x] **3.4 Dynamic views** — **FINAL, humanized 2026-11-25** (`claude/M2_Section3_4_FINAL.md` + Word); team render check passed; D7-1..D7-5 approved; Tables 3.7/3.8 now have all 6 M1 scenario parts. **Figure 8 title changed to "(QA 5.1)"** because the M1 environment for 5.1 is "normal server operation"; Figure 9 (QA 5.2, "high system load") is the rubric's peak-load scenario. Team: re-render Figure 8 and place the section.
    - [x] #1 Figure 8 `seq-sos-live-tracking.puml` — SOS + live tracking + signal-lost + acknowledge + FR-13 call + close + archive (QA 5.1, Table 3.7)
    - [x] #2 Figure 9 `seq-civic-report-dedup.puml` — presigned upload, nearby check, queued submit (idempotency + body hash), worker recheck with advisory lock, dlq branch (QA 5.2, Table 3.8)
    - [x] #3 Figure 10 `seq-ekyc-onboarding.puml` — OTP by phone + XDEL, address with geocoding fallback, ID/selfie upload, background verification + HMAC duplicate check, token refresh
    - [x] #4 Figure 11 `seq-repair-feedback-loop.puml` — assignment, travel, completion proof (50 m, 10 min), confirm/dispute/manager decision, 72 h auto-close
  - [x] **3.5 Deployment View** — **FINAL, humanized 2026-11-25** (`claude/M2_Section3_5_FINAL.md` + Word): **Figure 12 now Mermaid `deployment.mmd`** (converted 2026-11-25 at team request, same nodes/stereotypes/networks/ports/legend; mmdc render-check 0 crossings; source reference and notation paragraph updated), Tables 3.9–3.12. D8-1..D8-8 approved. Team: place in M2 document with the new PNG.
  - [x] **3.6 Data View** — **FINAL, humanized** (`claude/M2_Section3_6_FINAL.md` + Word): ERDs Figures D1–D3, Tables D1–D7. D5-2 applied (Tables D4/D6). **ERD render check DONE 2026-11-24 (team: all 3 clean).** **D6 batch applied 2026-11-24:** D6-3 (Table D5 `emergencies` row; Table D6 `emergency:alert`), D6-6 (Table D6 `civic.intake`), D6-7 (new Table D6 dlq row + 2 sentences), D6-8 (Table D6 `notify.outbound`), D6-10 (Table D6 `civic:idem`, `emergency:idem`). **Team: patch the M2 document + add one line to `data-erd-emergency.puml` and re-render.** **Final numbering + D9-4 applied 2026-11-25:** Tables D1–D7 → 3.13–3.19, Figures D1–D3 → 13–15; Table 3.19 `kyc-private` retention → "Deleted 30 days after the account is deleted". **D8-5 applied 2026-11-25:** Table D2 `citypulse_db.emergency` row → "`emergency_archive` login"; one sentence added after "A bug in the civic consumer cannot write to `identity_db`."
- [x] **4. Interfaces** — **FINAL, humanized 2026-11-24** (`claude/M2_Section4_FINAL.md` + Word); D6-1..D6-10 approved; D7-3 applied (no `*_UPLOAD_MISSING` HTTP errors). Team: place in M2 document. Content: conventions + Gateway limits (Tables 4.1–4.2), Identity/Civic/Emergency endpoint tables (4.3–4.5, one tag per L3 controller, all FR-01..FR-14), WebSocket frames (4.6–4.7), Redis Stream envelope + message types (4.8, archive snapshot incl. `reporter_phone`), RFC 9457 error model (4.9–4.11), external interfaces (4.12), OpenAPI 3.1 excerpt (civic intake). **Verified 2026-11-25 (14:00): Table 4.4 contains the three FR-14 rows `GET /analytics/heatmap`, `GET /analytics/response-times`, `GET /analytics/crew-ratings` in the refined Section 4, `M2_Section4_FINAL.md` and the uploaded SAD; matches Table 6.3.**
- [x] **5–7. ADRs, Traceability, Risks** — **FINAL, humanized 2026-11-25** (`claude/M2_Sections_5_6_7_FINAL.md` + Word). D9-1..D9-4 approved and applied: nine ADRs (deployment under ADR-001/007); Table 6.1 states the 401/403 reading of M1's "403"; deciders = Group 7SE2 named in §5 intro; November 2026 dates; KYC images deleted 30 days after account deletion (ADR-004, Table 3.19); O-04/O-05 closed (Open issues O-01..O-03). Team: place in M2 document.
  - [x] 5. ADR-001..ADR-009 (Appendix A template)
  - [x] 6. Tables 6.1 (QA → elements/tactics/ADRs/M3 test), 6.2 (ASRs), 6.3 (FR-01..14)
  - [x] 7. Tables 7.1 (R-01..R-12), 7.2 (A-01..A-05), 7.3 (O-01..O-03)
- [x] **Final assembly package** — delivered 2026-11-25 (`claude/M2_Final_Assembly.md` + Word): cover page, contribution table (suggested split — **team must confirm**), list of figures/tables, find/replace list, IEEE references [1]–[14], pre-submission checklist. **Re-issued 2026-11-25 after refinement:** list of figures 1–15 and 45 numbered tables (1.1–1.4, 2.1–2.4, 3.1–3.19, 4.1–4.12, 6.1–6.3, 7.1–7.3) + 9 ADR tables matched to the refined text; references now [1]–[15] ([15] PlantUML added), every reference cited at least once in the text (citation-location table in Part 4); Part 5 submission checklist (PDF build, diagrams, GitHub, hand-in).
- [x] **Apply in M2 document:** Section 2.5 row 13 "Where it is used" correction — **done by team 2026-11-24**.

### Refinement & summarization pass (started 2026-11-25)

Goal: cut wording ~40–50% so tables fit cleanly on Word pages; zero meaning lost; humanized; one section per approval.

- [x] **Section 1** — approved 2026-11-25 (`claude/M2_Refine_Section1_DRAFT.md`): 1.1 + 1.4 prose → bullets; 1.2 now a level-2 heading; tables renumbered 1.1–1.4
- [x] **Section 2** — approved 2026-11-25 (`claude/M2_Refine_Section2_DRAFT.md`): tables captioned 2.1–2.4; Table 2.3 fixes: buckets `kyc-private` + `media`; Twilio SMS OTP + voice calls; gateway paths `/api/identity`, `/api/civic`, `/api/emergency`, `/ws/emergency`; presigned URLs listed under Identity (KYC scans) and Emergency (panic audio)
- [x] **Sections 3.1–3.3** — approved 2026-11-25 (`claude/M2_Refine_Section3_1_3_3_DRAFT.md`): cross-refs → Table 1.3 / 1.4 / Table 2.4 row 13; "Section 3.6" → "Section 3.5"; restored approved content missing from the uploaded SAD (Section 3 tooling intro, Figure 3–7 captions + source paths, 3.1 closing note, 3.2 notation notes + storage-sharing note, **Table 3.3**, 3 "easy-to-miss" notes, L3 Requirements columns, import-linter + worker-reuse notes, Figure 5 crossing note, SOS-path note, Crypto Vault note, D7-4 wording in Live Tracking row)
- [x] **Sections 3.4–3.6** — approved 2026-11-25 (`claude/M2_Refine_Section3_4_3_6_DRAFT.md`): Tables D1–D7 → 3.13–3.19; Tables 3.7/3.8 keep all 6 scenario parts; 3.5 now a level-2 heading. Rebuilt from the approved FINAL files because the uploaded SAD had an older 3.6 (missing D5-2 60 s cache, D8-5 `emergency_archive` login, D9-4 retention, Lifetime column, 3.6.8, and a leftover "… (rest unchanged)" placeholder in the `emergencies` row) and had lost the step walkthroughs, captions and notes in 3.4/3.5
- [x] **Section 4** — approved 2026-11-25 (`claude/M2_Refine_Section4_DRAFT.md`): all paths, roles, error codes, WebSocket frames, stream contracts, RFC 9457 model kept. Restored approved content missing from the uploaded SAD: **FR column** in Tables 4.3–4.5, 4.5 auth-frame note, console `seq` rule, 4.6 delivery/DLQ note + snapshot note + example entry, validation/no-leak error note, Table 4.11 lead-in, and **all of 4.9 OpenAPI excerpt** (verbatim)
- [x] **Section 5** — approved 2026-11-25 (`claude/M2_Refine_Section5_DRAFT.md`): ADR-001..009 tightened; every alternative (with pros/cons), decision detail, risk link (R-01..R-08) and refinement date kept; restored the §5 intro + named deciders (D9-3) missing from the uploaded SAD
- [x] **Sections 6–7** — approved 2026-11-25 (`claude/M2_Refine_Section6_7_DRAFT.md`): Tables 6.1–6.3 and 7.1–7.3 tightened; all 5 scenarios, 5 ASRs, 14 FRs, R-01..R-12, A-01..A-05, O-01..O-03 kept, incl. the 401/403 reading (D9-2); restored §6 and §7 intro notes missing from the uploaded SAD
- [x] Update `claude/M2_Final_Assembly.md` list of figures + tables for the refined numbering — done 2026-11-25
- [x] Section 1–2 restorations after approval: C-09 row; Table 2.2 "fit for 5 people" row; §2.3 team-split bullets (Table 7.1 R-12 depends on them); §2.4 version note; Figure 1–2 captions with source paths. Old §2.6 ADR list not restored (Section 5 covers it)
- [x] IEEE in-text citations [1]–[15] inserted in all 7 refined files and checked
- [x] `project_overview.md` and `architecture.md` synced to the final SAD (2026-11-25)
- [x] **Consistency re-check (2026-11-25, 14:00):** (a) Table 4.4 already has the three `/analytics/*` rows → no PDF change; (b) ADR-004 alternatives in the study guide now match Section 5 (A. `users` table in the shared operations DB with encrypted columns; B. external e-KYC vendor); (c) R-11 mitigation stated correctly in study Modules 10 and 13; (d) `architecture.md` §6, §7, §9, §10 updated (analytics + repair-loop paths, ADR-004 alternatives, R-11 mitigation); (e) uploaded SAD still shows state tables as 1.4 / 1.5 → team applies `M2_Final_Assembly.md` find/replace if their Word file came from that copy
- [ ] **Team:** confirm contribution table; check edition of reference [2]; re-render Figure 8; add `reporter_kyc_status` to the emergency ERD and re-render Figure 15; confirm Section 1 state tables are captioned **Table 1.3 / 1.4** and Tables 3.4 / 3.5 refer to them; build `7SE2_CityPulse.pdf`; push GitHub + tag `m2-submission`; submit by 27 Nov 2026

### M2 Defense Study Guide (internal, not for the PDF) — COMPLETE 2026-11-25

- [x] Module 0: Orientation + 2-minute pitch (`claude/study_module_00.md`)
- [x] Module 1: Building-blocks primer (`claude/study_module_01.md`)
- [x] Module 2: M1 → M2 requirements, change log, state machines (`claude/study_module_02.md`)
- [x] Module 3: Architectural style, ADR-001 (`claude/study_module_03.md`)
- [x] Module 4: C4 L1/L2 + Nginx, ADR-007 (`claude/study_module_04.md`)
- [x] Module 5: PostgreSQL/PostGIS/Data View, ADR-009 (`claude/study_module_05.md`)
- [x] Module 6: Redis, ADR-002 (`claude/study_module_06.md`)
- [x] Module 7: Identity, e-KYC, security, ADR-004/008, Figure 10 (`claude/study_module_07.md`)
- [x] Module 8: Civic flow, ADR-003/005, Figure 9 (`claude/study_module_08.md`)
- [x] Module 9: Emergency SOS flow, ADR-006, Figure 8 (`claude/study_module_09.md`)
- [x] Module 10: Repair, feedback, analytics, Figure 11, QA 5.5 (`claude/study_module_10.md`) — **updated 2026-11-25 14:00:** exact `/analytics/*` paths + R-11 mitigation
- [x] Module 11: Components + Interfaces, Sections 3.3 and 4 (`claude/study_module_11.md`) — **updated 2026-11-25 14:00:** analytics rows confirmed in Table 4.4; state-table note corrected
- [x] Module 12: Deployment, Section 3.5, Figure 12 (`claude/study_module_12.md`)
- [x] Module 13: ADR rapid review, traceability, risks, Sections 5–7 (`claude/study_module_13.md`) — **updated 2026-11-25 14:00:** ADR-004 alternatives match Section 5; wrong "Table 4.4 missing rows" note removed
- [x] Module 14: Mock defense + master A–Z glossary (`claude/study_module_14.md`) — **updated 2026-11-25 14:00:** submission checklist corrected

### Step 3 decisions (resolved 2026-11-24)

- [x] FR-13 call trigger via **Twilio Voice API** (dispatcher line bridged to citizen; number hidden from console) — approved
- [x] JWT `phone` claim → stored as `emergencies.reporter_phone` (ADR-008 consequence) — approved
- [x] Section 2.5 row 13 correction — approved and applied
- [x] M1 draw.io kept in `docs/reference/` as historical archive
- [x] C4 tooling switched from Structurizr DSL to Mermaid

### Step 4 decisions (Data View) — APPROVED 2026-11-24

- [x] D4-1 Three ERD files (one per owner)
- [x] D4-2 New `departments` table
- [x] D4-3 New `emergency_status_history` + per-state timestamps
- [x] D4-4 New Redis list `emergency:trail:{id}`
- [x] D4-5 `national_id_hmac` unique over VERIFIED rows
- [x] D4-6 **All** `emergency` schema writes go through `emergency.archive` (incl. `emergency_calls`); every event carries `seq` + an alert snapshot; the consumer upserts the parent row first (fixes the FK race raised by the team); `last_event_seq` guard; `source_event_id` unique
- [x] D4-7 `reporter_phone` → NULL 90 days after closure (worker timer, Emergency module); column now nullable

### Step 5 decisions (Component View) — APPROVED 2026-11-24

- [x] D5-1 Single civic Media Controller (`POST /api/civic/media/upload-urls`)
- [x] D5-2 Category cache 60 s TTL (no explicit clear) → **applied** to Section 3.6 Tables D4/D6 + `architecture.md` §4.2/§4.4
- [x] D5-3 Identity Onboarding Controller (sign-up + OTP + KYC)
- [x] D5-4 Emergency Realtime Gateway is the only Redis adapter
- [x] D5-5 Layering + import-linter conformance rules (M3) → `architecture.md` §2.3

### Step 6 decisions (Interfaces) — APPROVED 2026-11-24

- [x] D6-1 No version segment in paths; additive-only; breaking → `/api/v2/...`
- [x] D6-2 Access token 15 min; refresh 30 days, rotated; reuse revokes all
- [x] D6-3 SOS allowed for any KYC status; `reporter_kyc_status` on alert (→ ERD D3 / Table D5 column)
- [x] D6-4 RFC 9457 problem+json + `code`/`trace_id`/`retryable`, incl. Nginx errors
- [x] D6-5 WebSocket auth by first `auth` frame (5 s), no token in URL
- [x] D6-6 Upvotes via the same queued `POST /tickets` (`upvote_ticket_id`)
- [x] D6-7 Dead-letter streams `<stream>.dlq` after 5 deliveries (→ Table D6 rows)
- [x] D6-8 OTP SMS addressed by phone; OTP messages `XDEL`ed after send (→ Table D6 text)
- [x] D6-9 Feed Hub 5 s sweep for signal-lost (→ Table 3.5 phrase)
- [x] D6-10 Idempotency value stores body hash; reuse with different body → 422 (→ Table D6 text)
- [x] Fallback numbers confirmed: 122 Police, 123 Ambulance, 180 Fire
- [x] D6-3 phrasing: Table 3.1 "Verified Citizen" cell updated (Section 3.1); Sections 1 and 2 need no change

### Step 7 decisions (Dynamic View) — APPROVED 2026-11-25

- [x] D7-1 One Redis `MULTI … EXEC` for all SOS intake writes
- [x] D7-2 App refreshes tokens after a `VERIFIED` KYC result
- [x] D7-3 Worker detects missing uploads; no `*_UPLOAD_MISSING` HTTP errors (in Section 4 final)
- [x] D7-4 Live Tracking Handler listens to `emergency:dispatch` → **applied to Table 3.5** (3.3 re-issued 2026-11-25)
- [x] D7-5 Gateway + Auth Guard omitted from sequence diagrams (stated in legends)

### Step 8 decisions (Deployment View) — APPROVED 2026-11-25

- [x] D8-1 Demo = one Linux VM (4 vCPU, 8 GB) + Docker Compose; provider-flexible (e.g. Azure for Students)
- [x] D8-2 Web Console static build served by the gateway Nginx
- [x] D8-3 Two Docker networks (`edge`, `backend`); only gateway publishes 80/443
- [x] D8-4 Nightly `pg_dump`, kept 7 days
- [x] D8-5 Split Emergency DB login: `emergency_svc` (read only) + `emergency_archive` (archive consumer) → **applied** to Section 3.6 Table D2 + one sentence
- [x] D8-6 Health checks + `restart: unless-stopped`; internal `GET /healthz`
- [x] D8-7 Local env: MinIO (port 9000), HTTP localhost, Twilio test creds, OTP logged
- [x] D8-8 One copy of each container; worker / Emergency scaling left for M4

### Step 9 decisions (ADRs, Traceability, Risks) — APPROVED 2026-11-25

- [x] D9-1 Keep nine ADRs; deployment recorded under ADR-001/007
- [x] D9-2 Keep HTTP-standard 401 (missing/invalid token) and 403 (wrong role, direct bucket access); Table 6.1 states that M1's "403" means "access is refused"
- [x] D9-3 Deciders = Group 7SE2 members named; November 2026 dates
- [x] D9-4 KYC images deleted 30 days after account deletion (Table 3.19 retention cell)

---

## Milestone 3: Architectural Prototype — [COMPLETED & APPROVED 2026-12-16 — tags `m3-phase-7`, `m3-submission`; PDF in `docs/Milestones/`]

> All items below were delivered (Phases 0–7, Gate G8). Final PDF wording: QA 5.5 **Pass** (category visible 48 s / 23 s; full Playwright console workflow department → category → crew → accepted report in 61 s / 40 s under 300 reports/min, 0 restarts, well under < 2 h); QA 5.4 **Pass (automated pipeline)** (8 of 8 synthetic IDs verified first try, ~1 s sign-up, 2.0 s median KYC decision, 8 of 8 spoof cutouts rejected, 1,056 mobile tests + 3 mobile E2E flows; live human user trials = M4 / post-prototype item).

> Detailed per-task status lives in `docs/m3/progress_implementation.md`; this section keeps only milestone-level items.

- 2026-12-01 — H-01/H-03/H-05 nearly verified; H-02 blocked by card requirements (Twilio, Mapbox, Azure). Adopted the zero-cost stack: ADR-011 (FR-13 in-app WebRTC, ADR-010 superseded), ADR-012 (SMS Gateway for Android, OpenFreeMap + MapLibre, Nominatim), ADR-013 (no cloud VM; laptop-hosted demo; MinIO everywhere). Phase 0 on hold until gate GH.


- [x] Kickoff plan (`docs/m3/M3_Kickoff_Plan.md`), coding `CLAUDE.md`, tracker, task/report templates, Design System v1.0 + tokens — delivered 2026-11-29
- [x] **Gate G0:** D-M3-1..8 confirmed (Moaz + Shahd review/merge; independent M3 contribution table; local + shared dev VM; staff via seed/CLI; ADR-010 conference bridge; Mapbox; squash → dev; Vite/React stack; Python version via spike); iOS optional check on Moaz's Mac; all laptops 16 GB+ — _shared VM, ADR-010 and Mapbox later replaced by ADR-011/012/013 (1 Dec)_
- [x] **Gate GH** (2 Dec): human setup H-01..H-06 verified; zero-cost docs PR #3 merged
- [x] **Phase 0** (4 Dec): P0-01..P0-05 merged (#5–#9) — compose stack, backend skeleton, CV spike (Python 3.15 confirmed), web + mobile scaffolds; ADR-014 (National ID digit recognizer) from the P0-03 OCR result
- [x] **Gate G1** (5 Dec): clean-clone check of `dev` passed on Moaz's and Shahd's laptops; backend CI fixed (#13)
- [x] **Phase 1** (6 Dec, Gate G2): platform core — migrations, session/JWT, gateway, worker runtime, mobile core (#15–#23)
- [x] **Phase 2** (7 Dec, Gate G3): e-KYC — OTP, address pin, ID scan + digit classifier, blink selfie, notify worker (#26–#30)
- [x] **Phase 3** (7 Dec, Gate G4): civic intake + 30 m dedup + QA 5.2 harness; P3-06 availability fix (#33–#38, #42)
- [x] **Phase 4** (8 Dec, G5 waived — D-M3-30): SOS, live tracking, dispatcher console, in-app WebRTC call, archive (#40–#48, wrap-up #54)
- [x] **Phase 5** (10 Dec, G6 waived — D-M3-32): triage/assignment, crew app + geofenced completion photo, confirm/rate, disputes, auto-close, view refresh (#52–#59)
- [x] **Phase 6** (13 Dec, G7 waived — D-M3-34): admin config + analytics (FR-14), QA 5.3 contract + role matrix + live security checks, e2e E1–E4 + resilience F1–F4, console feed-loss fix (#62–#69, wrap-up #70, release #71, tag `m3-phase-6`)
- [ ] **Phase 7** (Gate G8, Moaz + Shahd only — D-M3-35, architecture §22): QA 5.1/5.2/5.4/5.5 evidence (+ 5.3 re-run), web + mobile E2E, README, conformance table, diagrams, demo runbook + script, tag `m3-submission`
- [x] **Human setup H-01..H-06** (guide: `docs/m3/M3_Human_Setup_Guide.md`) — verified 2 Dec
- [x] Move finalized `CLAUDE.md`, `architecture.md`, `project_overview.md`, and `progress.md` into GitHub repo (H-03)
- [ ] **Full-Scope Implementation (NO shortcuts):** Implement **100% of all Functional Requirements (`FR-01` to `FR-14`)** and all complete end-to-end user flows:
  - [x] One-Time e-KYC Onboarding (OTP, Map Pin Address, ID OCR, Selfie Face Match) — Phase 2
  - [x] Civic Reporting, Client Compression, S3 Presigned Uploads & 30m PostGIS Deduplication (nearby check + Redis Streams intake + worker recheck) — Phase 3
  - [x] Emergency SOS (Police, Ambulance, Firefighters, Panic Fallback) + WebSocket/Redis Live GPS Tracking + Direct Call Trigger (in-app WebRTC call, ADR-011) — Phase 4
  - [x] Dispatcher Map Console & Work Order Assignment — Phases 4–5
  - [x] Field Crew Mobile Flow & On-Site Proof Photo — Phase 5
  - [x] Citizen Confirmation, 2-Axis Rating Loop & Dispute Escalation Flow — Phase 5
  - [x] Manager Analytics & Defect Heatmaps — Phase 6
- [x] Pin versions from `architecture.md` §2.1 (Phase 0; Python 3.15 everywhere) (PostgreSQL 18 + PostGIS 3.6, Redis 8.10, Python 3.15, FastAPI 0.163, Flutter 3.50, React 19.3, Nginx 1.30)
- [x] DB migrations generated from the approved Data View (one DB user per database/schema; worker uses one pool per module) — Phase 1
- [x] import-linter contracts per Section 3.3 layering (`architecture.md` §2.3) — 9 contracts kept since Phase 0
- [x] Generated OpenAPI (`docs/api/`) matches SAD Tables 4.3–4.5 (67 operations = 67 table rows); contract tests; problem+json everywhere incl. Nginx `error_page` — P6-04 (gateway `Retry-After` / `trace_id` + six `422` docs in P7-01)
- [x] Real architectural boundaries (Nginx Gateway + 3 services + Worker) + all architectural tactics implemented — Phases 0–6
- [x] Single-command startup (`docker compose up`) — Phase 0 (clean-clone rehearsal again in P7-01)
- [ ] Quality Attribute Evidence (>= 2 scenarios tested via k6/Locust/JMeter, fault injection, or timed modifiability)
- [ ] Architecture Conformance mapping table + erosion prevention rules
- [ ] Design Changes (new/superseded ADRs)
  - [x] ADR-010 (superseded) · ADR-011 in-app WebRTC call · ADR-012 zero-card SMS/maps/geocoding · ADR-013 laptop-hosted environments · ADR-014 National ID digit recognizer (+ amendment 1)
- [x] Automated Unit Tests + >= 1 Integration Test across boundaries — every task; `backend/tests/integration` (74 tests at Phase 5)
- [ ] Clean GitHub repo, `README.md`, demo credentials, and commits from all 5 members


---

## Milestone 4: Architecture Evaluation (ATAM) — [COMPLETED & APPROVED 2026-12-16 — PDF in `docs/Milestones/`]

> Text source: Claude Project `claude/M4_Report_FINAL.md` (humanized). Summary in `architecture.md` §23. All numbers from the M3 PDF and `docs/m3/qa/`.

- [x] Business drivers D1–D6 + architecture under evaluation incl. ADR-010..014 (Tables 1.1, 1.2)
- [x] Utility Tree with prioritized scenarios — Figure 1.1 (`docs/diagrams/m4-utility-tree.mmd`, PNG in `docs/diagrams/png/`) + Table 1.3: 12 leaves rated (I, D); top S1 QA 5.1 (H,H), S2 QA 5.2 + F1/F4 (H,H), S3 F2/F3 (H,H), S5 QA 5.4 (H,H), S4 QA 5.3 (H,M), S6 QA 5.5 (M,L)
- [x] Analysis of architecture response to top scenarios — Tables 1.4–1.9 (S1–S6, M3 numbers, F1–F4)
- [x] Sensitivity points, trade-off points, risks, non-risks (>= 3 of each) — SP1–SP7, TP1–TP6, RK1–RK8, NR1–NR8 (Tables 1.10–1.13) + 3 risk themes
- [x] Technical debt & prioritized improvement list — 10 items, 22.5 person-days (Table 1.14), from §19.13, §20.10, §21.6, §22.11 + risks
- [x] Evolution Scenario — user base ×10 (Tables 2.1, 2.2): 11 affected elements, 23.5 person-days; proposed ADR-015 (cloud hosting), ADR-016 (paid providers), ADR-017 (HA data stores) — proposals only, not accepted ADRs
- [ ] Final Presentation

---

## Decision & Ripple-Effect Log

| Date       | Change / Decision                                                                                                                                                                                                                                                                                               | Impacted Files / Sections                                                                                                            | Status                                                                                     |
| :--------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------- |
| Baseline   | M1 Finalized & Loaded into Claude Project                                                                                                                                                                                                                                                                       | `project_overview.md`, `architecture.md`                                                                                             | Synced                                                                                     |
| 2026-11-23 | **Style:** Service-Based + Event-Driven hybrid — Nginx API Gateway + Identity & e-KYC + Civic Workflow + Emergency Realtime + Background Worker                                                                                                                                                                 | `architecture.md` §0–2, C4 L1/L2/L3, Deployment, ADR-001, ADR-007                                                                    | Synced                                                                                     |
| 2026-11-23 | **Civic intake:** sync `GET /tickets/nearby` → `POST /tickets` → Redis Streams → `202 Accepted` → worker 30m recheck                                                                                                                                                                                            | `architecture.md` §3.A, Seq #2, Interfaces, ADR-002/003                                                                              | Synced                                                                                     |
| 2026-11-23 | **Queue tech:** Redis Streams over RabbitMQ                                                                                                                                                                                                                                                                     | `architecture.md` §2, Deployment, ADR-002                                                                                            | Synced                                                                                     |
| 2026-11-23 | **PII isolation:** `kyc_records` in `identity_db`; emergencies split from tickets                                                                                                                                                                                                                               | `architecture.md` §4, Data View, ADR-004                                                                                             | Synced                                                                                     |
| 2026-11-23 | **Categories:** 5 in data-driven `categories` table                                                                                                                                                                                                                                                             | FR-03, Data View, ADR-009, QA 5.5                                                                                                    | Synced                                                                                     |
| 2026-11-23 | **Providers:** Twilio = SMS OTP, FCM = push only                                                                                                                                                                                                                                                                | `project_overview.md`, C4 L1/L2, Interfaces                                                                                          | Synced                                                                                     |
| 2026-11-23 | **Naming/tooling (internal):** CivicGuard → CityPulse                                                                                                                                                                                                                                                           | C4 L1                                                                                                                                | Synced (kept out of PDF)                                                                   |
| 2026-11-23 | **Scope:** FR-12..14 in M3 scope                                                                                                                                                                                                                                                                                | `project_overview.md` §4                                                                                                             | Synced                                                                                     |
| 2026-11-24 | **Approved:** ASR-05, panic audio after alert (C-07), background e-KYC (C-08), `CLOSED_AUTO` 72h, RESOLVED counts as open, ADR-008 (RS256 local verify)                                                                                                                                                         | `architecture.md` §2–3, `project_overview.md`, ERD, Seq #3/#4, Interfaces                                                            | Synced                                                                                     |
| 2026-11-24 | **Change log renumbered** C-01..C-09 (naming & tooling removed from PDF)                                                                                                                                                                                                                                        | SAD §1.3, `project_overview.md`                                                                                                      | Synced                                                                                     |
| 2026-11-24 | **Tech versions pinned:** PostgreSQL 18 + PostGIS 3.6, Redis 8.10, Python 3.15, FastAPI 0.163, Flutter 3.50, React 19.3, Nginx 1.30                                                                                                                                                                             | `architecture.md` §2.1, SAD §2.4, Deployment View, M3 Dockerfiles                                                                    | Synced                                                                                     |
| 2026-11-24 | **State diagrams v2** (clean layout) + layout-quality rule for all diagrams                                                                                                                                                                                                                                     | `docs/diagrams/state-*.puml`, `architecture.md` §5                                                                                   | Synced                                                                                     |
| 2026-11-24 | **Sections 1 & 2 FINAL and placed in M2 document**; team added **Table 1.5** (emergency SOS states)                                                                                                                                                                                                             | SAD §1.4, `architecture.md` §3.E                                                                                                     | Synced                                                                                     |
| 2026-11-24 | **C4 L1 + L2 modelling:** object storage modelled as containers (not external); `identity_db` + KYC bucket shown as separate PII containers; Redis Streams shown implicitly on async arrows                                                                                                                     | `architecture.md` §2.2, §5                                                                                                           | Synced                                                                                     |
| 2026-11-24 | **Device tokens** stored in `identity_db.device_tokens`; `notify.outbound` consumer owned by Identity module; reverse geocoding is a sync call from Identity service                                                                                                                                            | `architecture.md` §2.2, §4; Seq #3; Interfaces                                                                                       | Synced                                                                                     |
| 2026-11-24 | **FR-13 via Twilio Voice + JWT `phone` claim** (approved); new `emergency_calls` audit table                                                                                                                                                                                                                    | `architecture.md` §2.2, §3.B, §4; Seq #1; Interfaces; ADR-008                                                                        | Synced (Interfaces drafted; Seq #1, ADR-008 to apply when written)                         |
| 2026-11-24 | **C4 tooling switched to Mermaid `.mmd`** (Structurizr auto-layout tangled); `c4-model.dsl` retired                                                                                                                                                                                                             | `architecture.md` §5, `progress.md` rules, Project Instructions §3.1                                                                 | Synced (team updated Project Instructions)                                                 |
| 2026-11-24 | **Sections 3.1 & 3.2 FINAL**, render-verified by team and placed in M2 document; Section 2.5 row 13 fix applied                                                                                                                                                                                                 | SAD §2.5, §3.1–3.2                                                                                                                   | Done                                                                                       |
| 2026-11-24 | **Section 3 reordered to rubric order** (3.3 L3, 3.4 Dynamic, 3.5 Deployment, 3.6 Data); Data View designed first                                                                                                                                                                                               | SAD §3.2 text ("Section 3.6" → "Section 3.5"), `progress.md`, `architecture.md` §5.3                                                 | Done in refinement draft 2026-11-25                                                        |
| 2026-11-24 | **Data View FINAL (Step 4):** D4-1..D4-7 approved; D4-6 FK race fixed (all emergency writes via archive, snapshot upsert + `seq`); 90-day phone purge                                                                                                                                                           | `architecture.md` §2.2, §3.B, §4 (replaced), §5.3, §6; SAD §3.6; L3; Seq #1/#3; Interfaces; ADR-004/006/008/009; Traceability; Risks | Synced                                                                                     |
| 2026-11-24 | **Component View FINAL (Step 5):** D5-1..D5-5 approved; Section 3.3 humanized; D5-2 applied to SAD §3.6 Tables D4/D6                                                                                                                                                                                            | SAD §3.3, §3.6; `architecture.md` §2.3 (new), §3.C, §4.2, §4.4, §5.3, §6; Seq #1–#4 lifelines; `CLAUDE.md` conformance rules         | Synced (team: place 3.3, edit 2 cells in 3.6)                                              |
| 2026-11-24 | **Interfaces first draft (Step 6):** Section 4 Tables 4.1–4.12 + OpenAPI excerpt; proposals D6-1..D6-10                                                                                                                                                                                                         | SAD §4; `architecture.md` §7 (new); pending ripples: SAD §3.6 (D6-3/7/8/10), Table 3.5 (D6-9), Seq #1/#2, ADR-002/003/007/008        | Approved 2026-11-24 (see next row)                                                         |
| 2026-11-24 | **ERD render check passed** (team); **D6-1..D6-10 approved**; Section 4 FINAL; D6 batch applied to SAD §3.6 + Table 3.4/3.5 + Table 3.1                                                                                                                                                                         | SAD §3.1, §3.3, §3.6, §4; `architecture.md` §2.3, §3.A, §4.3, §4.4, §5.3, §6, §7; `data-erd-emergency.puml`                          | Synced (team: patch M2 doc + ERD line)                                                     |
| 2026-11-24 | **Dynamic View first draft (Step 7):** 4 PlantUML sequence diagrams (Figures 8–11), Tables 3.7–3.8; proposals D7-1..D7-5; D7-3 already reflected in Section 4 final                                                                                                                                             | SAD §3.4, §4 (D7-3); Table 3.5 (D7-4 optional); Traceability (§6)                                                                    | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Dynamic View FINAL:** D7-1..D7-5 approved; Tables 3.7/3.8 expanded to 6 M1 scenario parts; Figure 8 relabelled QA 5.1 (M1 environment = normal operation), Figure 9 = peak-load scenario; D7-4 applied to Table 3.5                                                                                           | SAD §3.3 (Table 3.5), §3.4; `seq-sos-live-tracking.puml` title; `architecture.md` §2.3, §3.B, §5.3, §6, §7                           | Synced (team: place 3.4, patch Table 3.5, re-render Figure 8)                              |
| 2026-11-25 | **Deployment View first draft (Step 8):** `deployment.puml` (Figure 12), Tables 3.9–3.12; proposals D8-1..D8-8; ERDs renumber to Figures 13–15                                                                                                                                                                  | SAD §3.5; §3.6 (D8-5); `architecture.md` §8 (new); Risks (§7); M3 `compose.yml`                                                      | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Deployment View FINAL:** D8-1..D8-8 approved; D8-5 applied to SAD §3.6 (Table D2 cell + one sentence); Section 3.5 humanized                                                                                                                                                                                  | SAD §3.5, §3.6; `architecture.md` §4.3, §5.3, §8                                                                                     | Synced (team: patch §3.6, place §3.5, confirm Figure 12 render)                            |
| 2026-11-25 | **Sections 5–7 first draft (Step 9):** ADR-001..009 in Appendix A template; Tables 6.1–6.3; Tables 7.1–7.3; proposals D9-1..D9-4                                                                                                                                                                                | SAD §5–7; §3.6 Table D7 (D9-4); `architecture.md` §9 (new)                                                                           | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Deployment diagram converted to Mermaid** (`deployment.mmd`, team request: PlantUML arrows tangled on their renderer); rule now "Mermaid for C4 + Deployment, PlantUML for State/Sequence/ERD"                                                                                                                | SAD §3.5 (source ref + notation paragraph); `architecture.md` §5.1, §5.3, §8; `progress.md` rules; Project Instructions §3           | Synced (team: update Project Instructions §3 text)                                         |
| 2026-11-25 | **D9-1..D9-4 approved; Sections 5–7 FINAL** (humanized); Table 3.19 retention (D9-4); O-04/O-05 closed                                                                                                                                                                                                          | SAD §3.6, §5–7; `architecture.md` §4.5, §9                                                                                           | Synced (team: place §5–7, patch Table 3.19)                                                |
| 2026-11-25 | **Final numbering + assembly package:** Data View → Tables 3.13–3.19, Figures 13–15; §3.3 reference → Table 3.14; cover page, contribution table, IEEE references                                                                                                                                               | SAD §3.3, §3.6, front matter, references                                                                                             | Synced (team: confirm contribution table, run checklist)                                   |
| 2026-11-25 | **Refinement pass started:** phrase-style tables + bullet prose; Section 1 approved (tables → 1.1–1.4, 1.2 now H2)                                                                                                                                                                                              | SAD §1; §3.3 Tables 3.4/3.5 refs; `M2_Final_Assembly.md` list of tables                                                              | Synced (assembly list updated 2026-11-25)                                                  |
| 2026-11-25 | **Section 2 approved** (tables 2.1–2.4); Table 2.3 aligned with §3.2/§3.5/§4: buckets `kyc-private` + `media`, Twilio voice, `/api/*` + `/ws/emergency` paths, presigned URLs under Identity + Emergency                                                                                                        | SAD §2.4; §3.3 Table 3.6 ref → "Table 2.4 row 13"                                                                                    | Synced                                                                                     |
| 2026-11-25 | **Sections 3.1–3.3 refinement draft:** uploaded SAD was missing approved content (Table 3.3, captions, notes, L3 Requirements columns, D7-4 wording); restored in compressed form                                                                                                                               | SAD §3.1–3.3                                                                                                                         | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Sections 3.1–3.3 approved; 3.4–3.6 refinement draft:** D-table labels → 3.13–3.19; 3.6 restored to the approved FINAL content (D5-2, D8-5, D9-4, Lifetime column, §3.6.8, `emergencies` row placeholder removed); 3.4/3.5 walkthroughs, captions and notes restored                                           | SAD §3.4–3.6                                                                                                                         | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Section 4 refinement draft:** tightened Tables 4.1–4.12 + prose; restored FR columns, 4.9 OpenAPI excerpt and other approved notes missing from the uploaded SAD                                                                                                                                              | SAD §4                                                                                                                               | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Section 5 refinement draft:** ADR tables in phrase style; §5 intro + named deciders (D9-3) restored                                                                                                                                                                                                           | SAD §5                                                                                                                               | Approved 2026-11-25                                                                        |
| 2026-11-25 | **Sections 6–7 refinement draft:** traceability + risk tables in phrase style; §6/§7 intros restored                                                                                                                                                                                                            | SAD §6–7                                                                                                                             | Approved 2026-11-25                                                                        |
| 2026-11-25 | **M2 FINAL:** assembly lists regenerated (Figures 1–15, 45 tables + 9 ADR tables); citations [1]–[15] verified, [15] PlantUML added; `project_overview.md` + `architecture.md` synced (§10 M2 status added)                                                                                                     | `M2_Final_Assembly.md`, all refined sections, `architecture.md`, `project_overview.md`                                               | Synced (team: run Part 5 checklist, submit by 27 Nov)                                      |
| 2026-11-25 | **Defense study guide complete** (Modules 0–14)                                                                                                                                                                                                                                                                 | `claude/study_module_00.md` … `study_module_14.md`                                                                                   | Done (internal)                                                                            |
| 2026-11-25 | **Consistency re-check (14:00):** Table 4.4 already lists `GET /analytics/heatmap`, `/response-times`, `/crew-ratings` (no SAD change); study Modules 10/11/13/14 corrected (analytics paths, R-11 mitigation, ADR-004 alternatives = Section 5 text, state-table note); `architecture.md` §6/§7/§9/§10 updated | `architecture.md`, `progress.md`, `claude/study_module_10/11/13/14.md`                                                               | Synced (no PDF content change; team: check state-table numbering 1.3/1.4 in the Word file) |
| 2026-11-29 | **M3 kickoff plan delivered:** 8 phases (P0–P7), 5 tasks per phase, local + shared-dev environments, one Flutter app, Design System v1.0, coding `CLAUDE.md`, tracker + templates                                                                                                                               | `CLAUDE.md`, `claude/M3_Kickoff_Plan.md`, `claude/progress_implementation.md`, `claude/DESIGN_SYSTEM.md`, templates, tokens          | Synced                                                                                     |
| 2026-11-29 | **Gate G0 passed:** D-M3-1 amended (Moaz + Shahd review/merge all PRs; M3 contribution table independent of M1/M2; Shahd small web task P6-06), D-M3-2..8 approved; optional iOS check (P7-06)                                                                                                                  | `architecture.md` §8, §11 (new); `progress_implementation.md`                                                                        | Synced (apply this patch)                                                                  |
| 2026-11-29 | **ADR-010 Accepted:** FR-13 as two-leg Twilio Conference bridge (trial blocks `<Dial><Number>`)                                                                                                                                                                                                                 | `architecture.md` §3.B, §6; `docs/adr/ADR-010-…md`; M3 report "Design changes"; Figure 8 note in M3                                  | Synced (apply this patch)                                                                  |
| 2026-11-29 | **Correction:** Mapbox reverse geocoding uses a server-only public token (Geocoding API accepts public tokens), not an `sk.` secret token as the kickoff plan §1.5 said                                                                                                                                         | `M3_Human_Setup_Guide.md` H-02; Kickoff Plan §1.5 superseded                                                                         | Synced                                                                                     |
| 2026-12-01 | Zero-cost M3 stack: WebRTC call, SMS gateway phone, OpenFreeMap/MapLibre, Nominatim, laptop-hosted demo | ADR-011..013, CLAUDE.md, progress_implementation.md, M3_Kickoff_Plan.md, M3_Human_Setup_Guide.md, architecture.md | Accepted |
| 2026-12-04 | Phase 0 wrap-up: National ID number read by a digit classifier (Tesseract read 0/6); Python 3.15 everywhere; MinIO `pgsty` images; shared problem codes; tokens v1.1; docs single-writer rule + `protected-docs` CI | ADR-014, architecture.md §12, CLAUDE.md, DESIGN_SYSTEM.md, progress_implementation.md | Accepted |
| 2026-12-10 | Phase 5 wrap-up (G6 waived, D-M3-32) and Phase 6 kickoff: admin/analytics contract (architecture §21, D-M3-33) incl. `DELETE /crews/{id}/members/{user_id}`; M4 draft started |
| 2026-12-13 | Phase 6 wrap-up (G7 waived, D-M3-34): Redis-down intake bound, console feed-loss `1013` rule, Phase 6 as-built §21.5 + follow-ups §21.6; release to `main` (#71, tag `m3-phase-6`) | `architecture.md` §18, §19.8.2, §21.5–§21.6; `CLAUDE.md` §5, §8, §16; tracker | Synced |
| 2026-12-14 | Phase 7 kickoff (D-M3-35): Moaz + Shahd only, two lanes; evidence contract architecture §22; prompts P7-01..P7-06 | `architecture.md` §21.6, §22; `CLAUDE.md` §17 + rule 3; tracker; `docs/m3/tasks/P7-0*.md` | Synced (`docs/P7-kickoff`) |
| 2026-12-15 | Phase 7 wrap-up (D-M3-36, D-M3-37): QA 5.5 / 5.4 automated and labelled (human measures → M4); Phase 7 as built §22.10, M4 debt §22.11; P7-06 skipped; P7-07, P7-08 task files added | `architecture.md` §5.3, §6, §18, §21.4, §22.4–§22.11; `CLAUDE.md`/`AGENTS.md` §8, §9, §11, §17; tracker; `docs/m3/tasks/P7-07.md`, `P7-08.md`, `P7-03.md` | Synced (`docs/P7-wrapup`) |
| 2026-12-16 | M3 approved (final PDF in `docs/Milestones/`; QA 5.5 Pass, QA 5.4 Pass (automated pipeline), live human trials → M4 item). M4 (ATAM) approved: utility tree, S1–S6 analysis, SP/TP/RK/NR, debt list, evolution ×10; ADR-015..017 proposed only | `docs/Milestones/`, `docs/diagrams/m4-utility-tree.mmd`, `architecture.md` §5.3 + §23, `progress.md`, `project_overview.md` §5, `README.md`, `CLAUDE.md`/`AGENTS.md` tree | Synced (`docs/m4-atam`) |
