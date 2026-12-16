# CityPulse — Project Overview & Requirements Baseline

> Last synced: 2026-12-04 — **M3 provider changes applied** (ADR-011..014; requirements FR-01..FR-14 unchanged). Previously 2026-11-25 — **Milestone 2 FINAL** (all SAD Sections 1–7 refined and team-approved; change log C-01..C-09 = SAD Table 1.2). Tech versions: see `architecture.md` §2.1. Architecture: `architecture.md`. Status: `progress.md`.

## 1. Project Brief

**CityPulse** is an all-in-one mobile and web platform connecting verified citizens with municipal field crews and emergency first responders. It solves two urban challenges in one system:

1. **Civic Issues (Non-Urgent Municipal Maintenance):** Citizens report street problems (potholes, broken streetlights, trash, water leaks) with map pins and photos. The system detects duplicates within 30 meters and merges them into upvotes. Field crews fix the issue, upload an on-site completion photo, and citizens confirm/dispute the fix and rate the service.
2. **Emergency Hazards (Urgent SOS):** Citizens trigger immediate alerts by choosing one of three responder branches (**Police**, **Ambulance**, or **Firefighters**) + a specific incident type (or an **"Immediate SOS / Unsure"** panic fallback). The app captures GPS coordinates instantly and streams live location updates to dispatchers in real time if the user is moving.
   Identity verification (**e-KYC**) happens **strictly once during sign-up**. All subsequent daily reporting is instant and frictionless. **SOS works for any signed-in citizen, whatever the KYC status** (D6-3); civic reporting needs `VERIFIED`.

**External integrations (M3, all free, no payment card — ADR-011/012/013):** OpenFreeMap tiles rendered with MapLibre + OSM Nominatim reverse geocoding · **SMS Gateway for Android** on one team phone (SMS OTP) · **Firebase Cloud Messaging** (push notifications only) · **in-app WebRTC voice** for the FR-13 dispatcher call (public STUN only) · S3-compatible object storage = MinIO in every environment (buckets `kyc-private` and `media`). _M2 SAD text named Mapbox/Google Maps, Twilio SMS + Voice and Supabase Storage; the M3 report lists these as design changes._

---

## 2. User Roles (4 Distinct Roles)

1. **Verified Citizen:** Registers once via e-KYC. Submits civic/emergency reports, upvotes nearby duplicates, and confirms/rates completed repairs.
2. **Emergency Services (Dispatcher):** Monitors live SOS alerts on a web console, views real-time moving GPS coordinates, handles unclassified SOS calls, and dispatches units.
3. **Worker (Field Crew):** Receives proximity-sorted work orders on a mobile app, updates repair status, and uploads mandatory geofenced completion photos.
4. **Manager:** Monitors departmental response times, backlog heatmaps, worker ratings, and resolves disputed repairs.

---

## 3. Complete End-to-End System Flows (Do Not Skip Steps)

### Flow A: One-Time Citizen e-KYC Onboarding (Sign-Up Only)

1. **Account & Phone OTP:** User enters Full Name, Phone Number, Password -> verifies via SMS OTP (sent through SMS Gateway for Android, ADR-012).
2. **Home Address Pinning (Uber-Style):** Interactive map centers on GPS; user drops a pin on their home. Reverse-geocoding auto-fills Governorate, District, and Street (2 s timeout, 1 retry, circuit breaker; manual entry on failure). User manually enters Building, Floor, and Apartment.
3. **Guided National ID Scan:** In-app camera overlay checks card alignment, glare, and tilt. User captures **Front** and **Back** of National ID (uploaded directly to the private `kyc-private` bucket via presigned URL).
4. **Live Selfie & Facial Match:** Front camera prompts a quick liveness check (e.g., blink/hold steady) and compares the selfie against the ID card photo.
5. **OCR Extraction & Activation:** Server OCR extracts ID number (OpenCV glyph pipeline + Arabic-Indic digit classifier, ADR-014), name, birth date, etc. (run as a background job on the `kyc.verify` stream, C-08; app shows progress and gets the result by push/polling). Duplicate National IDs are rejected via `national_id_hmac`. Profile marked `VERIFIED`; the app refreshes its tokens (D7-2). **Never repeated on future logins/reports.**

### Flow B: Day-to-Day Reporting (Zero Re-Verification)

App auto-locks GPS on launch.

- **Path 1 — Civic Issue Reporting:**
  1. Select Category (data-driven `categories` table): _Roads & Pavement_, _Street Lighting_, _Water & Sewage_, _Waste Management_, or _Parks & Public Property_.
  2. Capture 1–3 photos -> App compresses images locally (~400 KB) and uploads directly to storage via presigned URLs.
  3. Confirm/drag map pin to exact defect location + optional landmark text.
  4. **30m Spatial Pre-Check (sync):** App calls `GET /tickets/nearby`. If a matching open ticket exists within 30 meters, prompt user to **Upvote** instead of creating a duplicate.
  5. **Async Submit:** `POST /tickets` (new report or upvote, with `Idempotency-Key`) -> queued in Redis Streams -> `202 Accepted` + receipt. Background worker re-checks the 30m rule in a transaction (advisory lock), then creates the ticket (`SUBMITTED`) or merges it as an upvote.
- **Path 2 — Emergency SOS Reporting:**
  1. Tap red SOS button -> Select branch & sub-option:
     - **Police:** Traffic Accident, Violent Crime/Assault, Robbery/Theft, Public Disturbance.
     - **Ambulance:** Severe Bleeding/Trauma, Unconscious/Fainting, Heart/Breathing Distress, Severe Burns/Poisoning.
     - **Firefighters:** Building/House Fire, Vehicle Fire, Gas Leak/Toxic Hazard, Trapped Person/Collapse.
     - **Fallback:** _Immediate SOS / Unsure_ (raw GPS -> Priority-1 unclassified alarm; optional 10s audio clip uploaded after the alert via presigned URL, C-07).
  2. Initial SOS payload (< 10 KB) transmits immediately (< 500 ms receipt; < 1s on dispatcher map). If the API is down (`503`), the app shows a direct-dial screen (122 Police, 123 Ambulance, 180 Fire).
  3. If moving, foreground service streams live GPS coordinates every 3 seconds via WebSockets.
  4. Dispatcher can start an in-app voice call to the citizen's app (FR-13, WebRTC, ADR-011; was a bridged Twilio Voice call in M2); the citizen's number never reaches the console.

### Flow C: Dispatch, Repair & Citizen Feedback Loop

1. Managers/Dispatchers triage and assign civic work orders to Field Crews by zone (`SUBMITTED` -> `TRIAGED` -> `ASSIGNED`; triage may be skipped).
2. Crew updates status: `EN_ROUTE` -> `IN_PROGRESS` -> `RESOLVED`.
3. Crew must take a live **Completion Photo** via the in-app camera (gallery disabled) within 50m of the ticket pin, less than 10 minutes old.
4. Reporter receives push alert (FCM) with side-by-side photos (Before vs. After) and chooses:
   - **Confirm Fix:** Rates **Response Speed (1–5 stars)** and **Repair Quality (1–5 stars)** + optional comment -> Ticket becomes `CLOSED_VERIFIED`.
   - **Dispute Fix:** Takes a fresh photo proving the problem persists -> Ticket becomes `DISPUTED_ESCALATED` and alerts a Manager, who either accepts (`REOPENED` -> `ASSIGNED`) or rejects with a reason (`CLOSED_BY_MANAGER`).
   - **No response in 72h:** `CLOSED_AUTO` (no rating).
     Full state machines: SAD Tables 1.3 (civic) and 1.4 (emergency); `architecture.md` §3.E.

---

## 4. Milestone 1 Baseline Summary (with M2 updates)

> **Implementation Policy:** All requirements (`FR-01` to `FR-14`) are in M3 scope (C-09). MoSCoW priority labels from M1 are unchanged.

### Functional Requirements (MoSCoW)

| ID      | Requirement                                                                | MoSCoW | M3 Scope                 |
| ------- | -------------------------------------------------------------------------- | ------ | ------------------------ |
| `FR-01` | Sign-up & Home Address Pinning                                             | Must   | Yes                      |
| `FR-02` | One-Time e-KYC Verification                                                | Must   | Yes                      |
| `FR-03` | Civic Issue Reporting (5 data-driven categories)                           | Must   | Yes                      |
| `FR-04` | Client-Side Image Compression                                              | Must   | Yes                      |
| `FR-05` | Duplicate Detection (30m) & Upvoting                                       | Must   | Yes                      |
| `FR-06` | Emergency SOS by Category (Police/Ambulance/Firefighters + panic fallback) | Must   | Yes                      |
| `FR-07` | Live GPS Tracking (3s stream)                                              | Must   | Yes                      |
| `FR-08` | Dispatcher Live Map                                                        | Must   | Yes                      |
| `FR-09` | Work Order Assignment                                                      | Must   | Yes                      |
| `FR-10` | Proof-of-Fix Upload (on-site camera, 50m geofence)                         | Must   | Yes                      |
| `FR-11` | Citizen Confirmation & 2-Axis Rating Loop                                  | Must   | Yes                      |
| `FR-12` | Dispute Escalation with photo                                              | Should | **Yes (M2 change C-09)** |
| `FR-13` | Direct Emergency Call Trigger for unclassified SOS (in-app WebRTC call, ADR-011) | Should | **Yes (M2 change C-09)** |
| `FR-14` | Manager Analytics & Defect Heatmaps                                        | Could  | **Yes (M2 change C-09)** |

Traceability: SAD Table 6.3 maps every FR to components, endpoints, data and figures.

### Quality Attribute Scenarios (Section 5)

1. **5.1 Performance:** Citizen SOS receipt `< 500 ms`; Dispatcher map alert `< 1.0 s`.
2. **5.2 Availability:** Handle storm spike of `300 reports/min` via async queue (**Redis Streams** + Background Worker) -> `0 lost reports`, `99.9%` API uptime.
3. **5.3 Security:** AES-256 encryption for IDs, blocked public S3 access, 15-min admin presigned URLs -> `0 leaks`, every unauthorized request refused. **M2 reading (D9-2):** M1's "403 Forbidden" means "access is refused"; we keep standard HTTP codes — `401` missing/invalid token, `403` wrong role or direct bucket access.
4. **5.4 Usability:** Guided ID/address UI -> `>= 85%` first-attempt signup success in `< 3 minutes`.
5. **5.5 Modifiability:** Data-driven `departments` + `categories` tables -> Add new municipal department in `< 2 hours` with `0 downtime`.
   M3 test for each scenario: SAD Table 6.1 (also `architecture.md` §9).

### Constraints (Section 6)

1. **Data Privacy & Legal Compliance:** AES-256 encryption at rest; strict isolation of e-KYC PII from maintenance tickets (separate `identity_db`).
2. **Geospatial Database Support:** Must use PostgreSQL + PostGIS for 30m duplicate math (PostgreSQL 18 + PostGIS 3.6).
3. **No Direct Image Uploads to API:** Clients must upload directly to object storage via presigned URLs.
4. **Mobile Platform Support:** Must run on standard Android & iOS with Camera and GPS permissions.
5. **Low-Bandwidth Emergency Payload:** Initial SOS payload must remain `< 10 KB` for weak 3G signals.

### Architecturally Significant Requirements (ASRs) — SAD Table 1.1

| ID         | Requirement                                                                                                     | Business Value | Arch Impact | Priority |
| :--------- | :-------------------------------------------------------------------------------------------------------------- | :------------: | :---------: | :------: |
| **ASR-01** | Sub-Second SOS Ingestion & Live Tracking (`FR-06`, `FR-07`, `FR-08`, `FR-13`)                                   |      High      |    High     |  **1**   |
| **ASR-02** | Geospatial Duplicate Detection within 30m (`FR-03`, `FR-05`)                                                    |      High      |    High     |  **2**   |
| **ASR-03** | One-Time e-KYC Identity Verification (`FR-01`, `FR-02`)                                                         |      High      |    High     |  **3**   |
| **ASR-04** | Client-Side Image Compression & Direct S3 Upload (`FR-03`, `FR-04`, `FR-10`, `FR-12`)                           |     Medium     |    High     |  **4**   |
| **ASR-05** | Spike-Tolerant Civic Intake (`FR-03`, `FR-05`, QA 5.2), added in M2; ranked fifth so ASR-01..04 keep M1 numbers |      High      |    High     |  **5**   |

### M2 Change Log Reference (SAD Table 1.2)

C-01 Twilio SMS / FCM push · C-02 5 data-driven categories · C-03 unified state machine · C-04 two-step civic intake + Redis Streams · C-05 3 services + worker + gateway · C-06 PII/data model split · C-07 panic audio after alert · C-08 background e-KYC jobs · C-09 FR-12..14 in M3 scope.

_Internal fixes kept out of the PDF: "CivicGuard" → "CityPulse" naming in the C4 L1 source; diagram tooling changes (Mermaid for C4 + Deployment, PlantUML for State/Sequence/ERD)._

---

## 5. Milestone status

- **M1:** submitted.
- **M2 (SAD):** FINAL 2026-11-25 — paste from the seven `claude/M2_Refine_*` files; figures/tables/references in `claude/M2_Final_Assembly.md`. Due 27 Nov 2026 as `7SE2_CityPulse.pdf`.
- **M3 (prototype):** completed and approved 2026-12-16 (tags `m3-phase-7`, `m3-submission`). Full scope FR-01..FR-14, built by AI coding agents from `CLAUDE.md`, `architecture.md`, this file and the task prompts; history in `docs/m3/progress_implementation.md`.
- **M4 (ATAM + evolution scenario):** completed and approved 2026-12-16. Summary in `architecture.md` §23. Both PDFs in `docs/Milestones/`.
