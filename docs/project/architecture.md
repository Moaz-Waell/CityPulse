# CityPulse — Living Software Architecture

> Last synced: 2026-12-13 — **Phase 6 merged; Gate G7 waived by the team** (§21.5 Phase 6 as-built + §21.6 follow-ups, §18 Redis-down intake bound, §19.8.2 dispatch feed state, D-M3-34). 2026-12-08 (night) — **Phase 4 merged; Gate G5 waived by the team; Phase 5 prompts issued** (§19.12 Phase 4 as-built + §19.13 follow-ups, D-M3-30; §20 civic workflow & feedback contract, D-M3-31). 2026-12-07 (evening) — **Gate G4 passed; Phase 4 prompts issued** (§18 Phase 3 as-built, D-M3-28; §19 emergency contract for SOS, tracking, dispatcher feed and the WebRTC call, D-M3-29). 2026-12-07 — **Gate G3 passed; Phase 3 prompts issued** (§16 Phase 2 as-built, D-M3-26; §17 civic intake rules, D-M3-27; ADR-014 amended: HOG + k-NN without `cv2.ml`). 2026-12-05 — **Gate G1 passed; Phase 1 prompts issued** (D-M3-17..20: no AI attribution, auth guard codes, migrate/seed jobs on every `up`, release-PR checks). 2026-12-04 — Phase 0 complete (P0-01..P0-05 merged to `dev`, PRs #5–#9). ADR-014 (National ID digit recognizer) added. Earlier M3 changes: ADR-011 (FR-13 in-app WebRTC, supersedes ADR-010), ADR-012 (SMS Gateway for Android, OpenFreeMap + MapLibre, Nominatim), ADR-013 (laptop-hosted local + demo, MinIO everywhere). As-built Phase 0 facts: §12. Implementation rules: repo `CLAUDE.md`; M3 tracker: `docs/m3/progress_implementation.md`; UI: `docs/design/DESIGN_SYSTEM.md`. C4 **and Deployment** diagrams in Mermaid `.mmd`; State/Sequence/ERD in PlantUML.

## 0. Architectural Style (ADR-001)

**Service-Based + Event-Driven hybrid.** Three coarse-grained domain services and one background worker sit behind a single Nginx API Gateway.

- **Request/response (REST)** for workflow features (onboarding, civic tickets, work orders, ratings, disputes, analytics).
- **Events** only where they pay off: the emergency path (Redis Pub/Sub + WebSockets, for speed) and async intake/jobs (Redis Streams, for spike buffering).
  Rejected: Layered Monolith (SOS shares a process with OCR/PostGIS; every deploy restarts SOS) and Microservices (splits the 30m dedup transaction; too heavy for 5 people in ~2 weeks).

**Team split (SAD §2.3, one service per member):** Identity & e-KYC + Flutter onboarding · Civic Workflow + dedup worker · Emergency Realtime + Redis · React web console · Flutter reporting, crew and camera flows.

---

## 1. Competing Quality Attributes & Architectural Tactics

1. **Security vs. Usability:** One-Time e-KYC at onboarding + persistent JWT sessions (access + refresh tokens), so daily reporting has zero friction.
2. **Performance vs. Consistency:** Dual-Path Backend.
   - _Emergency Path:_ Performance first (Emergency Realtime Service → Redis + WebSockets; **the Emergency service never writes PostgreSQL**).
   - _Civic Path:_ Consistency first (sync nearby pre-check for UX, then async intake with a transactional PostGIS 30m recheck in the worker before insert).
3. **Availability vs. Modifiability:** The Emergency Realtime Service is a separate process and deployment from the frequently changed Civic Workflow Service.
   Tactics catalogue: SAD Table 2.4 (17 patterns/tactics, names per Bass et al. [1]).

---

## 2. Containers & Technology Stack

### 2.1 Pinned versions (verified 2026-11-24; Phase 0 as-built pins in §12 and in the lockfiles `uv.lock`, `pubspec.lock`, `package-lock.json`)

| Component       | Version                                                                                | Docker image / package                           | Notes                                                                                                                                                                                 |
| --------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| PostgreSQL      | **18** (18.7 latest patch)                                                             | `postgis/postgis:18-3.6`                         | PG 19 released 2026-11-19, but postgis/docker-postgis supported PG 14–18 when checked → stay on 18                                                                                    |
| PostGIS         | **3.6**                                                                                | (in image above)                                 | Needed only by `citypulse_db`; `identity_db` does not use it                                                                                                                          |
| Redis           | **8.10** (8.10.x)                                                                      | `redis:8.10`                                     | 8.12 was still RC; enable AOF `appendfsync everysec`                                                                                                                                  |
| Python          | **3.15** (3.15.2 in P0-03)                                                             | `python:3.15-slim`                               | Released 2026-10-09. **Confirmed for every image, worker included (P0-03 spike, D-M3-8 closed 2026-12-04):** dlib, face_recognition, OpenCV and Tesseract build and give identical results on 3.15 and 3.14. CV packages are the optional `citypulse-worker[cv]` extra (worker image only; CI never compiles dlib) |
| FastAPI         | **0.163**                                                                              | `fastapi[standard]==0.163.*`                     | Released 2026-11-14                                                                                                                                                                   |
| Flutter         | **3.50** (Dart 3.14)                                                                   | stable channel                                   | Released 2026-11-11. Built-in `material.dart` is **deprecated** in 3.50 → use the decoupled Material package per Flutter migration guide; enable Swift Package Manager (CocoaPods)    |
| React           | **19.3**                                                                               | `react@19.3`, `react-dom@19.3`                   | Released 2026-09-09                                                                                                                                                                   |
| Nginx           | **1.30** stable branch (1.30.6+)                                                       | `nginx:1.30`                                     | Use stable, not mainline 1.31                                                                                                                                                         |
| Object storage  | S3-compatible                                                                          | `pgsty/minio` + `pgsty/mc` (pinned RELEASE tags, D-M3-13), all environments (ADR-013) | Buckets `kyc-private`, `media`. `minio/minio` is no longer pullable, so the community `pgsty` rebuild is used |
| Diagram tooling | Mermaid (mermaid-cli 12.2) for C4 and Deployment; PlantUML for State, Sequence and ERD | `@mermaid-js/mermaid-cli`                        | Mermaid diagrams are rendered and crossing-checked with mmdc before delivery                                                                                                          |
| Maps            | MapLibre — web `maplibre-gl` + `react-map-gl/maplibre`; mobile `maplibre_gl` 0.28.1 (P0-05)           | OpenFreeMap style `liberty`                      | No token (ADR-012). Dark basemap style still to choose (one-line change)                                                                                                             |

### 2.2 Containers (matches C4 Level 2, `docs/diagrams/c4-level2-container.mmd`, SAD Table 3.2)

| #   | Container (C4 L2 name)             | Technology                                      | Responsibility                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| --- | ---------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Mobile App (Citizen & Field Crew)  | **Flutter 3.50**                                | e-KYC capture (guided ID overlay, selfie), civic reporting, local image compression, SOS + foreground GPS service, crew work orders, in-app completion camera (gallery disabled), confirm/dispute/rate                                                                                                                                                                                                                                                                                                                    |
| 2   | Web Console (Dispatcher & Manager) | React 19.3 + MapLibre GL JS| Live SOS map (WSS), civic map, triage & assignment, call trigger + in-browser WebRTC audio (ADR-011), dispute review, analytics & heatmaps, configuration (departments, categories, zones, crews)                                                                                                                                                                                                                                                                                                                                                             |
| 3   | API Gateway                        | **Nginx 1.30**                                  | TLS termination, path routing (`/api/identity`, `/api/civic`, `/api/emergency`, `/ws/emergency`), WebSocket upgrade, rate limiting, body-size limits, serves Web Console static build                                                                                                                                                                                                                                                                                                                                     |
| 4   | Identity & e-KYC Service           | **Python 3.15 / FastAPI 0.163**                 | Sign-up, OTP (queued to worker), address pin + **synchronous** reverse geocoding (Nominatim, cached, 1 req/s; ADR-012), **KYC scan presigned URLs (`kyc-private`)**, KYC submission, JWT issuing (RS256, incl. `phone` claim), roles, profile, device tokens. No CV code here: OCR + face match run in the worker (`kyc.verify`)                                                                                                                                                                                                               |
| 5   | Civic Workflow Service             | **Python 3.15 / FastAPI 0.163**                 | Departments/categories/zones/crews config, nearby check, ticket intake → stream, ticket state machine, upvotes/subscribers, work orders, completion proof (50m geofence), ratings, disputes, analytics read endpoints, presigned URLs for civic media                                                                                                                                                                                                                                                                     |
| 6   | Emergency Realtime Service         | **Python 3.15 / FastAPI 0.163 + WebSockets**    | SOS intake (< 10 KB), **panic-audio presigned URL**, live GPS ingest (3s), dispatcher WebSocket feed, emergency lifecycle, FR-13 call trigger + WebRTC signalling relay over the existing WebSockets (ADR-011). **Writes only Redis**; every durable change is an event on `emergency.archive`; reads the `emergency` schema for history screens                                                                                                                                                                                                 |
| 7   | Background Worker                  | **Python 3.15** (Redis Streams consumer groups) | Consumers: `civic.intake` (Civic module), `kyc.verify` (**CV stack: OpenCV card/glyph pipeline + Arabic-Indic digit classifier for the National ID number (ADR-014), Tesseract `ara`+`eng` for name/address, `face_recognition` for face match**) + `notify.outbound` (Identity module: reads device tokens, sends OTP SMS through SMS Gateway for Android / FCM push with retry + circuit breaker), `emergency.archive` (Emergency module: **all** writes to the `emergency` schema, incl. `emergency_calls`); timers: `CLOSED_AUTO` after 72h (Civic), analytics materialized-view refresh every 5 min (Civic), **`reporter_phone` → NULL 90 days after closure (Emergency)**. One DB connection pool per module, each with its owner's DB user |
| 8   | Identity Database                  | **PostgreSQL 18**                               | `identity_db` — Identity service only, separate DB user                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| 9   | Operations Database                | **PostgreSQL 18 + PostGIS 3.6**                 | `citypulse_db` — schemas `civic` (Civic service) and `emergency` (Emergency service)                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| 10  | Realtime Store                     | **Redis 8.10**                                  | Streams (queues), Pub/Sub (live fan-out), GEO + TTL keys (live positions), trail buffers, intake receipts, idempotency keys, category cache. AOF `appendfsync everysec`                                                                                                                                                                                                                                                                                                                                                   |
| 11  | KYC Document Bucket                | **S3-compatible**                               | Bucket `kyc-private` — ID scans + selfies, SSE, 15-min presigned URLs; Identity service only                                                                                                                                                                                                                                                                                                                                                                                                                              |
| 12  | Media Bucket                       | **S3-compatible**                               | Bucket `media` with prefixes `civic-media/` (Civic) and `emergency-media/` (Emergency)                                                                                                                                                                                                                                                                                                                                                                                                                                    |

Containers 8+9 share one PostgreSQL server and 11+12 one storage server in the prototype (see Deployment view, SAD §3.5); they are drawn separately in C4 L2 because they are separate data stores with separate credentials (Constraint 1).

**Presigned URLs are signed locally** by the owning service with its storage credentials (no network call to storage), so C4 L2 has no service → bucket arrows. Only client ↔ bucket transfers and worker → KYC bucket (OCR read) touch storage.

**C4 modelling rule for queues:** Redis Streams are shown **implicitly** on dashed orange arrows between producer and consumer (stream name on the label), not as a hub container (per c4model.com "Queues and topics").

**External systems (M3, all free, no card — ADR-012/011):**
- **OpenFreeMap** vector tiles (called directly by Mobile App and Web Console, rendered with MapLibre) and **OSM Nominatim** reverse geocoding (Identity service, sync, cached).
- **SMS Gateway for Android** on one team phone: OTP SMS (via worker `notify.outbound`).
- **Firebase Cloud Messaging (FCM):** push notifications only (via worker).
- **Public STUN server:** ICE discovery for the FR-13 WebRTC call (no media passes through it).
  **Containerization:** Docker & Docker Compose (single-command `docker compose up` for M3).

**Ownership rule:** each service reads and writes only its own data. Worker consumers are code owned by exactly one service's module and touch only that service's data. No cross-service database access; services talk through REST (internal) or events. Cross-store user references are **logical** (UUID from JWT `sub`, no FK).

**Auth (ADR-008, Accepted):** Identity service signs JWTs (RS256) with its private key; all other services verify locally with the public key (cached JWKS), so the Emergency service keeps working if Identity is down. JWT claims include `sub`, `role`, `kyc_status` and **`phone`** so the Emergency service can store the caller's number with the alert for FR-13 without calling Identity. Consequences (in ADR-008 and R-06): phone number travels in the token (TLS only, 15-min access token, never logged) and `reporter_phone` is cleared 90 days after closure.

### 2.3 Components (FINAL — SAD Section 3.3, Figures 5–7, Tables 3.4–3.6; D5-1..D5-5 approved 2026-11-24)

**Layering (same in all three services; D5-5):** API Router & Auth Guard → Controllers (thin FastAPI routers, one OpenAPI tag each) → Domain components (no web code) → Adapters (only code that touches PostgreSQL, Redis or an external API).

**Conformance rules for M3 (import-linter, fail the build):**

- Controllers never import `sqlalchemy`, `asyncpg` or `redis`.
- Domain components never import `fastapi`.
- A worker module (`worker/civic`, `worker/identity`, `worker/emergency`) imports only its owner service's domain + adapter packages.
- No service package imports another service's package.
  | Service | Router/Guard | Controllers (= OpenAPI tags) | Domain | Adapters |
  |---|---|---|---|---|
  | Civic (Figure 5) | API Router & Auth Guard | Intake, Workflow, Feedback, Admin & Analytics, **Media (single upload-URL endpoint, D5-1)** | Ticket State Machine (SAD Table 1.3), Geo Rules | Event Publisher (Redis; **category cache 60 s TTL, no explicit clear, D5-2**), Civic Repository |
  | Emergency (Figure 6) | API Router & Auth Guard (REST + **WS first-frame auth, D6-5**) | SOS Intake Handler, Live Tracking Handler (WS; also listens to `emergency:dispatch` for status frames and the `4000` close, D7-4), Dispatcher Feed Hub (WS; **5 s signal-lost sweep, D6-9**),Lifecycle, Call (WebRTC signalling, ADR-011) | Emergency State Machine (SAD Table 1.4) | **Realtime Gateway = only Redis adapter (D5-4)**, History Reader (read-only PG) |
  | Identity (Figure 7) | API Router & Auth Guard | **Onboarding (sign-up + OTP + KYC, D5-3)**, Address, Session (incl. JWKS), Profile | Token Issuer | Geocoding Client (Nominatim), Job Publisher, Identity Repository |

Crypto Vault (AES-256-GCM + National ID HMAC) lives only in the worker's `kyc.verify` consumer (Identity module). Civic Figure 5 has 1 explained crossing; Figures 6 and 7 have 0.

---

## 3. Key Architectural Mechanisms

### A. Civic Intake: Two-Step with Spatial Deduplication (ADR-003)

1. **Sync pre-check (UX):** while on the map screen, the app calls `GET /api/civic/tickets/nearby?lat&lng&category_id`. If an open ticket exists within 30m, the app offers **Upvote**.
2. **Async submit:** `POST /api/civic/tickets` (with `Idempotency-Key`) → Civic service validates, `XADD civic.intake`, stores receipt `QUEUED` in Redis (24h TTL) and `civic:idem:{user_id}:{key}` → receipt, returns **`202 Accepted`** + `receipt_id`. Upvotes use the same endpoint with `upvote_ticket_id` (D6-6).
3. **Worker recheck (consistency):** the `civic.intake` consumer opens a transaction, takes an advisory lock on a geohash cell of the point, runs the 30m query below, then inserts a new ticket (`SUBMITTED`, `intake_receipt_id` = receipt, receipt → `ACCEPTED`) or adds an upvote (`ticket_subscribers` row, receipt → `MERGED`), and links the uploaded photo keys in `ticket_media`. `XACK` only after commit, so un-acked messages are redelivered (0 lost reports); the unique `intake_receipt_id` makes redelivery harmless.

```sql
SELECT id, status, upvote_count
FROM civic.tickets
WHERE category_id = :category_id
  AND status IN ('SUBMITTED','TRIAGED','ASSIGNED','EN_ROUTE','IN_PROGRESS',
                 'RESOLVED','DISPUTED_ESCALATED','REOPENED')
  AND ST_DWithin(
        location,
        ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
        30
      )
ORDER BY ST_Distance(location, ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography)
LIMIT 1;
```

### B. Emergency SOS, Live GPS Streaming & Archiving (WebSockets + Redis) (ADR-006)

- `POST /api/emergency/sos` (payload < 10 KB, `Idempotency-Key`) → Emergency service creates the alert `id` (UUID) and, in **one Redis `MULTI … EXEC` (D7-1)**, writes `emergency:alert:{id}` (incl. `reporter_phone` from the JWT `phone` claim), `GEOADD emergency:live`, `XADD emergency.archive` (event `ALERT_RECEIVED`), `PUBLISH emergency:dispatch`; returns receipt in < 500 ms.
- Panic "Immediate SOS / Unsure" = `priority P1`, `branch UNCLASSIFIED`. Optional 10s audio clip uploaded **after** the alert via presigned URL to `emergency-media/`, then linked to the alert (event `AUDIO_ATTACHED`).
- While moving, the app opens `WSS /ws/emergency/{id}/track` and sends GPS every 3s → `GEOADD emergency:live` + `SET emergency:pos:{id}` (15 s TTL, "signal lost" marker) + `RPUSH emergency:trail:{id}` (capped at 2,000 points) + `PUBLISH` to dispatcher consoles. Dispatcher feed: `WSS /ws/emergency/console` (Section 4).
- **Archive pipeline (D4-6, approved; FK race fixed 2026-11-24):** the Emergency service **never writes PostgreSQL**. Every durable change is an event on `emergency.archive`: `ALERT_RECEIVED`, `STATUS_CHANGED`, `AUDIO_ATTACHED`, `CALL_REQUESTED`, `CALL_STATUS`, `ALERT_CLOSED`. Each event carries:
  - `seq` (per-alert counter, `HINCRBY` on the alert hash), and
  - a compact **alert snapshot** (id, reporter, **reporter_phone + reporter_kyc_status in every snapshot**, branch, sub-type, priority, status, initial location, timestamps).
    The `emergency.archive` consumer handles each event in **one transaction**: (1) `INSERT … ON CONFLICT (id) DO UPDATE … WHERE emergencies.last_event_seq < :seq` on `emergencies` (so the parent row always exists before any child and older events never overwrite newer state); (2) the child write — `emergency_status_history` (unique `source_event_id` = stream entry id), `emergency_calls` upsert by call `id` (guarded by its own `last_event_seq`), or on `ALERT_CLOSED` reading `emergency:trail:{id}` and inserting `emergency_tracks` as one `LineString`, then deleting the trail key; (3) `XACK` after commit. Result: no FK race even when several workers in the consumer group process events of the same alert out of order, and every event is idempotent.
- **FR-13 call trigger (ADR-011, supersedes ADR-010):** console "Call" → `POST /api/emergency/{id}/call` (dispatcher only; from `RECEIVED` onward) → `202 {call_id}`, `CALL_REQUESTED` archived, `call.incoming` pushed to the citizen's `/track` socket via `emergency:dispatch`. SDP/ICE frames (`call.offer`, `call.answer`, `call.ice`, `call.hangup`) are relayed between `/ws/emergency/console` and `/ws/emergency/{id}/track` with sender checks; audio is peer-to-peer (DTLS-SRTP). Status RINGING → IN_PROGRESS → COMPLETED / NO_ANSWER (30 s or declined) / FAILED → `call.updated` + `CALL_STATUS`. `VOICE_PROVIDER=fake|webrtc`. The citizen's number is not used for the call and never reaches the console.
- **Retention (D4-7, approved):** worker timer (Emergency module) sets `emergencies.reporter_phone = NULL` 90 days after `closed_at`. The Redis alert hash (which also holds the phone) expires 24 h after a final state.
- **Ripples:** all applied in the final SAD (ADR-006/008 consequences, risk R-02, Section 4 interfaces, Figure 8 sequence).

### C. Direct-to-Storage Media Pipeline (Valet Key / Presigned URLs) (ADR-005)

1. Flutter compresses image locally (max `1920x1080`, 80% quality, ~400 KB).
2. App requests a 15-minute presigned `PUT` URL from the owning service (Identity → `kyc-private`; Civic → `media/civic-media/uploads/{user_id}/…` via the single `POST /api/civic/media/upload-urls` (D5-1); Emergency → `media/emergency-media/sos/{emergency_id}/…`); the service signs it locally.
3. App uploads binary directly to storage (API never buffers image bytes).
4. App sends JSON metadata + `file_key` to the owning service, which checks that the key's `{user_id}` matches the JWT `sub`.
5. Web Console loads before/after photos with presigned `GET` URLs issued by the Civic service.
6. Services never call storage, so missing uploads are found by the worker (`MEDIA_MISSING`, `UPLOAD_MISSING`; D7-3).

### D. e-KYC Background Verification

ID front/back + selfie uploaded to `kyc-private/{user_id}/{kyc_record_id}/…` → `POST /api/identity/kyc` → `XADD kyc.verify` → worker reads the National ID number with the OpenCV pipeline + digit classifier (ADR-014: 14 glyphs, confidence + structure check, else `REJECTED` / `ID_UNREADABLE`), reads name/address with Tesseract (best effort, never a reject reason), runs liveness/face match (distance ≤ 0.6) → normalises the number to ASCII digits and computes `national_id_hmac`; if a VERIFIED record with the same HMAC exists the attempt is `REJECTED` (duplicate identity) → encrypts National ID + OCR fields (AES-256-GCM) → writes `kyc_records`, sets `users.kyc_status` → push (FCM via `notify.outbound`) / app polls `GET /api/identity/kyc/status` → app refreshes tokens to get a `VERIFIED` claim (D7-2).

### E. Unified Ticket State Machine (SAD Table 1.3) & Emergency Lifecycle (SAD Table 1.4)

Receipt (Redis only, 24h TTL): `QUEUED` → `ACCEPTED` | `MERGED` | `FAILED`.

Civic ticket (Table 1.3, Figure 1): `SUBMITTED` → (`TRIAGED`) → `ASSIGNED` → `EN_ROUTE` → `IN_PROGRESS` → `RESOLVED` → `CLOSED_VERIFIED` | `DISPUTED_ESCALATED` | `CLOSED_AUTO` (72h, worker timer). `DISPUTED_ESCALATED` → `REOPENED` → `ASSIGNED`, or → `CLOSED_BY_MANAGER`. `SUBMITTED`/`TRIAGED` → `REJECTED`. `SUBMITTED` → `ASSIGNED` allowed (triage skipped).

- "Open" for 30m dedup: SUBMITTED, TRIAGED, ASSIGNED, EN_ROUTE, IN_PROGRESS, RESOLVED, DISPUTED_ESCALATED, REOPENED.
- Only the reporter confirms/disputes/rates; upvoters (`ticket_subscribers`, `source = UPVOTE`) only get notifications.
- `RESOLVED` requires an in-app camera photo with GPS within 50m of the pin (`ST_DWithin`), taken less than 10 min earlier.
- Every transition → `ticket_status_history`; illegal transitions → `409 Conflict` (`UPDATE … WHERE status = :expected`).
  Emergency (Table 1.4, Figure 2): `RECEIVED` → `ACKNOWLEDGED` → `DISPATCHED` → `ON_SCENE` → `CLOSED`; side exits `CANCELLED` (citizen, from RECEIVED/ACKNOWLEDGED, before dispatch) and `FALSE_ALARM` (dispatcher, from RECEIVED/ACKNOWLEDGED). Tracking active from `RECEIVED` until any final state. Unclassified panic SOS = P1, classified at `ACKNOWLEDGED`. Live state is validated in Redis; history archived via `emergency.archive`.

Diagrams: `docs/diagrams/state-ticket-lifecycle.puml` (Figure 1), `docs/diagrams/state-emergency-lifecycle.puml` (Figure 2).

---

## 4. Data Model (FINAL — SAD Section 3.6, Tables 3.13–3.19, Figures 13–15)

ERD sources: `docs/diagrams/data-erd-identity.puml`, `data-erd-civic.puml`, `data-erd-emergency.puml` (one per owner, D4-1). Notation: IE crow's foot; **PK**, **FK** (enforced), **UK**, **LR** = logical reference to `identity_db.users.id` (UUID from JWT `sub`, no cross-database FK), **ENC** = AES-256-GCM field, `*` = NOT NULL. All ids are UUID unless noted; all timestamps `TIMESTAMPTZ`; enums are PostgreSQL enum types.

> **Section 4 decisions applied 2026-11-24:** D6-3 `emergencies.reporter_kyc_status`; D6-7 dead-letter streams `<stream>.dlq`; D6-8 OTP SMS addressed by phone + `XDEL`; D6-10 idempotency value `{receipt_id, body_hash}`.

### 4.1 `identity_db` (Identity Database) — owner: Identity & e-KYC Service, DB user `identity_svc`

| Table               | Columns                                                                                                                                                                                                                                                                                                                                                                | Rules                                                                                                                                                                                    |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `users`             | `id` PK, `phone_number` UK\*, `full_name`\*, `password_hash`\*, `role`\* (CITIZEN/DISPATCHER/WORKER/MANAGER), `kyc_status`\* (UNVERIFIED/PENDING/VERIFIED/REJECTED), `phone_verified_at`, `home_lat` NUMERIC(9,6), `home_lng` NUMERIC(9,6), `address_details` JSONB (governorate, district, street, building, floor, apartment), `is_active`\*, `created_at`\*, `updated_at`\* | No PostGIS in this DB                                                                                                                                                                    |
| `kyc_records` (PII) | `id` PK, `user_id` FK\*, `status`\* (PENDING/VERIFIED/REJECTED), `national_id_encrypted` ENC, `national_id_hmac` (HMAC-SHA256), `ocr_fields_encrypted` ENC, `id_front_key`\*, `id_back_key`\*, `selfie_key`\*, `face_match_score` NUMERIC(4,3), `liveness_passed`, `rejection_reason`, `submitted_at`\*, `verified_at`                                                       | **D4-5:** unique partial index on `national_id_hmac WHERE status='VERIFIED'` (one National ID → one account). Many attempts per user, at most one VERIFIED (partial unique on `user_id`) |
| `device_tokens`     | `id` PK, `user_id` FK\*, `fcm_token` UK\*, `platform`\* (ANDROID/IOS), `updated_at`\*                                                                                                                                                                                                                                                                                      | Read by `notify.outbound`                                                                                                                                                                |
| `refresh_tokens`    | `id` PK, `user_id` FK\*, `token_hash` UK\*, `expires_at`\*, `revoked_at`, `created_at`\*                                                                                                                                                                                                                                                                                   | Hash only                                                                                                                                                                                |
| `otp_attempts`      | `id` PK, `phone_number`\*, `purpose`\* (SIGNUP/LOGIN/RESET), `code_hash`\*, `attempt_count`\*, `expires_at`\*, `consumed_at`, `created_at`\*                                                                                                                                                                                                                                 | No FK (sent before the user row exists)                                                                                                                                                  |
| `audit_log`         | `id` BIGINT PK, `actor_id` FK→users (nullable), `action`\*, `target_type`\*, `target_id`, `ip_address` INET, `details` JSONB, `created_at`\*                                                                                                                                                                                                                             | Insert-only; every presigned GET of a KYC document is logged                                                                                                                             |

### 4.2 `citypulse_db.civic` — owner: Civic Workflow Service, DB user `civic_svc`

| Table                            | Columns                                                                                                                                                                                                                                      | Rules                                                                                                                                                                                    |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `departments` (config, **D4-2**) | `id` SMALLINT PK, `code` UK\*, `name`\*, `is_active`\*, `created_at`\*                                                                                                                                                                           | Adding a department = one `INSERT` (QA 5.5, ADR-009)                                                                                                                                     |
| `categories` (config)            | `id` SMALLINT PK, `department_id` FK\*, `code` UK\*, `name`\*, `sla_hours`\*, `sort_order`\*, `is_active`\*                                                                                                                                        | 5 seeded: Roads & Pavement, Street Lighting, Water & Sewage, Waste Management, Parks & Public Property. Cached in Redis `civic:categories` with a **60 s TTL, no explicit clear (D5-2)** |
| `zones` (config)                 | `id` INT PK, `name`\*, `boundary` GEOGRAPHY(Polygon) GiST\*, `is_active`\*                                                                                                                                                                     | `tickets.zone_id` from `ST_Within`                                                                                                                                                       |
| `crews`                          | `id` INT PK, `zone_id` FK\*, `department_id` FK\*, `name`\*, `is_active`\*                                                                                                                                                                       |                                                                                                                                                                                          |
| `crew_members`                   | (`crew_id` FK, `user_id` LR) PK, `display_name`\* (snapshot), `is_lead`\*, `joined_at`\*                                                                                                                                                       |                                                                                                                                                                                          |
| `tickets`                        | `id` PK, `intake_receipt_id` UK\*, `reporter_id` LR\*, `category_id` FK\*, `zone_id` FK, `severity`\* DEFAULT 'MEDIUM' (set by triage; D-M3-24), `status`\*, `location` GEOGRAPHY(Point) GiST\*, `landmark_text`, `upvote_count`\*, `created_at`\*, `updated_at`\*, `resolved_at`, `closed_at` | Unique receipt = idempotent intake                                                                                                                                                       |
| `ticket_subscribers`             | (`ticket_id` FK, `user_id` LR) PK, `source`\* (REPORTER/UPVOTE), `created_at`\*                                                                                                                                                                | PK blocks double upvotes                                                                                                                                                                 |
| `ticket_media`                   | `id` PK, `ticket_id` FK\*, `work_order_id` FK, `media_type`\* (INITIAL/COMPLETION/DISPUTE), `storage_key` UK\*, `capture_location` GEOGRAPHY(Point), `captured_at`, `uploaded_by` LR\*, `created_at`\*                                           | 1–3 INITIAL per ticket; COMPLETION within 50 m                                                                                                                                           |
| `work_orders`                    | `id` PK, `ticket_id` FK\*, `crew_id` FK\*, `assigned_by` LR\*, `status`\* (ACTIVE/COMPLETED/CANCELLED), `assigned_at`\*, `completed_at`                                                                                                          | Partial unique: one ACTIVE per ticket                                                                                                                                                    |
| `ticket_status_history`          | `id` BIGINT PK, `ticket_id` FK\*, `from_status`, `to_status`\*, `actor_id` LR (NULL = system timer), `actor_role`\*, `reason`, `changed_at`\*                                                                                                    | Insert-only                                                                                                                                                                              |
| `ratings`                        | `id` PK, `work_order_id` FK UK\*, `rated_by` LR\*, `speed_rating`\* CHECK 1–5, `quality_rating`\* CHECK 1–5, `comment`, `created_at`\*                                                                                                           | One per work order                                                                                                                                                                       |
| `disputes`                       | `id` PK, `work_order_id` FK UK\*, `photo_media_id` FK→ticket_media\*, `raised_by` LR\*, `reason`\*, `status`\* (OPEN/ACCEPTED/REJECTED), `decided_by` LR, `decision_reason`, `created_at`\*, `decided_at`                                          | One per work order                                                                                                                                                                       |
| `audit_log`                      | `id` BIGINT PK, `actor_id` LR, `action`\*, `target_type`\*, `target_id`, `details` JSONB, `created_at`\*                                                                                                                                       | Insert-only                                                                                                                                                                              |
| Views                            | `mv_defect_heatmap`, `mv_response_times` (materialized)                                                                                                                                                                                      | Refreshed every 5 min `CONCURRENTLY` by worker timer                                                                                                                                     |

### 4.3 `citypulse_db.emergency` — owner: Emergency Realtime Service. Logins (D8-5): `emergency_svc` = SELECT only (Emergency service History Reader); `emergency_archive` = read/write, used only by the worker's `emergency.archive` consumer and the 90-day purge timer

| Table                                 | Columns                                                                                                                                                                                                                                                                                                                                                                                                                                                | Rules                                                                                                                                        |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `emergencies`                         | `id` PK (= Redis alert id), `reporter_id` LR\*, `reporter_phone` (nullable, never in API responses), `reporter_kyc_status`\* (from JWT `kyc_status`; **D6-3**: SOS allowed for any KYC status), `branch`\* (POLICE/AMBULANCE/FIRE/UNCLASSIFIED), `sub_type`, `priority`\*, `status`\*, `initial_location` GEOGRAPHY(Point)\*, `audio_key`, `handled_by` LR, `last_event_seq`\*, `created_at`\*, `acknowledged_at`, `dispatched_at`, `on_scene_at`, `closed_at` | Upserted from the snapshot on **every** archive event; guarded by `last_event_seq`. `reporter_phone` → NULL 90 days after `closed_at` (D4-7) |
| `emergency_status_history` (**D4-3**) | `id` BIGINT PK, `emergency_id` FK\*, `source_event_id` UK\* (stream entry id), `from_status`, `to_status`\*, `actor_id` LR, `changed_at`\*                                                                                                                                                                                                                                                                                                                 | Insert-only, idempotent                                                                                                                      |
| `emergency_tracks`                    | `emergency_id` PK+FK, `trail` GEOGRAPHY(LineString) GiST\*, `point_count`\*, `started_at`\*, `ended_at`\*                                                                                                                                                                                                                                                                                                                                                  | Built from `emergency:trail:{id}` on `ALERT_CLOSED`                                                                                          |
| `emergency_calls`                     | `id` PK (created by Emergency service), `emergency_id` FK\*, `dispatcher_id` LR\*, `twilio_call_sid` UK, `status`\* (QUEUED/RINGING/IN_PROGRESS/COMPLETED/FAILED/NO_ANSWER), `last_event_seq`\*, `requested_at`\*, `answered_at`, `ended_at`, `duration_sec`                                                                                                                                                                                               | Written via CALL_REQUESTED/CALL_STATUS archive events. M3: twilio_call_sid stays NULL (column kept, no migration change; tech debt for M4)                                                                               |
| `audit_log`                           | same shape as civic                                                                                                                                                                                                                                                                                                                                                                                                                                    | Dispatcher actions                                                                                                                           |

### 4.4 Realtime Store (Redis) keyspace (SAD Table 3.18)

| Key / stream                                                                                    | Type          | Owner                                           | Lifetime                      | Purpose                                                                        |
| ----------------------------------------------------------------------------------------------- | ------------- | ----------------------------------------------- | ----------------------------- | ------------------------------------------------------------------------------ |
| `civic.intake` / group `civic-workers`                                                          | Stream        | Civic                                           | `MAXLEN ~100000`              | Reports **and upvotes (D6-6)** awaiting 30 m recheck                           |
| `kyc.verify` / `kyc-workers`                                                                    | Stream        | Identity                                        | trimmed                       | OCR + face match                                                               |
| `emergency.archive` / `archive-workers`                                                         | Stream        | Emergency                                       | trimmed                       | Durable emergency events (snapshot + `seq`)                                    |
| `notify.outbound` / `notify-workers`                                                            | Stream        | Identity (consumer); all three services produce | trimmed                       | SMS / push by `user_id`; **OTP SMS by phone number, `XDEL` after send (D6-8)** |
| `civic.intake.dlq`, `kyc.verify.dlq`, `emergency.archive.dlq`, `notify.outbound.dlq` (**D6-7**) | Stream        | owner of main stream                            | 7 days, `MAXLEN ~10000`       | Messages that failed 5 deliveries; inspect + replay                            |
| `civic:receipt:{receipt_id}`                                                                    | Hash          | Civic                                           | 24 h                          | QUEUED/ACCEPTED/MERGED/FAILED                                                  |
| `civic:idem:{user_id}:{key}`                                                                    | String        | Civic                                           | 24 h                          | Idempotency for `POST /tickets`; value `{receipt_id, body_hash}` (D6-10)       |
| `civic:categories`                                                                              | String (JSON) | Civic                                           | **60 s (D5-2)**               | Category cache                                                                 |
| `emergency:idem:{user_id}:{key}`                                                                | String        | Emergency                                       | 24 h                          | Idempotency for `POST /sos`; value `{emergency_id, body_hash}` (D6-10)         |
| `emergency:alert:{id}`                                                                          | Hash          | Emergency                                       | 24 h after final state        | Live alert incl. phone, `reporter_kyc_status`, `seq` counter, active call id        |
| `emergency:live`                                                                                | GEO           | Emergency                                       | member removed at final state | Latest positions                                                               |
| `emergency:pos:{id}`                                                                            | String        | Emergency                                       | 15 s TTL                      | "Signal lost" detection                                                        |
| `emergency:trail:{id}` (**D4-4**)                                                               | List          | Emergency                                       | deleted after archiving       | Full trail, capped 2,000 points                                                |
| `emergency:dispatch`                                                                            | Pub/Sub       | Emergency                                       | not stored                    | Console fan-out                                                                |

### 4.5 Object storage (SAD Table 3.19)

| Bucket / prefix              | Key pattern                                                             | Owner     | Retention                                           |
| ---------------------------- | ----------------------------------------------------------------------- | --------- | --------------------------------------------------- |
| `kyc-private`                | `{user_id}/{kyc_record_id}/id_front.jpg` · `id_back.jpg` · `selfie.jpg` | Identity  | Deleted 30 days after the account is deleted (D9-4) |
| `media` / `civic-media/`     | `uploads/{user_id}/{uuid}.jpg`                                          | Civic     | While ticket exists                                 |
| `media` / `emergency-media/` | `sos/{emergency_id}/audio.m4a`                                          | Emergency | While emergency record exists                       |

### 4.6 Integrity rules

- Strong consistency inside one owner (single PostgreSQL transaction; advisory lock on geohash cell for the 30 m recheck).
- Eventual consistency between owners (Redis Streams, at-least-once); every consumer idempotent (`intake_receipt_id` UK, `emergencies.id` + `last_event_seq`, `source_event_id` UK, KYC status check).
- No distributed transactions; failed jobs end as FAILED with user notification.
- Encryption: disk-level on DB/storage servers, AES-256-GCM fields for National ID + OCR, TLS everywhere; HMAC key and AES key held only by the worker's Identity module (Docker secrets).

---

## 5. Diagrams Index & Tooling

### 5.1 Tooling (changed 2026-11-24)

- **C4 diagrams (L1, L2, L3): Mermaid `.mmd`** using `flowchart TB` with `classDef` shapes, subgraphs (system/container boundary, client apps, object storage) and an in-diagram **Legend** built from real sample shapes and sample arrows. (Structurizr DSL dropped: its auto-layout tangled the L2 lines.)
  - Every arrow: verb phrase + `[protocol/technology]`; one-way, initiator → receiver.
  - Element labels: **Name**, _[Type: technology]_, short description.
  - Styles: person = dark-blue stadium; container = blue box; **component = light-blue box**; worker = double-sided box; gateway = hexagon; database = cylinder; in-memory store = red cylinder; bucket = parallelogram; external system = grey; **PII container = thick red border**; solid grey = sync, **dashed orange = Redis Streams**, **dotted green = presigned URL transfer**.
  - Layout tricks: `A <-->|"label"| B` + `linkStyle n marker-end:none` gives an arrow into A while keeping A above B (used for worker → data stores) so lines stay straight.
  - **Validation:** render with `mmdc` (mermaid-cli 12.2) and check crossings (L1 = 0, L2 = 1 hop). L3: rendered with mmdc and edge crossings counted geometrically from the SVG paths.
- **Deployment diagram (changed 2026-11-25): Mermaid `.mmd`** (`deployment.mmd`), same notation as C4 plus UML deployment stereotypes in labels (`<<device>>`, `<<execution environment>>`, `<<container>>`, `<<managed service>>`, `<<artifact>>`); dashed frames for client devices, Docker networks `edge`/`backend` and External services; cylinders = containers with volumes; clouds = managed/external services; horizontal Legend at the bottom (`direction TB` inside Legend + `ST ~~~ Legend`). Render-checked with `mmdc`: 0 crossings. (PlantUML version retired: its arrows were tangled on the team's renderer.)
- **UML (state, sequence, ERD): PlantUML `.puml`** with `legend right`.
- **Layout-quality rule (all diagrams):** explicit directions, short labels, wide spacing, side end-nodes, no notes attached to elements, legend clear of arrows; labelled PlantUML diagrams use `polyline` (Graphviz `ortho` cannot place edge labels). ERDs have unlabelled relationship lines, so they use `ortho`.

### 5.2 Repository layout

- `docs/diagrams/` — M2 sources (6 `.mmd` + 9 `.puml`) and rendered PNGs.
- `docs/reference/CityPulse-Context-(C4level1)-Diagram.drawio.xml` — **M1 historical archive** (superseded by `c4-level1-context.mmd`).
- `docs/api/` (M3) — generated `openapi-identity.json`, `openapi-civic.json`, `openapi-emergency.json`, checked against SAD Tables 4.3–4.5.

### 5.3 Index (SAD section order; captions as in the PDF)

| Figure | SAD §       | Caption                                                                         | File                                                                       | Status                                                                               |
| ------ | ----------- | ------------------------------------------------------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| 1      | 1.4         | [State] Civic ticket lifecycle (UML state machine)                              | `state-ticket-lifecycle.puml`                                              | Done                                                                                 |
| 2      | 1.4         | [State] Emergency SOS lifecycle (UML state machine)                             | `state-emergency-lifecycle.puml`                                           | Done                                                                                 |
| 3      | 3.1         | [System Context] CityPulse (C4 Level 1)                                         | `c4-level1-context.mmd`                                                    | Done; **updated to ADR-011..014 (P7-05)**                                             |
| 4      | 3.2         | [Container] CityPulse (C4 Level 2)                                              | `c4-level2-container.mmd`                                                  | Done; **updated to ADR-011..014 (P7-05)**                                                                                 |
| 5      | 3.3.1       | [Component] Civic Workflow Service (C4 Level 3)                                 | `c4-level3-civic.mmd`                                                      | Done (1 explained crossing)                                                          |
| 6      | 3.3.2       | [Component] Emergency Realtime Service (C4 Level 3)                             | `c4-level3-emergency.mmd`                                                  | Done; **in-app call, no Twilio (P7-05)**                                                                                 |
| 7      | 3.3.3       | [Component] Identity & e-KYC Service (C4 Level 3)                               | `c4-level3-identity.mmd`                                                   | Done; **Nominatim + digit classifier (P7-05)**                                                                                 |
| 8      | 3.4.1       | [Dynamic] SOS, live tracking, dispatcher handling (QA 5.1)                      | `seq-sos-live-tracking.puml`                                               | Done; **WebRTC call over the WebSockets, re-rendered (P7-05)**                     |
| 9      | 3.4.2       | [Dynamic] Civic report, 30 m check, queued intake (QA 5.2 = peak-load scenario) | `seq-civic-report-dedup.puml`                                              | Done                                                                                 |
| 10     | 3.4.3       | [Dynamic] One-time e-KYC onboarding (QA 5.3, 5.4)                               | `seq-ekyc-onboarding.puml`                                                 | Done; **SMS gateway + digit classifier (P7-05)**                                                                                 |
| 11     | 3.4.4       | [Dynamic] Repair, completion proof, feedback loop                               | `seq-repair-feedback-loop.puml`                                            | Done                                                                                 |
| 12     | 3.5         | [Deployment] Demo environment (Docker Compose on the presenter laptop)          | `deployment.mmd`                                                           | Done (P7-05): presenter laptop, MinIO, one-shot jobs, optional tunnel, externals per ADR-012 (ADR-013) |
| 13–15  | 3.6.3–3.6.5 | [Data View] identity_db / civic / emergency ERDs                                | `data-erd-identity.puml`, `data-erd-civic.puml`, `data-erd-emergency.puml` | Done; **refreshed from the Alembic migrations (P7-05; 13 differences fixed incl. `reporter_kyc_status`, `severity` default)** |
| M4 1.1 | M4 1.2      | [ATAM] CityPulse utility tree (Mermaid flowchart, legend)                       | `m4-utility-tree.mmd` (PNG `png/m4-utility-tree.png`)                      | Done (M4, 2026-12-16)                                                                |

---

## 6. ADR Register (SAD Section 5)

| ADR     | Title                                                                                   | Status                     | Notes                                                                                                                                                                                      |
| ------- | --------------------------------------------------------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ADR-001 | Service-based architecture with event-driven paths                                      | Accepted                   | Refined 25 Nov: single-VM Compose deployment; deployment host refined by ADR-013 (presenter laptop)                                                                                         |
| ADR-002 | Redis Streams (not RabbitMQ) for async intake & background jobs                         | Accepted                   | D6-7: dead-letter streams                                                                                                                                                                  |
| ADR-003 | Two-step civic intake (sync nearby check + async 202 + transactional recheck)           | Accepted                   | `intake_receipt_id` UK; D6-6 (upvotes queued too)                                                                                                                                          |
| ADR-004 | Isolate e-KYC PII in separate database with AES-256-GCM field encryption                | Accepted                   | Rejected: A. `users` table in the shared operations DB with encrypted columns; B. external e-KYC vendor. HMAC blind index (D4-5); KYC images deleted 30 days after account deletion (D9-4) |
| ADR-005 | Direct-to-storage uploads via presigned URLs + client-side compression                  | Accepted                   | Key embeds uploader id; single civic upload-URL endpoint (D5-1); worker detects missing uploads (D7-3)                                                                                     |
| ADR-006 | WebSockets + Redis GEO/Pub/Sub for live tracking                                        | Accepted                   | Trail list + archive-only writes (D4-4, D4-6)                                                                                                                                              |
| ADR-007 | Nginx as API Gateway                                                                    | Accepted                   | D6-1 (no path versioning), D6-4 (problem+json for Nginx errors), SOS exempt from IP rate limit, serves Web Console                                                                         |
| ADR-008 | Stateless JWT (RS256) verified locally per service; JWT carries `phone` claim for FR-13 | Accepted                   | 90-day `reporter_phone` purge (D4-7); D6-2 (token TTLs), D6-5 (WS first-frame auth), D7-2 refresh after KYC VERIFIED                                                                       |
| ADR-009 | Data-driven configuration tables (departments + categories)                             | Accepted                   | `departments` table (D4-2); 60 s category cache (D5-2)                                                                                                                                     |
| ADR-010 | FR-13 call as a two-leg Twilio Conference bridge                                        | Superseded by ADR-011 (1 Dec 2026) | Refines ADR-006/008; trial blocks `<Dial><Number>`; `VOICE_PROVIDER` fake/twilio; see `docs/adr/ADR-010-fr13-twilio-conference-bridge.md`                                                  |
| ADR-011 | FR-13 call as in-app WebRTC voice call, signalling over existing WebSockets | Accepted (1 Dec 2026, M3) | Supersedes ADR-010; refines ADR-006; Twilio webhook removed |
| ADR-012 | Zero-card providers: SMS Gateway for Android, OpenFreeMap + MapLibre, Nominatim | Accepted (1 Dec 2026, M3) | Replaces Twilio SMS + Mapbox (D-M3-5) |
| ADR-013 | Laptop-hosted environments: no cloud VM or shared dev server; MinIO everywhere | Accepted (1 Dec 2026, M3) | Refines D8-1 / ADR-001 deployment; replaces D-M3-2 |
| ADR-014 | National ID number read by a dedicated Arabic-Indic digit classifier, not Tesseract | Accepted (4 Dec 2026, M3) | P0-03 spike: Tesseract read 0/6 numbers, segmentation 6/6; refines SAD §3.4.3, R-07, ADR-004 HMAC input; no interface change. **Amendment 1 (7 Dec 2026):** HOG + pixels → PCA → k-NN on OpenCV core + numpy (no `cv2.ml`); selfie-copy guard. Face match: distance ≤ 0.6 (stored score ≥ 0.400) |

---

## 7. Interfaces (FINAL — SAD Section 4; D6-1..D6-10 approved 2026-11-24)

- **REST:** `/api/identity` (Onboarding, Address, Session, Profile), `/api/civic` (Intake, Workflow, Feedback, Admin & Analytics, Media), `/api/emergency` (SOS Intake, Lifecycle, Call). One OpenAPI tag per L3 controller. JSON `snake_case`, UUID ids, UTC ISO 8601, `{lat, lng}`. FR column in Tables 4.3–4.5.
- **Key paths:** `POST /api/identity/otp/request`, `POST /api/identity/signup`, `POST /api/identity/kyc/upload-urls`, `POST /api/identity/kyc`, `GET /api/identity/.well-known/jwks.json`; `GET /api/civic/tickets/nearby`, `POST /api/civic/tickets` (202 + receipt), `GET /api/civic/receipts/{id}`, `POST /api/civic/media/upload-urls`, `POST /api/civic/work-orders/{id}/completion`; `POST /api/emergency/sos`, `POST /api/emergency/{id}/acknowledge|dispatch|on-scene|close|false-alarm|cancel`, `POST /api/emergency/{id}/call`, `GET /api/emergency/active`.
- **Repair loop paths (SAD Table 4.4, FR-09..12):** `POST /api/civic/tickets/{id}/triage` · `/reject` · `/assignments` (`201 {work_order}`; `409 ACTIVE_WORK_ORDER_EXISTS`, `422 CREW_INACTIVE`); `GET /api/civic/work-orders/mine?lat&lng`; `POST /api/civic/work-orders/{id}/status` (`START_TRAVEL|START_WORK`; `403 NOT_ASSIGNED_CREW`); `POST /api/civic/work-orders/{id}/completion` (`422 OUTSIDE_GEOFENCE {distance_m}`, `422 PHOTO_TOO_OLD`); `POST /api/civic/tickets/{id}/confirmation` (`{speed_rating, quality_rating, comment?}` → `201`); `POST /api/civic/tickets/{id}/disputes` (`409 DISPUTE_EXISTS`); `GET /api/civic/disputes?status=OPEN`; `POST /api/civic/disputes/{id}/decision` (`409 DISPUTE_ALREADY_DECIDED`).
- **Admin & Analytics paths (SAD Table 4.4, MANAGER only):** config CRUD `GET/POST/PATCH /api/civic/departments`, `/categories`, `/zones`, `/crews`, `/crews/{id}/members` (no deletes; `is_active = false`; GET `/categories` open to all roles) (QA 5.5, ADR-009). **FR-14 analytics:** `GET /api/civic/analytics/heatmap?category_id&from&to&bbox` → GeoJSON FeatureCollection of grid cells with `open_count` (from `mv_defect_heatmap`); `GET /api/civic/analytics/response-times?group_by=crew|category&from&to` → `{rows: [{group, p50_minutes, p90_minutes, count}]}` (from `mv_response_times`); `GET /api/civic/analytics/crew-ratings?from&to` → `{rows: [{crew_id, avg_speed, avg_quality, count}]}` (from `ratings`). Same three paths in SAD Table 6.3 (FR-14 row).
- **WebSockets:** `/ws/emergency/{id}/track` (gps every 3 s, `gps_batch` after reconnect, ack every 5) and `/ws/emergency/console` (`alert.new`, `alert.updated` with `seq`, `position`, `signal.lost`, `call.updated`). First-frame `auth` (D6-5); FR-13 signalling frames call.incoming / call.offer / call.answer / call.reject / call.ice / call.hangup / call.connected (ADR-011)
- **Streams:** entry fields `type, v, producer, trace_id, occurred_at, data`; types `civic.report.submitted`, `kyc.submitted`, `notify.sms`, `notify.push`, emergency archive events.
- **Errors:** RFC 9457 problem+json + `code`, `trace_id`, `retryable` (D6-4); async failures via receipt FAILED / KYC REJECTED codes; SOS `503` → direct-dial screen.
- **OpenAPI:** FastAPI generates OpenAPI 3.1 per service at `/api/<service>/openapi.json`; SAD §4.9 has the civic-intake excerpt.
- **Rule (D7-3):** services never call storage, so missing uploads are found by the worker (`UPLOAD_MISSING` for KYC, `MEDIA_MISSING` for civic); a missing SOS audio clip shows as "audio not available". No `*_UPLOAD_MISSING` HTTP errors.
- **SOS fallback screen numbers:** 122 Police, 123 Ambulance, 180 Fire (team-confirmed).
- **Dynamic view rules (D7, approved 2026-11-25):** D7-1 SOS intake writes in one Redis `MULTI … EXEC` · D7-2 app refreshes tokens after a `VERIFIED` KYC result · D7-3 worker detects missing uploads · D7-4 Live Tracking Handler listens to `emergency:dispatch` · D7-5 Gateway + Auth Guard omitted from sequence diagrams.
- **Approved:** D6-1 no path version · D6-2 access 15 min / refresh 30 d rotating · D6-3 SOS for any KYC status + `reporter_kyc_status` · D6-4 problem+json · D6-5 WS first-frame auth · D6-6 upvotes via queued `POST /tickets` · D6-7 `.dlq` streams after 5 deliveries · D6-8 OTP SMS by phone + `XDEL` · D6-9 Feed Hub 5 s signal-lost sweep · D6-10 idempotency body hash.

---

## 8. Deployment (FINAL — SAD Section 3.5, Figure 12 `deployment.mmd`, Tables 3.9–3.12; D8-1..D8-8 approved 2026-11-25)

| Environment | Host | Storage | Gateway | Notes |
|---|---|---|---|---|
| Local | Developer laptop, Docker Desktop (8 GB RAM to Docker) | `minio` (9000 published) | HTTP `localhost:8080` | Default. Same seed manifest on every laptop. `SMS_PROVIDER=console`, `VOICE_PROVIDER=fake`, `PUSH_PROVIDER=log`, `GEOCODER_PROVIDER=fake|nominatim`; Android via `adb reverse` |
| Demo (ADR-013) | Presenter laptop (Moaz; Shahd backup), `compose.yaml` + `compose.demo.yaml` | `minio` | HTTP on laptop/LAN IP; optional HTTPS via Cloudflare Quick Tunnel (`tunnel` profile) | Live providers: SMS gateway, FCM, WebRTC, Nominatim. Devices on the same Wi-Fi/hotspot |

- **Containers (Compose services):** `gateway` (nginx:1.30, host port **8080** → 80; serves the Web Console static build from P7; networks `edge` + `backend`), `identity`, `civic`, `emergency`, `worker` (all `python:3.15-slim` base; worker adds the `cv` extra + Tesseract `ara`/`eng`), `postgres` (postgis/postgis:18-3.6, volume `pgdata`, DBs `identity_db` + `citypulse_db`), `redis` (redis:8.10, AOF, volume `redisdata`, password from secret file), `minio` (`pgsty/minio`, all environments, host port 9000 for presigned transfers) + one-shot `minio-init` (`pgsty/mc`: buckets + server-wide CORS), one-shot `migrate-identity|civic|emergency` and `seed` (profile `migrations`, filled in P1-01/P1-02), optional `tunnel` (profile `tunnel`, demo only).
- **Networks:** `edge` (gateway) and `backend` (gateway, services, worker, postgres, redis). Not `internal: true`, because services need outbound HTTPS (Nominatim, SMS gateway, FCM, STUN). Postgres and Redis publish no ports.
- **DB logins (D8-5):** `identity_svc`, `civic_svc`, `emergency_svc` (SELECT only, History Reader), `emergency_archive` (read/write, archive consumer only).
- **Secrets per container (as built in P0-01):** JWT private + public → identity (public also → civic, emergency); AES-256 + HMAC keys → worker; FCM service account (`infra/secrets/fcm-service-account.json` → secret `fcm_service_account`) → worker; SMS gateway URL/user/password → worker only (env from the local, never-committed `.env`); MinIO creds → identity, civic, emergency, worker (**root creds for M3; per-service scoped MinIO users = proposed hardening, see §12**); one DB password file per login. All files generated by `make keys` into `infra/secrets/` (gitignored), mounted as Docker secrets at `/run/secrets/<name>` in local and demo alike.
- **Availability:** `restart: unless-stopped`; health checks (`GET /healthz` on :8000, not routed by gateway; `pg_isready`; `redis-cli ping`); `depends_on: condition: service_healthy`; nightly `pg_dump` kept 7 days (D8-4).
- **Scaling (later, M4):** `--scale worker=N` (consumer groups split work); Emergency service can run several copies (Pub/Sub reaches all). Prototype = 1 copy each.

---

## 9. ADRs, Traceability, Risks (FINAL — SAD Sections 5–7; D9-1..D9-4 approved 2026-11-25)

- **ADRs (D9-1, D9-3):** nine ADRs, ADR-001..ADR-009, all Accepted, Appendix A template (Nygard format [4]). No separate deployment ADR (single-VM Compose deployment recorded as an ADR-001 refinement; gateway hosting under ADR-007). Deciders: Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif), named once in the Section 5 intro and as "Group 7SE2" per record. Dates: ADR-001..007 and 009 on 23 Nov 2026; ADR-008 on 24 Nov 2026; refinements 24–25 Nov 2026.
- **Traceability:** Table 6.1 QA 5.1–5.5 → elements, tactics, ADRs, figures/tables, M3 test; Table 6.2 ASR-01..05; Table 6.3 FR-01..14 → service/components, endpoints, data, figure (FR-14 row: `GET /analytics/heatmap`, `GET /analytics/response-times`, `GET /analytics/crew-ratings`, matching Table 4.4).
- **QA 5.3 reading (D9-2):** M1 "all unauthenticated requests return 403" is read as "every unauthorized request is refused". HTTP-standard codes kept: API `401` for missing/invalid token, `403` for wrong role, storage `403` for direct bucket access. Stated in Table 6.1.
- **KYC image retention (D9-4):** `kyc-private` objects deleted 30 days after account deletion (SAD Table 3.19, §4.5 above, ADR-004).
- **Risks R-01..R-12:** single PostgreSQL, Redis only live copy, single VM, Python 3.15 CV wheels, Flutter Material deprecation, phone in JWT + manual key rotation, Arabic OCR accuracy vs QA 5.4, stream trimming during long worker outage (~5.5 h at peak), CGNAT vs IP limits, Twilio trial limits, mock GPS on completion photos (**R-11**, Medium/Medium, FR-10: in-app camera only; photo < 10 min old; Android app rejects mock locations when the system reports them; citizen dispute catches fake fixes), scope/schedule.
- **M3 risk updates:** R-03 (single VM) → single demo laptop (R-M3-8, ADR-013); R-04 (Python 3.15 CV wheels) **closed** by P0-03; R-07 (Arabic OCR) **re-scoped by ADR-014** — Tesseract cannot read the Arabic-Indic number (0/6), the digit classifier must reach 6/6 on the synthetic cards in P2-02, first-try rate measured in P7-03; R-10 (Twilio trial) closed by ADR-011/012; new R-M3-6 (single SMS phone / public geocoder), R-M3-7 (WebRTC NAT), R-M3-8 (single demo laptop). O-03 (Twilio Voice to Egyptian numbers) closed.
- **Assumptions A-01..A-05; Open issues O-01..O-03** (provider choice, QA 5.1 load numbers, Twilio Voice to Egyptian numbers).
- **M3 QA evidence plan (from Table 6.1):** k6 on `POST /sos` + WS timing (5.1); k6 300 reports/min + kill worker mid-run (5.2); 401/403/bucket/dump checks (5.3); timed sign-up sessions + OCR first-try rate (5.4); timed "Park Maintenance" department add under load, no restarts (5.5).

---

## 10. M2 final status & SAD map (2026-11-25)

- **PDF text source:** `claude/M2_Refine_Section1_DRAFT.md`, `…Section2…`, `…Section3_1_3_3…`, `…Section3_4_3_6…`, `…Section4…`, `…Section5…`, `…Section6_7…` (all team-approved). Older `M2_*_FINAL.md` files are history only.
- **Front/back matter:** `claude/M2_Final_Assembly.md` — cover, contribution table, list of figures (1–15) and tables (45 numbered), cross-reference check, IEEE references [1]–[15] with citation spots, submission checklist.
- **Refinement-pass restorations** (approved content that had dropped out of the uploaded SAD): C-09 change-log row; Table 2.2 "fit for 5 people" row; §2.3 team split; §2.4 version note; Table 3.3; Figure 1–15 captions + sources; L3 and endpoint "Requirements/FR" columns; §3.6 latest content (60 s cache, `emergency_archive` login, 30-day KYC retention, Lifetime column, §3.6.8); §4.9 OpenAPI excerpt; §5 intro with deciders.
- **Consistency re-check (2026-11-25, 14:00):** Table 4.4 already contains the three `/analytics/*` rows in the refined Section 4, `M2_Section4_FINAL.md` and the uploaded SAD, so Sections 4 and 6 agree (no PDF change needed). ADR-004 alternatives in the study guide now match Section 5 word for word. State tables: refined numbering 1.3 (civic) / 1.4 (emergency); the uploaded SAD still shows 1.4 / 1.5, so a Word file built from that copy needs the `M2_Final_Assembly.md` find/replace.
- **Defense study guide:** `claude/study_module_00.md` … `study_module_14.md` (internal, not for the PDF).
- **Still on the team:** re-render Figure 8; add `reporter_kyc_status` to the emergency ERD and re-render Figure 15; confirm the contribution table; build and submit `7SE2_CityPulse.pdf` by 27 Nov 2026.

## 11. Milestone 3 implementation decisions (Gate G0, 2026-11-29)

| ID     | Decision                                                                                                                                                                                                                                                               |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D-M3-1 | Moaz + Shahd review and merge every PR into `dev`/`main` (CODEOWNERS), after the architect verifies the task report. M3 contribution table is independent of M1/M2: every member works on backend, frontend and tests; Moaz + Shahd also do the heavier infrastructure |
| D-M3-2 | Local full stack on every laptop; demo on the presenter's laptop; optional Quick Tunnel; no VM (ADR-013, amended 1 Dec) |
| D-M3-3 | Staff accounts (DISPATCHER, MANAGER, WORKER) via seed manifest + identity admin CLI (`identity.cli`); no staff sign-up endpoint                                                                                                                                        |
| D-M3-4 | FR-13 = in-app WebRTC call (ADR-011; ADR-010 superseded, amended 1 Dec)                                                                                                                                                                                                                |
| D-M3-5 |OpenFreeMap + MapLibre tiles; Nominatim reverse geocoding; OTP via SMS Gateway for Android (ADR-012, amended 1 Dec)                                                                                                                                   |
| D-M3-6 | Squash-merge feature → `dev`; merge commit `dev` → `main` per gate, tags `m3-phase-N`, final `m3-submission`                                                                                                                                                           |
| D-M3-7 | Web console: Vite + React 19.3 + TypeScript strict + React Router + TanStack Query + Zustand + Tailwind v4 + Radix primitives; static build served by the gateway (D8-2)                                                                                               |
| D-M3-8 | **Decided 2026-12-04 (P0-03): Python 3.15 for every image, worker included.** No Python ADR needed (ADR-014 is about OCR, not Python) |
| D-M3-9 | Rejected: phases stay strictly sequential, one at a time |
| D-M3-10 | Secrets shared as one offline .txt among the 5 members |
| D-M3-11 | Zero-cost stack (ADR-011/012/013) confirmed; Supabase Storage dropped |
| D-M3-12 | Android `applicationId` / iOS bundle id = `com.citypulse` (Firebase project `citypulse-18e16`) |
| D-M3-13 | MinIO images = `pgsty/minio` + `pgsty/mc`, pinned RELEASE tags + digests (P0-01 report); `minio/minio` no longer pullable |
| D-M3-14 | Shared problem codes: `VALIDATION_FAILED` + `INTERNAL_ERROR` (SAD), plus `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `HTTP_ERROR` for framework errors; problem `type` URI = `https://citypulse.local/problems/<kebab-code>` |
| D-M3-15 | Client packages: mobile icons `phosphoricons_flutter` (`phosphor_flutter` does not compile on Flutter 3.50); mobile map `maplibre_gl`; Material via `material_ui`; web fonts bundled via `@fontsource` |
| D-M3-16 | Docs single-writer rule: `architecture.md`, `progress_implementation.md`, `CLAUDE.md`/`AGENTS.md`, `DESIGN_SYSTEM.md`, tokens and ADRs change only in one architect `docs/*` PR per gate; enforced by the `protected-docs` CI job |
| D-M3-17 | No AI attribution in commits or PR text; `.claude/settings.json` `attribution` off; CI job `no-ai-attribution` |
| D-M3-18 | Auth guard codes: 401 `AUTH_REQUIRED`/`TOKEN_INVALID`/`TOKEN_EXPIRED`/`TOKEN_REVOKED`, 403 `AUTH_ROLE_FORBIDDEN`/`KYC_REQUIRED`; JWT `iss=citypulse-identity`, `aud=citypulse` |
| D-M3-19 | `migrate-*`, `seed`, `seed-identity` are default-profile one-shot jobs run on every `up`; services wait for them; seed manifest `infra/seed/seed_manifest.json` (fixed ids) |
| D-M3-20 | Release PRs into `main` pass `protected-docs`; path-filtered checks must still be green before any merge |
| HW     | Android is the primary dev/demo target; optional iOS simulator build check on a Mac (P7-06); no iOS push (needs paid Apple account)                                                                                                                                    |

**Implementation conventions (details in repo `CLAUDE.md`):** uv workspace `backend/packages/{common,identity,civic,emergency,worker}`; Alembic per owner (`identity_db`, schema `civic`, schema `emergency`) run by one-shot `migrate-*` jobs; provider switches `SMS_PROVIDER`, `VOICE_PROVIDER`, `PUSH_PROVIDER`, `GEOCODER_PROVIDER`; presigned URLs signed with `STORAGE_PUBLIC_ENDPOINT`; one Flutter app (`frontend/mobile`, role-based `go_router` guard, `/sos` always reachable); Design System v1.1 tokens in `frontend/design-tokens/design-tokens.json` generating `tokens.css` + `tokens.g.dart`.

## 12. Phase 0 as-built (Gate G1 candidate, 2026-12-04)

Phase 0 merged to `dev` in order P0-02 (#5) → P0-01 (#6) → P0-03 (#7) → P0-04 (#8) → P0-05 (#9). Facts the later phases must use:

| Area | As built | Source |
|---|---|---|
| One command | `make keys` once, then `docker compose up -d --build` (local auto-loads `compose.override.yaml`); `make smoke` (`SMOKE_STRICT=1` fails on any non-200) | P0-01 |
| Ports | Gateway `localhost:8080`; MinIO S3 `localhost:9000`; Postgres/Redis only on `127.0.0.1` via the dev override (`POSTGRES_HOST_PORT`, `REDIS_HOST_PORT` in `.env` if a native server already uses 5432/6379) | P0-01 |
| Gateway | Docker DNS + variable `proxy_pass` (starts even if a service is down → 503 problem+json); SAD Table 4.2 limits (`/api/*` 64 KB, `/sos` 16 KB, OTP/login 4 KB; no per-IP limit on `/sos`); `/ws` `proxy_read_timeout 3600s` (the 60 s idle rule becomes an app-level ping in P4-02); `/` = placeholder until the console build is bundled (P1-04/P7) | P0-01 |
| Service settings | Env `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD_SECRET`, `REDIS_HOST/REDIS_PORT/REDIS_DB/REDIS_PASSWORD_SECRET`; passwords only from `/run/secrets/*` (no `DATABASE_URL`) — compose and `citypulse_common.settings` agree | P0-01, P0-02 |
| Shared kernel | `citypulse_common`: problem+json (D-M3-14), settings, JSON logging with redaction, trace middleware (`X-Request-ID` in, `X-Trace-ID` out), `/healthz`; `auth/`, `streams/`, `presign.py`, `idempotency.py` are Phase 1 stubs | P0-02 |
| import-linter | The 6 CLAUDE.md rules are enforced as **9 contracts** (rule 5 = one contract per worker module + `worker.runtime` neutrality) | P0-02 |
| Worker image | `python:3.15-slim`, multi-stage uv build, `cv` extra, Tesseract `ara`/`eng`, non-root uid 10001, `CMAKE_BUILD_PARALLEL_LEVEL=2`; first build compiles dlib (~5–6 min); `setuptools>=81,<82`; import `face_recognition_models` before `face_recognition` | P0-03 |
| Web | Vite + React 19.3 + TS strict, Tailwind v4 mapped to `tokens.css` (only token utilities exist), 12 `Cp*` components, `/_kit` page, MapLibre + OpenFreeMap, Node 26; `RequireRole` built but wrapped around routes only in P1-03 | P0-04 |
| Mobile | Flutter 3.50.1 / Dart 3.14, `com.citypulse`, minSdk 24 / compileSdk 37 / NDK 28.2.13676358, `material_ui`, Riverpod + go_router guard (`/sos` for any signed-in citizen), `/dev/kit` (debug only), `maplibre_gl`, Firebase optional; run `dart run build_runner build --delete-conflicting-outputs` after every pull; CI skips goldens | P0-05 |
| Design tokens | v1.1 (4 Dec): receipt dark pairs + icons; light values also on `[data-theme="light"]` | architect PR |

**Open follow-ups carried into later phases (not blockers for G1):** per-service MinIO users with prefix-scoped policies (P0-01 §9, proposed for P6-04 hardening); MinIO SSE/KMS for `kyc-private` (SAD Table 3.19 says SSE — not yet on, P6-04); `X-Forwarded-Proto` trust (P1-04); SPA fallback in the gateway (P1-04/P7); path-filtered required checks (`backend`, `web`, `mobile`, `tokens` never report on PRs that don't touch their paths — keep only `agent-docs` + `protected-docs` as required, or add an always-run summary job); dark basemap style; web bundle code-splitting for MapLibre (P3-04).

---

## 13. Phase 1 session and login rules (P1-03, P1-05; recorded by P1-06)

**Web console tokens (P1-03).** The access token lives only in memory. The refresh token is kept in `sessionStorage` (one session per browser tab; a reload keeps it, a closed tab needs a new sign-in). An httpOnly cookie was not used because SAD Table 4.3 returns the refresh token in the JSON body for both clients; a cookie would change the contract and need CSRF protection. Risk: a script running in the console's origin could read the token. Mitigations: rotation with reuse detection (D6-2), no third-party scripts, React escaping, and the gateway CSP. Clients must make refresh single-flight, because two parallel refreshes with the same token count as reuse and end every session.

**Login order (P1-03).** The password is checked before the account state, so a disabled account with a wrong password returns `401 INVALID_CREDENTIALS`, and `403 ACCOUNT_DISABLED` is returned only after a correct password. Unknown phone numbers run a dummy Argon2 verify so response time does not reveal which numbers are registered.

**Mobile offline rule (P1-05).** Network errors, timeouts and 5xx during refresh or start-up restore never sign the user out; only `401 TOKEN_*` and `403 ACCOUNT_DISABLED` do. An offline start opens the role home from the cached user, so a citizen can always reach SOS.

---

## 14. Phase 1 as-built decisions (Gate G2 passed 2026-12-06; recorded in the Phase 2 kickoff PR)

Phase 1 merged to `dev` as P1-01 (#15) → P1-02 (#17, #18) → P1-04 (#16, #19) → P1-03 (#20) → P1-05 (#21) → P1-06 (#22, #23).

| Topic | As built / decided | Source |
|---|---|---|
| Civic seed | **Insert-missing-only** (`ON CONFLICT DO NOTHING`, `crew_members` on `(crew_id, user_id)`), then sequences reset to `max(id)`. A manager's edits to seeded config rows survive every `docker compose up` (QA 5.5) | D-M3-21, P1-02 §9 |
| `tickets.severity` | NOT NULL with `DEFAULT 'MEDIUM'`; intake carries no severity, triage sets it (SAD Table 4.4) | D-M3-24, P1-02 §9 |
| Heatmap time filter | `mv_defect_heatmap` = current open state (no time column). When `from`/`to` are given, P6-01 aggregates live on `civic.tickets.created_at` (range ≤ 90 days) | D-M3-24 |
| Consumer groups | Created at start id `0` (not `$`), so entries written before the first worker start are still consumed | D-M3-24, P1-04 §9 |
| Worker shutdown | `stop_grace_period: 30s` for `worker` (drain ≤ 20 s inside it) | D-M3-24, P1-04 §9 |
| JWT key rotation | Previous public key named by `JWT_PUBLIC_PREVIOUS_SECRET` (a secret file name); runbook in P1-03 report §9 | D-M3-24, ADR-008 |
| Refresh tokens | No server grace window for the just-rotated token and no per-IP `/auth/refresh` limit; clients refresh single-flight | D-M3-23 |
| Gateway headers | CSP only on the console (`/`, `/index.html`, `/assets/`); `/api/*` and `/ws/*` get `nosniff`, `Referrer-Policy`, `X-Frame-Options`. The storage origin joins `img-src`/`connect-src` when the console first shows a photo (P3-04) | P1-06 |
| Phone numbers | ASCII digits only (`[0-9]`); Arabic-Indic digits are rejected by `normalize_phone` | P1-06 |
| Hardware | Docker stack + emulator needs ~16 GB. David's laptop is 8 GB: his agents verify offline and Shahd runs the live check on his PRs | D-M3-22 |

**Follow-ups scheduled (not blockers for G3):** `REVOKE UPDATE, DELETE` on `audit_log` tables and `emergency_status_history`, no writes on `alembic_version` for runtime logins, per-service MinIO users, SSE for `kyc-private` → **P6-04**; ERD refresh from the P1-01 report §8 and the `severity` default → **P7-05**; storage origin in the console CSP → **P3-04**.

---

## 15. Phase 2 identity and e-KYC rules (kickoff, 2026-12-06 — D-M3-25)

These fill gaps the SAD leaves open. None adds an endpoint, field, state or error code.

**OTP (`POST /otp/request`, `POST /signup`, `POST /auth/password-reset`).** 6 random digits, stored as an Argon2id hash in `otp_attempts.code_hash`, valid 300 s. Limits: 60 s between codes for the same phone + purpose (`429 OTP_LIMIT` + `Retry-After`), 5 codes per phone per hour (`429 OTP_LIMIT`), 5 wrong codes per OTP (`429 OTP_ATTEMPTS_EXCEEDED`). `purpose` accepts `SIGNUP` and `RESET` only (`LOGIN` stays unused). `SIGNUP` for a registered phone → `409 PHONE_ALREADY_REGISTERED`. `RESET` for an unknown phone returns the same `202` shape and sends nothing, so the endpoint does not reveal which numbers exist; the later reset fails with `422 OTP_INVALID`. The SMS job is `notify.sms` with `to: {phone_number}`, template `OTP_SIGNUP` or `OTP_RESET`, `dedupe_key = otp_id`; the worker `XDEL`s it after sending (D6-8), and no OTP code is kept in a dead-letter entry.

**Staff accounts.** `POST /staff` creates the user with an unusable password hash and `kyc_status = VERIFIED` (e-KYC applies to citizens only). The staff member sets a password through the OTP `RESET` flow (mobile "Forgot password" now; console page in P6-06). The `identity.cli create-staff` command stays for seeds and demos. Deactivating a user or changing their role revokes their refresh tokens.

**e-KYC record life.** `POST /kyc/upload-urls` creates **no row**: it returns a new `kyc_record_id` and three presigned PUT URLs under `kyc-private/{sub}/{kyc_record_id}/`. `POST /kyc` inserts the `kyc_records` row (`PENDING`, the three keys built from `sub` + `kyc_record_id`, `submitted_at`), sets `users.kyc_status = PENDING`, audits `KYC_SUBMITTED` and publishes `kyc.submitted` v1, all in one request. A `kyc_record_id` that already belongs to another user → `403 KYC_KEY_NOT_OWNED`; the caller's own pending record → `409 KYC_IN_PROGRESS`. Upload URLs for a `VERIFIED` user → `409 KYC_ALREADY_VERIFIED`; for a `PENDING` user → `409 KYC_IN_PROGRESS`; `UNVERIFIED` and `REJECTED` users may start a new attempt.

**`kyc.verify` order of checks** (first failure wins, all codes from SAD Table 4.11): objects present → else `UPLOAD_MISSING`; liveness (`challenge = "BLINK"`, `completed_at` not in the future by more than 30 s and not older than 10 min at submit, exactly one face in the selfie) → else `LIVENESS_FAILED`; National ID number (ADR-014 pipeline, both sides agree) → else `ID_UNREADABLE`; face distance ≤ 0.6 between the ID photo and the selfie → else `FACE_MISMATCH`; no other `VERIFIED` record with the same `national_id_hmac` (the partial unique index catches races) → else `DUPLICATE_IDENTITY`. A message dead-lettered after 5 deliveries ends the attempt as `REJECTED` + `ID_UNREADABLE`, so the app offers a new attempt instead of waiting forever. The verdict is written in one transaction (`kyc_records` + `users.kyc_status` + `audit_log`), and a `notify.push` (`KYC_VERIFIED` / `KYC_REJECTED`) is published after the commit. The app refreshes its tokens after `VERIFIED` (D7-2).

**Notify templates (Phase 2).** SMS `OTP_SIGNUP`, `OTP_RESET`; push `KYC_VERIFIED`, `KYC_REJECTED` (param `rejection_code`). Later phases add their own names to the same registry (`worker/identity/notify/templates.py`).

**Redis keys owned by identity.** `identity:geo:rev:{lat4}:{lng4}` (reverse-geocode cache, 7 days), `identity:geo:throttle` (the 1 request/second Nominatim bucket, `SET NX PX 1000`), `identity:notify:{dedupe_key}` (notify dedupe, 24 h). They complete SAD Table 3.18 for the identity module.

**Storage access.** Services and the worker sign URLs locally with `citypulse_common.presign` against `STORAGE_PUBLIC_ENDPOINT`. The worker reads KYC objects server-side through the internal endpoint `STORAGE_ENDPOINT` (`http://minio:9000`) and never sends them anywhere else.


---

## 16. Phase 2 as-built decisions (Gate G3 passed 2026-12-07 — D-M3-26)

Phase 2 merged to `dev` as P2-01 (#26) → P2-03 (#28) → P2-02 (#27) → P2-04 (#29) → P2-05 (#30). No Alembic revision was needed (all identity tables existed since P1-01). No new endpoint, field, state or error code beyond the items marked below.

| Topic | As built / decided | Source |
|---|---|---|
| OTP `RESET` for an unknown phone | Stores a normal `otp_attempts` row (purpose `RESET`, Argon2id hash of a random code that is never sent) and applies the same 60 s and 5-per-hour limits; no `notify.sms`; same `202`. `/auth/password-reset` with that `otp_id` → `422 OTP_INVALID`. Replaces "no row" in §15, so a second request within 60 s gives `429` for every number and reveals nothing | P2-01 §9 |
| OTP attempt counting | Each try reserves an attempt **before** verification (race-safe). `attempt_count` counts tries, including the successful one; the 5th wrong code returns `429 OTP_ATTEMPTS_EXCEEDED`, and so does every later try | P2-01 §6 #3 |
| `errors[].field` | Bare field path, no location prefix, nested parts joined with `.` (`password`, `home.lat`, `Idempotency-Key`). `errors[].code` may carry a field-level reason (e.g. `ALREADY_USED` on `kyc_record_id`). Implemented in `citypulse_common.problems.field_path` | P2-01 §9, P2-02 §8 |
| `SERVICE_UNAVAILABLE` | Shared code (SAD Table 4.10 "Shared" family): `503`, `retryable: true`, used when a stream publish fails (`POST /otp/request`, `POST /kyc`) | P2-02 §9 |
| Staff `{user}` body | `POST`/`PATCH /staff` return the staff item shape `{id, full_name, phone_number, role, is_active, created_at}` | P2-01 §9 |
| `kyc.verify` timing | The consumer re-reads a missing `kyc_records` row up to `KYC_RECORD_WAIT_ATTEMPTS` (5) times, `KYC_RECORD_WAIT_INTERVAL_S` (0.5 s) apart, before raising (publish-before-commit race seen live). Live verdict ≈ 7 s | P2-02 §6 #9 |
| Selfie-copy guard | Face distance ID photo ↔ selfie below `KYC_SELFIE_COPY_DISTANCE` (default 0.2) → `LIVENESS_FAILED` (a copy of the card photo is not a live selfie). Checked in the liveness step | P2-02 §6 #8 |
| ADR-014 classifier | HOG + normalised glyph pixels + 3 size ratios → PCA → k-NN, on OpenCV core + numpy (`cv2.ml` and `HOGDescriptor` are not in the OpenCV 5 main wheel). Trained in the worker image build from 18 fonts, model at `/opt/citypulse/models/digits.yml` (`KYC_DIGIT_MODEL`, `KYC_DIGIT_THRESHOLD`) | ADR-014 amendment |
| Worker runtime hooks | `raise PermanentError` → dead-letter at once; `Consumer(on_dead=…)` runs once after a dead letter (used for "dead-lettered → user-visible FAILED/REJECTED"); `Consumer(scrub=…)` redacts the dead-letter copy | P2-03 §9 |
| Notify templates | Registry in `worker/identity/notify/templates.py`; name constants live next to the producer. SMS `console`/`android_gateway`, push `log`/`fcm`. SAD Table 4.8 "Twilio SMS sent" reads as "SMS sent through the SMS gateway (ADR-012)" | P2-03 §9–10 |
| Presigned uploads (clients) | Mobile `PresignedUploader` (own Dio, no interceptors, exactly the returned headers; `PresignedUrlExpired` → ask for a new URL once) | P2-05 §10 |
| Client problem handling | Mobile `Problem.retryAfter` drives "wait N s" on `429`/`503`. Phone and OTP inputs turn Arabic-Indic/Persian digits into ASCII before sending (server accepts ASCII only, P1-06). `tool/check_layers.sh` checks `domain/` folders at any depth | P2-04 §9 |
| Camera ownership (mobile) | One camera controller per flow, frame handlers swapped on the same stream, the old lens's `dispose()` awaited before the next opens, release on `inactive` / reopen on `resumed` | P2-05 §10 |
| Access logs | Nginx logs the path only (`$uri`), with `/api/identity/me/devices/{fcm_token}` masked. Uvicorn access lines still carried query strings (`lat`/`lng` of `/address/lookup`) → fixed for every service in P3-01 (`citypulse_common.logging`) | P2-04 §6 #12 |

**Accepted limits for M3 (no change):** a presigned `PUT` cannot cap the object size, so the worker checks size/type with a `HEAD` before using an object; the owner can overwrite their own KYC objects for the rest of the 15 minutes after `POST /kyc`; push to several devices is at-least-once; the FCM registration-token API stays (Installation IDs not adopted in M3); a crash between the KYC verdict commit and the push publish loses that one push (the app polls `GET /kyc/status`).

**Follow-ups scheduled:** narrow `DEAD_TOKEN_ERRORS` and mask path segments in problem `instance` → **P6-04**; mobile `TraceInterceptor` logs route templates instead of raw paths → **P3-03**; OTP "resend allowed at" absolute time (P2-04 §6 #5) → **P7-05** polish.

---

## 17. Phase 3 civic intake rules (kickoff, 2026-12-07 — D-M3-27)

These fill gaps the SAD leaves open for FR-03, FR-04, FR-05 and QA 5.2. None adds an endpoint, field, state or error code; read shapes below only name existing columns.

**Media keys.** The key a client sees and sends is `uploads/{sub}/{uuid}.jpg` (the SAD §4.9 pattern `^uploads/[0-9a-f-]{36}/[0-9a-f-]{36}\.jpg$`). The object lives in bucket `media` at `civic-media/` + that key. `ticket_media.storage_key` stores the client key. `POST /media/upload-urls` returns `max_bytes: 1048576`; the presigned `PUT` cannot enforce it, so the worker `HEAD`s every object before linking it: missing (after 3 tries, 1 s apart), larger than 1 MiB, or not `image/jpeg` → receipt `FAILED` + `MEDIA_MISSING`. Rules per `media_type`: `INITIAL` → CITIZEN with `kyc_status = VERIFIED` (else `403 KYC_REQUIRED`); `DISPUTE` → the ticket's reporter (else `403 NOT_TICKET_REPORTER`, also for an unknown ticket); `COMPLETION` → a WORKER in the crew of the ticket's `ACTIVE` work order (else `403 NOT_ASSIGNED_CREW`, also for an unknown ticket); a role that cannot use the type → `403 AUTH_ROLE_FORBIDDEN`; `ticket_id` missing for `DISPUTE`/`COMPLETION` or `count` outside 1–3 → `422 VALIDATION_FAILED`.

**Idempotency (`POST /tickets`, D6-10).** Header `Idempotency-Key` (UUID) is required; missing or not a UUID → `422 VALIDATION_FAILED` with `errors[].field = "Idempotency-Key"` (framework mapping, D-M3-14). Redis `civic:idem:{sub}:{key}` (24 h) = JSON `{receipt_id, body_hash}`; `body_hash` = SHA-256 hex of the validated body as canonical JSON (sorted keys, separators `,` `:`, UTF-8) — `citypulse_common.idempotency`, reused by P4-01. Same key + same hash → `202` with the first `receipt_id` (status `QUEUED`). Same key + different hash → `422 IDEMPOTENCY_KEY_REUSED`. The key claim, the `QUEUED` receipt and the `XADD civic.intake` happen in **one atomic Redis step** (a Lua script); any Redis error → `503 INTAKE_UNAVAILABLE`, `retryable: true`, `Retry-After: 5`.

**Receipt.** Redis hash `civic:receipt:{receipt_id}`: `status` (`QUEUED|ACCEPTED|MERGED|FAILED`), `reporter_id`, `ticket_id`, `failure_code`, `created_at`, `updated_at`; TTL 24 h, refreshed on every change. `GET /receipts/{id}` for a receipt that is not the caller's, or older than 24 h → `404 RECEIPT_NOT_FOUND` (no existence leak).

**`POST /tickets` validation (API).** Exactly one of `category_id` / `upvote_ticket_id`; report = 1–3 `media_keys`, upvote = 0–3, no duplicates; `landmark_text` trimmed, ≤ 200 chars, empty → `null`; `location` inside Egypt (lat 22.0–31.8, lng 24.6–37.0, same box as identity); `category_id` must be an active category in the cached list (else `422 VALIDATION_FAILED`, field `category_id`). A key with another user's `{sub}` → `403 MEDIA_KEY_NOT_OWNED`; a malformed key → `422`. The API does not look up `upvote_ticket_id` (the worker does). Role CITIZEN + `VERIFIED` (`403 KYC_REQUIRED`).

**Worker (`civic.intake` / `civic-workers`).** Concurrency `CIVIC_INTAKE_CONCURRENCY` (default 4). Per message: (1) a ticket already holding this `intake_receipt_id` → receipt `ACCEPTED` again, stop (redelivery); (2) `HEAD` the media (above); (3) category active (for an upvote: the target's category) → else `CATEGORY_INACTIVE`; (4) one PostgreSQL transaction at **READ COMMITTED**: first `pg_advisory_xact_lock` on the 3 × 3 block of geohash-7 cells around the point (cell ≈ 153 m × 132 m in Cairo, > 30 m, so any two points ≤ 30 m apart share a locked cell), keyed by `(category_id, cell)` hashed to a signed 64-bit integer, taken in sorted order (no deadlocks), in its own statement **before** the 30 m query (so the query sees rows committed by the previous lock holder); then the §3.A query. **Upvote:** target still open → merge into the target. Target closed or unknown → with photos it is handled as a report of the target's category at the upvoter's location; without photos → `FAILED` + `UPVOTE_TARGET_CLOSED`. **Report:** open match ≤ 30 m → merge; none → new ticket. **Merge** = `ticket_subscribers (UPVOTE)` insert `ON CONFLICT DO NOTHING`, `upvote_count + 1` only if a row was inserted (the reporter merging into their own ticket, or a repeat upvote, changes nothing), photos linked as `INITIAL` with `uploaded_by` = submitter (`ON CONFLICT (storage_key) DO NOTHING`), `updated_at = now()`; receipt `MERGED` + the ticket id. **New ticket** = `tickets` (`SUBMITTED`, `upvote_count = 0` — the reporter is not an upvote, `zone_id` = lowest-id active zone whose boundary `ST_Covers` the point, else `NULL`, `intake_receipt_id` = receipt id) + `ticket_subscribers (REPORTER)` + `ticket_status_history` (`NULL → SUBMITTED`, actor = reporter, `actor_role = CITIZEN`) + `ticket_media (INITIAL)`; receipt `ACCEPTED`. (5) After `COMMIT`: update the receipt, then publish `notify.push` to the submitter (`dedupe_key` = receipt id). A Redis error after the commit raises, so the redelivery takes step (1) or finds the same merge. Malformed payload → `PermanentError`; `on_dead` (bad payload or 5 failed deliveries) → receipt `FAILED` + `INTAKE_FAILED` + push. Storage or database unreachable = transient (raise, retry).

**Push templates (civic, push only).** `REPORT_ACCEPTED {ticket_ref}`, `REPORT_MERGED {ticket_ref}` → deep link `citypulse://tickets/{ticket_id}`; `REPORT_FAILED {failure_code}` → `citypulse://tickets`. `ticket_ref` = `"CP-"` + the first 8 hex digits of the ticket id, upper case (clients compute the same label; it is not an API field). Names live in `civic.domain.notifications`; texts in the worker registry.

**Read shapes (Table 4.4 rows, columns only).**
- `GET /categories` → `[{id, code, name, department_id, sla_hours}]`, active only, by `sort_order`; Redis `civic:categories` `SET … EX 60`, no explicit clear (D5-2); Redis down → read PostgreSQL. Any signed-in role.
- `GET /zones` (MANAGER) → `[{id, name, is_active, boundary}]` (`boundary` = GeoJSON Polygon). Built read-only in P3-01 for the console zone filter; P6-01 adds `POST`/`PATCH` with the same item shape.
- `GET /tickets/nearby` → `{match: null}` or `{match: {ticket_id, status, distance_m, upvote_count, photo_url}}`; `photo_url` = presigned `GET` (15 min) of the ticket's earliest `INITIAL` photo, `null` if none. Same §3.A query and code as the worker.
- `GET /tickets/mine?limit&cursor` (CITIZEN) → `{items: [{id, category_id, status, location, landmark_text, upvote_count, source, created_at, updated_at}], next_cursor}`; `source` = `REPORTER|UPVOTE` from `ticket_subscribers`; newest first.
- `GET /tickets?status&zone_id&category_id&bbox&limit&cursor` (DISPATCHER, MANAGER; Workflow tag, read-only in P3-01 — P5-01 adds the actions) → `{items: [{id, category_id, status, severity, location, landmark_text, upvote_count, zone_id, created_at, updated_at}], next_cursor}`; `status` repeatable; `bbox = min_lng,min_lat,max_lng,max_lat`; newest first; `limit` default 20, max 100.
- `GET /tickets/{id}` → the list item fields + `resolved_at`, `closed_at`, `source` (citizens: their relation; staff: `null`), `history: [{from_status, to_status, actor_role, reason, changed_at}]`, `photos: [{id, media_type, url, expires_at, captured_at, created_at}]` (presigned `GET`, 15 min). Visibility: a citizen sees a ticket only with a `ticket_subscribers` row for them; DISPATCHER/MANAGER see all; a WORKER sees tickets that have a work order for a crew they belong to; anything else → `404 TICKET_NOT_FOUND`. No response ever carries `reporter_id` of another user or any phone number.
- Cursor = opaque URL-safe base64 of `(created_at, id)`; a bad cursor → `422 VALIDATION_FAILED`.

**Console photos.** The gateway adds the origin of `STORAGE_PUBLIC_ENDPOINT` to the console CSP `img-src` at container start (P3-04), so presigned photo URLs load.

**QA 5.2 test harness (P3-05).** `tests/load/qa-5-2-civic-spike.js` (k6, 300 reports/min) + `tests/load/run-qa52.sh` (worker `SIGKILL` + restart, PostgreSQL pause) + `tests/load/verify_qa52.py` (receipts and tickets of the run window: 0 left `QUEUED`, 0 `FAILED`, every `ACCEPTED` receipt has its ticket row). The gateway's per-IP limit (30 r/s) is respected: the photo `PUT` goes straight to MinIO, so a report costs 2 gateway requests.

---

## 18. Phase 3 as-built decisions (Gate G4 passed 2026-12-07 — D-M3-28)

Phase 3 merged to `dev` as P3-01 A (#33) → P3-01 B (#34) → P3-02 (#35) → P3-04 (#37) → P3-03 (#38) → P3-05 (#36). No Alembic revision. No new endpoint, field, state or error code beyond the rows marked below.

| Topic | As built / decided | Source |
|---|---|---|
| `GET /receipts/{id}` when Redis is down | `503 SERVICE_UNAVAILABLE` (shared code, `retryable: true`, `Retry-After`) | P3-01 §9 |
| Client wait on `503` | Wait `max(back-off step, Retry-After)`, capped at 30 s, and resend with the **same** `Idempotency-Key`. "Try again" stays disabled while "wait N s" is shown. A `503` problem shows the server's meaning ("Reporting is temporarily unavailable"), not the connection text | P3-03 §6 #1, #9, #11 |
| Redis-down intake bound (D-M3-34) | Requests sent before civic detects Redis is down may take up to **4 s** to answer `503 INTAKE_UNAVAILABLE`; once the first `503` is returned, every later request answers within **1 s**. Nothing may hang. Measured: P6-05 F3 2 of 20 over 1 s (2.15 s and 2.11 s, sent 0.21 s apart), the rest ≤ 54 ms; P6-07 rerun first 161 ms, rest ≤ 62 ms. **As built (P7-07):** civic's Redis connect timeout is 1 s per try with one retry (about 2.1 s worst case, DNS included); while Redis is marked down no request touches it — one background `PING` (first after the 5 s memo, then every 1 s after a failure; settings `REDIS_PROBE_EVERY_S`, `REDIS_PROBE_TIMEOUT_S`) clears the memo; a late failure from an older request does not extend the window. F3 (Redis stopped 5 s): slowest before the first `503` 2.12 s, after it 52/52 ≤ 1 s, reports accepted again 0.31 s after Redis started. A **frozen** (not stopped) Redis is still bounded by the 2 s socket timeout × 2 tries → M4 debt (§22.11) | P6-05 §6 #1, P6-07 §4b, P7-02, P7-07 |
| Gateway gaps (P6-04) — **closed (P7-01)** | Nginx's own `429` and `503` answers carry `Retry-After` and every gateway problem body carries `trace_id`; the xfails are removed (`make security` 15/15, `make contract` 0 xfailed). A changed rate in `nginx.conf` needs the matching `Retry-After` in `snippets/error-pages.conf` | P6-04 §6 #2, #3; P7-01 |
| Generated web API types | A task that changes a service's OpenAPI regenerates **both** `docs/api/openapi-<service>.json` (`make openapi`) and `frontend/web/src/shared/api/generated/openapi-<service>.ts` (`npm run gen:api`) and commits both; the `web` CI job compares them | P3-01 §9 |
| Media `HEAD` retries | 3 tries in total, 1 s apart (≈ 2 s worst case), only the still-missing keys retried together | P3-02 §6 #2 |
| Merge guard | `UPDATE tickets SET updated_at = now() WHERE id = :id AND status IN (<open>) RETURNING id`; 0 rows → a report with photos becomes a new ticket, a photo-less upvote → `FAILED UPVOTE_TARGET_CLOSED`. The upvote target is read `FOR UPDATE`; P5 status changes stay single-row `UPDATE`s on `tickets` so they serialise with intake | P3-02 §10 |
| `on_dead` (civic intake) | Before `FAILED INTAKE_FAILED`, look for committed work: (a) a photo key already in `ticket_media` → `MERGED` (or `ACCEPTED` if that ticket holds this receipt id), (b) an upvote subscription on the target → `MERGED`, (c) a ticket with this `intake_receipt_id` → `ACCEPTED` | P3-02 §6 #1 |
| Consumer read-ahead | `civic.intake` consumer `batch = concurrency` (a killed worker costs at most that many extra deliveries) | P3-02 §10 |
| Console page roles | `/civic` = DISPATCHER + MANAGER | P3-04 §9 |
| Overlay layers (web) | Sticky table headers z-10, drawers/dialogs z-40, toasts z-50 (DESIGN_SYSTEM §6) | P3-04 §9 |
| QA 5.2 finding → **P3-06** | `POST /tickets` waited on PostgreSQL when the 60 s category cache expired (availability 78.8 % with a 65 s PostgreSQL pause; 0 lost). Fix (no ADR — it carries out SAD Table 3.8 "no request waits on the DB"): the category catalog keeps an in-process copy and a Redis copy `civic:categories:last_good` (no TTL, rewritten after every successful PostgreSQL read); the PostgreSQL read has a 300 ms timeout; on timeout/error it serves the in-process copy, then `last_good`; only when neither exists → `503 INTAKE_UNAVAILABLE`. The worker stays authoritative (`CATEGORY_INACTIVE`). Redis down: one shared 5 s "Redis down" memo for the category cache and the intake script, so after the first failure intake answers `503` in < 1 s | P3-05 §6 #1, §9 |
| Second VERIFIED demo citizen | Seed user `Nour Citizen` `7c1a0000-0000-4000-8000-000000000011`, `+201000000011`, CITIZEN, VERIFIED (P3-06), so the "Upvoted" chip and two-citizen checks need no sign-up | P3-03 §6 #7 |
| QA 5.2 evidence run (P7-02) | `--duration 5m --faults 60,90,100,170` (the 70 s PostgreSQL pause always covers a cache expiry); start from `make reset` or report the merge ratio with its caveat; expect `drain_s` up to ~90 s after a late kill | P3-05 §6 #2, #5, §9 |

**Declined:** `receipt_id` in the `REPORT_*` push params (one extra receipt poll is harmless); `reporter_id` on `ReceiptStore.mark_*` (a receipt re-created after 24 h answering 404 matches §17).
**Accepted limits for M3:** on Docker Desktop a stopped Redis takes ~4 s to fail DNS (first request only, after P3-06; bounded to about 2.1 s since P7-07); console has no language switch and shows API category/zone names (web shows category names by `code` from P5-05 on); main JS chunk 1.8 MB (MapLibre).
**Follow-ups scheduled:** `tickets (created_at DESC, id DESC)` index if k6 shows the need → P5-01; cold-start push tap may land on `/home` (hold the launch route until session restore) → P5-04; console language switch → P6-02; `make help` regex skips names with digits → P7-01.

---

## 19. Phase 4 emergency contract (kickoff, 2026-12-07 — D-M3-29)

These fill gaps the SAD leaves open for FR-06, FR-07, FR-08, FR-13 and QA 5.1. They add **no table, column, endpoint, state or error code**. They add one Redis key (`emergency:active:{user_id}`), the alert-hash fields below, the `emergency:dispatch` message shape, and the ADR-011 frame details (`ice_servers`, `reason` on `call.hangup`, alert `id` on console call frames).

### 19.1 Emergency kernel (P4-01 Part A — small PR, merged first)
| Module | Holds |
|---|---|
| `emergency/domain/alerts.py` | `Branch`, `Priority`, `AlertStatus` (Table 1.4), `SUB_TYPES` catalog + default priority (19.2), `Alert` dataclass (all hash fields of 19.3), `Alert.snapshot()` (Table 4.8), `AlertView` (19.5) |
| `emergency/domain/emergency_state_machine.py` | Transition table of 19.5; `apply(alert, action, actor, body, now) -> Change` (new fields, archive events, dispatch messages); domain errors carrying the problem `code` |
| `emergency/domain/call_state.py` | `CallStatus`, call transitions of 19.8 (pure), `end_for_final(alert)` used by final transitions |
| `emergency/domain/events.py` | Archive event types + `build_event(type, alert, seq, detail)` → `Envelope` data (19.6) |
| `emergency/domain/dispatch.py` | `DispatchMessage` (19.7) + frame builders: `alert.new`, `alert.updated`, `status`, `position`, `signal.lost`/`signal.back`, `call.updated`, `call.incoming` |
| `emergency/domain/ports.py` | `AlertStore` (`create`, `get`, `get_active_for`, `mutate`), `DispatchBus` (`publish`), `CallSignalling` (19.8), `HistoryReader` |
| `emergency/adapters/realtime/keys.py` · `codec.py` · `redis_client.py` · `alert_store.py` | Key names + TTLs; `Alert` ⇄ hash codec (empty string = null); Redis client with connect timeout 0.5 s, socket timeout 1 s and a shared 5 s "Redis down" memo; `RedisAlertStore` (intake `MULTI`, `mutate` with `WATCH`) + `RedisDispatchBus` |
| `emergency/config.py`, `emergency/main.py` | All Phase 4 settings (19.10) and a lifespan that builds the Redis client and runs the `BACKGROUND_TASKS` list (each later task appends one line) |

The Realtime Gateway (D5-4) is the `emergency/adapters/realtime/` package: it stays the only code that touches Redis.

### 19.2 Sub-types and default priority (FR-06, project_overview Path 2)
| Branch | `sub_type` codes (default priority) |
|---|---|
| POLICE | `TRAFFIC_ACCIDENT` (P2) · `VIOLENT_CRIME` (P1) · `ROBBERY_THEFT` (P2) · `PUBLIC_DISTURBANCE` (P3) |
| AMBULANCE | `SEVERE_BLEEDING` (P1) · `UNCONSCIOUS` (P1) · `HEART_BREATHING` (P1) · `BURNS_POISONING` (P1) |
| FIRE | `BUILDING_FIRE` (P1) · `VEHICLE_FIRE` (P2) · `GAS_LEAK` (P1) · `TRAPPED_COLLAPSE` (P1) |
| UNCLASSIFIED | no sub-type (`null`), always P1 (panic "Immediate SOS / Unsure") |

The dispatcher may change branch, sub-type and priority on `acknowledge`. Client labels are l10n strings keyed by code.

### 19.3 Redis keys (SAD Table 3.18 + clarifications)
| Key | Type | Lifetime | Content |
|---|---|---|---|
| `emergency:alert:{id}` | Hash | 24 h after a final state | `id, reporter_id, reporter_phone, reporter_kyc_status, branch, sub_type, priority, status, lat, lng, accuracy_m, audio_key, handled_by, seq, created_at, acknowledged_at, dispatched_at, on_scene_at, closed_at, signal_lost (0/1), call_id, call_status, call_dispatcher_id, call_requested_at, call_answered_at, call_ended_at` |
| `emergency:active:{user_id}` (**new**) | String | deleted at the final state | The citizen's one active alert id (SAD "1 active alert per citizen") |
| `emergency:idem:{user_id}:{key}` | String | 24 h | `{"emergency_id": …, "body_hash": …}` (`citypulse_common.idempotency`) |
| `emergency:live` | GEO | member removed at final state | Latest position per active alert; its members = the active alert ids |
| `emergency:pos:{id}` | String | `EX 15` | Latest point JSON; its expiry = signal lost |
| `emergency:trail:{id}` | List | deleted by the archive consumer; `EXPIRE` 7 days at final as a safety net | Points `{"seq","lat","lng","acc","ts"}` (intake point `seq` 0), `LTRIM -2000 -1` |
| `emergency:dispatch` | Pub/Sub | — | `DispatchMessage` JSON (19.7) |

Only status/audio/call changes touch the alert hash; GPS never does (so `WATCH` on the hash is not disturbed every 3 s). Last position = `LINDEX emergency:trail:{id} -1`.

### 19.4 SOS intake (`POST /sos`, P4-01, QA 5.1)
1. CITIZEN with any `kyc_status` (D6-3). Raw body > 10 240 bytes → `413 SOS_PAYLOAD_TOO_LARGE` (checked before parsing; Nginx caps at 16 KB). `Idempotency-Key` required (UUID) → else `422 VALIDATION_FAILED` field `Idempotency-Key`.
2. Body `{branch, sub_type?, location: {lat, lng, accuracy_m}, client_time}`: `sub_type` must belong to `branch` (UNCLASSIFIED → must be null); `lat` −90..90, `lng` −180..180, `accuracy_m` 0..10 000; **an SOS is never refused for being outside Egypt or for a mock location**. Unknown fields are ignored.
3. `WATCH emergency:idem:{sub}:{key}` and `emergency:active:{sub}`; same key + same body hash → the first `201` body again; same key + other hash → `422 IDEMPOTENCY_KEY_REUSED`; an active alert under another key → `200` with that alert (app re-attaches).
4. Otherwise **one `MULTI … EXEC` (D7-1)**: idempotency `SET … EX 86400`, `SET emergency:active:{sub}`, `HSET` alert (`seq` 1), `SET emergency:pos:{id} EX 15`, `RPUSH` trail (point `seq` 0), `GEOADD emergency:live`, `XADD emergency.archive` `ALERT_RECEIVED`, `PUBLISH emergency:dispatch` (`alert.new`). `WatchError` → retry once.
5. Response `201 {emergency_id, status: "RECEIVED", priority, track_url: "/ws/emergency/{id}/track"}` (the `200` re-attach has the same shape). Any Redis error or timeout → `503 SOS_UNAVAILABLE`, `retryable: true`, `Retry-After: 5`, within 1 s once the "Redis down" memo is set.
6. Panic audio (C-07): `POST /{id}/audio-url` (owner; final alert → `409 ALERT_FINAL`) → `200 {key: "sos/{id}/audio.m4a", url, method: "PUT", headers: {"Content-Type": "audio/mp4"}, expires_at}` (object `emergency-media/` + key in bucket `media`, 15 min, `citypulse_common.presign`). `POST /{id}/audio {key}` (owner, else `403 NOT_ALERT_OWNER`; key must equal the issued key, else `422`) → `204`, `audio_key` set, `AUDIO_ATTACHED` event, allowed on a final alert. Nobody checks the object (D7-3): a missing clip shows "Audio not available".

### 19.5 Lifecycle (P4-01)
| Action (path) | From → to | Who | Rules |
|---|---|---|---|
| `acknowledge` | RECEIVED → ACKNOWLEDGED | DISPATCHER | Sets `handled_by` = caller. Body `{branch?, sub_type?, priority?}`; an UNCLASSIFIED alert **must** get a `branch` (`422`, field `branch`); `sub_type` must fit the resulting branch. Not RECEIVED: handled by another dispatcher → `409 ALREADY_HANDLED_BY_OTHER`, else `409 EMERGENCY_INVALID_TRANSITION` |
| `dispatch` · `on-scene` · `close` | ACKNOWLEDGED → DISPATCHED → ON_SCENE → CLOSED | DISPATCHER, handler only (`403 NOT_HANDLER`) | Body `{note?}` (≤ 500 chars, kept in the event detail) |
| `false-alarm` | RECEIVED or ACKNOWLEDGED → FALSE_ALARM | DISPATCHER (from ACKNOWLEDGED: handler only; from RECEIVED: any dispatcher, who becomes the handler) | `{reason}` required, 1–500 chars |
| `cancel` | RECEIVED or ACKNOWLEDGED → CANCELLED | CITIZEN owner (`403 NOT_ALERT_OWNER`) | `{reason?}` ≤ 500 chars |

- Each state sets its timestamp (`acknowledged_at`, `dispatched_at`, `on_scene_at`, `closed_at` for all three final states). An unknown alert, or one whose hash expired → `404 EMERGENCY_NOT_FOUND`. `409 EMERGENCY_INVALID_TRANSITION` carries `current_status`.
- **Write path for every durable change** (`AlertStore.mutate`): `WATCH` the alert hash → read → domain `apply` → `MULTI`: `HSET` changed fields + `seq`, one `XADD` per event (each its own `seq`), one `PUBLISH` per dispatch message → `EXEC`; `WatchError` → retry up to 5 times, then `503 SERVICE_UNAVAILABLE`.
- **Final state** (CLOSED, CANCELLED, FALSE_ALARM), same `MULTI`: events `STATUS_CHANGED` then `ALERT_CLOSED`; `ZREM emergency:live`, `DEL emergency:pos:{id}`, `DEL emergency:active:{reporter}`, `EXPIRE` alert 24 h, `EXPIRE` trail 7 days; an active call ends (19.8); dispatch `alert.updated` to consoles + `status` to the citizen + `close_citizen: 4000`.
- **`AlertView`** (every lifecycle `200`, `GET /mine/active` `alert`, `GET /active` items, `GET /{id}` `alert`): `{id, branch, sub_type, priority, status, location: {lat, lng}, accuracy_m, reporter_kyc_status, handled_by, audio_available, seq, created_at, acknowledged_at, dispatched_at, on_scene_at, closed_at}`. **Never** `reporter_phone`, never `reporter_id`.
- **Reads:** `GET /mine/active` → `200 {alert: AlertView, track_url}` or `204`. `GET /active` (DISPATCHER) → `[{alert: AlertView, last_position: {lat, lng, acc, ts}, signal_lost, call: {call_id, status} | null}]`, newest first, from Redis. `GET /{id}` (DISPATCHER, MANAGER) → `{alert, history: [{from_status, to_status, actor_id, changed_at}], calls: [{id, status, requested_at, answered_at, ended_at, duration_sec}], audio_url}` — `alert` from Redis while the hash exists, else PostgreSQL; history and calls from PostgreSQL (the archive may lag a second); `audio_url` = presigned `GET` (15 min) or `null`. `GET /history?from&to&branch&status&limit&cursor` (DISPATCHER, MANAGER) → `{items: [AlertView], next_cursor}` from PostgreSQL, `created_at` window ≤ 90 days (default last 7 days), newest first, `limit` 20 (max 100), cursor as civic (§17).

### 19.6 Archive events (`emergency.archive`, Table 4.8)
`data = {emergency_id, seq, snapshot, detail}`; `snapshot` = all Table 4.8 fields incl. `reporter_phone`, `initial_location {lat, lng}` and every timestamp. `detail` per type:

| Type | `detail` | Consumer child write (P4-03) |
|---|---|---|
| `ALERT_RECEIVED` | `{to_status: "RECEIVED", actor_id: reporter_id, actor_role: "CITIZEN"}` | history `NULL → RECEIVED` |
| `STATUS_CHANGED` | `{from_status, to_status, actor_id, actor_role, note?, reason?}` (`actor_role` CITIZEN / DISPATCHER / SYSTEM) | history row; DISPATCHER → `audit_log` (`EMERGENCY_<ACTION>`) |
| `AUDIO_ATTACHED` | `{audio_key}` | parent only |
| `CALL_REQUESTED` | `{call: {call_id, dispatcher_id, status: "QUEUED", requested_at}}` | `emergency_calls` insert + `audit_log` `EMERGENCY_CALL` |
| `CALL_STATUS` | `{call: {call_id, dispatcher_id, status, requested_at, answered_at, ended_at, duration_sec}, reason?}` | `emergency_calls` upsert guarded by its own `last_event_seq` (`twilio_call_sid` stays NULL) |
| `ALERT_CLOSED` | `{final_status}` | `emergency_tracks` from `emergency:trail:{id}` (points ordered by `seq`, then `ts`; 1 point → used twice; 0 → no row), then `DEL` the trail after `COMMIT` |

Every event's parent upsert is `INSERT … ON CONFLICT (id) DO UPDATE … WHERE emergencies.last_event_seq < :seq`; history is idempotent on `source_event_id` (= stream entry id); `audit_log` rows are written only if no row has the same `details->>'source_event_id'`. The dead-letter copy is scrubbed of `reporter_phone`; a dead letter is only logged (Table 4.11).

### 19.7 Dispatch channel message (`emergency:dispatch`)
`{"emergency_id": "<uuid>", "console": <frame> | null, "console_to": "<user_id>" | null, "citizen": <frame> | null, "close_citizen": 4000 | null}` — the Feed Hub sends `console` to every console socket (or only the sockets of user `console_to`); each Live Tracking Handler sends `citizen` to the sockets of that alert and closes them with `close_citizen`. Never carries `reporter_phone`, SDP is passed through untouched and never logged.

### 19.8 WebSockets (P4-02 transport) and the FR-13 call (P4-03, ADR-011)
- **Both channels:** first frame `{"type":"auth","token"}` within 5 s (else close `4408`; bad token `4401`). Track: not the reporter `4403`, unknown or expired alert `4404`, final alert → one `status` frame then close `4000`. Console: role DISPATCHER or MANAGER (else `4403`). Text frames ≤ 16 KB (else close `1009`); malformed or unknown frames are dropped and counted, not echoed. Server `ping` every 20 s on both channels, 3 missed `pong`s close the socket.
- **Track:** after auth → `ready {status, last_seq}` (`last_seq` = `seq` of the newest trail point). `gps` frames < 2 s apart (server time) are dropped; accepted points: one `MULTI` with `GEOADD`, `SET pos EX 15`, `RPUSH`/`LTRIM` trail, `PUBLISH` `position`. `gps_batch` (≤ 50 points): all go to the trail in `seq` order, only the newest goes to `live`/`pos`/consoles. `ack {seq}` after every 5th accepted point. A point for an alert that is already final is not stored; the socket gets `status` + `4000`.
- **Signal-lost sweep (D6-9):** every 5 s over the members of `emergency:live`: `pos` key missing and `signal_lost = 0` → `HSET signal_lost 1` + `signal.lost {id, last_ts}`; key back and `signal_lost = 1` → `HSET 0` + `signal.back {id}`.
- **Call frames.** Console → server: `call.offer {id, call_id, sdp}`, `call.ice {id, call_id, candidate}`, `call.hangup {id, call_id, reason?}`, `call.connected {id, call_id}`. App → server: `call.answer {call_id, sdp}`, `call.reject {call_id}`, `call.ice`, `call.hangup {call_id, reason?}`, `call.connected {call_id}`. Server → app: `call.incoming {call_id, emergency_id, ice_servers}` and the relayed `call.offer`/`call.ice`/`call.hangup`. Server → console (only `console_to` = the call's dispatcher): relayed `call.answer`/`call.reject`/`call.ice`/`call.hangup` with `id`; `call.updated {id, call_id, status}` goes to every console. P4-02 parses frames and hands them to the `CallSignalling` port (`console_frame(alert_id, user_id, frame)`, `citizen_frame(alert_id, user_id, frame)`, `delivered(alert_id, call_id)`); **P4-03 implements it** and owns the sender checks: the `call_id` is the alert's current call, the console sender is `call_dispatcher_id`, the app sender is the reporter; anything else is dropped.
- **`POST /{id}/call`** (DISPATCHER): unknown → `404 EMERGENCY_NOT_FOUND`; final → `409 ALERT_FINAL`; a call QUEUED/RINGING/IN_PROGRESS → `409 CALL_IN_PROGRESS` → else `202 {call_id, status: "QUEUED", ice_servers}` (`ice_servers` = `WEBRTC_ICE_SERVERS`), `CALL_REQUESTED` event, `call.incoming` to the citizen. (`502 TELEPHONY_UNAVAILABLE` is not used with WebRTC.)
- **Call status (`VOICE_PROVIDER=webrtc`):** QUEUED → RINGING when the track handler delivered `call.incoming`; QUEUED 5 s with no delivery → FAILED (`reason CITIZEN_OFFLINE`); RINGING 30 s → NO_ANSWER (`NO_ANSWER`); `call.reject` → NO_ANSWER (`DECLINED`); `call.connected` from both peers → IN_PROGRESS (`answered_at`); `call.hangup` while IN_PROGRESS → COMPLETED (`ended_at`, `duration_sec`), before → NO_ANSWER (`CANCELLED`), with `reason: "ICE_FAILED"` → FAILED (`ICE_FAILED`); the alert reaches a final state → COMPLETED if IN_PROGRESS, else NO_ANSWER (`ALERT_FINAL`), and `call.hangup` to both peers. Every change → `CALL_STATUS` event + `call.updated`. One timer task in the emergency service checks call deadlines every 1 s. **`fake`:** RINGING after 1 s, IN_PROGRESS after 3 s, COMPLETED after 8 s, no frames to the app.

#### 19.8.2 Dispatch feed state (P6-07)
- The pub/sub listener reports `up` only on Redis's `subscribe` reply and `down` the moment the connection fails or the listener crashes; redis-py's own retries are set to 0, so no hidden resubscribe can hide a gap.
- The hub starts `down`. On `up → down` it closes every console socket once with `1013`; while `down`, a console that authenticates is closed with `1013`. Consoles reconnect and re-read `GET /active`, so an SOS accepted during the gap is shown (P6-05 run `20261212T234138Z` lost one; P6-07: 5/5 live, 0 unseen in F3).
- Known window: the console calls `GET /active` on socket open, a few ms before the server registers it. Closing it needs a console `ready` frame (P7 candidate, M4 risk).
- **SOS `503` memo:** `REDIS_DOWN_MEMO_S = 5.0`, counted from the last failed Redis call: SOS answers `503 SOS_UNAVAILABLE` (direct-dial screen) for up to 5 s after Redis is back. Kept as built.

### 19.9 Worker (P4-03)
`emergency.archive` / `archive-workers`, `EMERGENCY_ARCHIVE_CONCURRENCY` (default 4, `batch = concurrency`), login `emergency_archive`, one transaction per event, `XACK` after `COMMIT`, `scrub` removes `reporter_phone` from the dead-letter copy. Timer `emergency.purge_phone` (hourly): `UPDATE emergencies SET reporter_phone = NULL WHERE closed_at < now() - interval '90 days' AND reporter_phone IS NOT NULL` (D4-7).

### 19.10 Settings (emergency service, all added by the kernel)
`SOS_MAX_BODY_BYTES` 10240 · `EMERGENCY_REDIS_CONNECT_TIMEOUT_S` 0.5 · `EMERGENCY_REDIS_SOCKET_TIMEOUT_S` 1.0 · `REDIS_DOWN_MEMO_S` 5 · `WS_AUTH_TIMEOUT_S` 5 · `WS_PING_INTERVAL_S` 20 · `WS_MAX_FRAME_BYTES` 16384 · `GPS_MIN_INTERVAL_S` 2 · `SIGNAL_SWEEP_INTERVAL_S` 5 · `CALL_DELIVERY_TIMEOUT_S` 5 · `CALL_RING_TIMEOUT_S` 30 · `VOICE_PROVIDER` · `WEBRTC_ICE_SERVERS` · `MEDIA_BUCKET` `media` · `EMERGENCY_MEDIA_PREFIX` `emergency-media/`.

### 19.11 Clients
- **App (P4-05):** one new `Idempotency-Key` per SOS attempt, reused on every retry of it; `503`/`504`, or no answer within 3 s → the direct-dial panel (122 Police, 123 Ambulance, 180 Fire) at once while the app keeps retrying in the background (`max(back-off, Retry-After)`, cap 30 s); opening `/sos` calls `GET /mine/active` first and re-attaches. Tracking runs in an Android foreground service (type `location`), 1 point / 3 s, buffered offline (max 2 000, oldest dropped) and sent as `gps_batch` chunks of ≤ 50 after reconnect; the buffer is cut at each `ack`. Close `4000` → stop tracking and the service, show the final screen. Mock locations never block an SOS.
- **Console (P4-04):** `GET /active` on start and after every reconnect, then the socket; `alert.updated` applied only when `seq` is newer; new `RECEIVED` alert → sound (one per alert, mutable) + row pulse until acknowledged; signal-lost overlay per DESIGN_SYSTEM §3.2; call panel in `shared/call` (offer right after the `202`, trickle ICE, mute, hang up, status from `call.updated`); history drawer on `GET /history` + `GET /{id}`.
- **QA 5.1 hook:** P4-01 measures 50 sequential `POST /sos` through the gateway (p95 < 500 ms); the k6 evidence run (receipt < 500 ms, console < 1 s) is P7-01.

### 19.12 Phase 4 as-built (Gate G5 waived by the team — D-M3-30)

Phase 4 merged to `dev` as P4-01 A (#40) → P4-01 B (#41) → P3-06 (#42) → P4-02 (#44) → P4-03 (#45) → P4-04 (#46) → P4-05 (#47) → P4-05 live-check fixes (#48). No Alembic revision. No new table, column, endpoint, state or error code. Every task passed its unit, integration and lint checks, and the live checks are in the reports' §4b; the team skipped the separate clean-clone G5 run (2026-12-08).

| Topic | As built / decided | Source |
|---|---|---|
| History `actor_id` (`GET /{id}`) | Rows written by the reporter (`RECEIVED`, `CANCELLED`) return `actor_id: null`; dispatcher rows keep theirs | P4-01 §6 #1 (`b764817`) |
| `alert.updated` | Carries `sub_type` (string or null) right after `branch` | P4-01 §6 #2 |
| `alert.new` | Has no `seq`; consoles treat it as `seq` 1 and insert only an unknown id | P4-04 gap 1 |
| Signal sweep | Sets/clears `signal_lost` outside `AlertStore.mutate`, in its own compare-and-set `MULTI` that also publishes `signal.lost`/`signal.back` (each change published once); never bumps `seq`, writes no archive event (CLAUDE.md §14) | P4-02 §9 |
| Close codes in use | `1013` try again later (slow consumer, Redis down at connect, keys not loaded) → reconnect with back-off, never sign out; `1001` (3 missed pongs); `1008` (> 20 bad frames/min); `1009` (frame > 16 KB) | P4-02 §9 |
| `ack` | One per frame that crossed a multiple of 5, carrying that frame's newest `seq` | P4-02 §9 |
| Optional frame fields | `call.updated` `call_id`/`status` may be `null` (clients ignore the frame); `signal.lost.last_ts` may be `null` (clients fall back to the last known point); an inbound `call.ice` candidate may be an object or a bare string | P4-04 gaps 3, 4, 6 |
| RINGING deadline | 30 s counted from `call_requested_at` (no extra field) | P4-03 §9 |
| "Connected from both sides" | Kept in the emergency process memory (one container in M3); replicas would need a hash field | P4-03 §6 |
| Early call frames | Frames for a call can reach the console before the `202` of `POST /{id}/call`; the console buffers frames for that alert while the POST is in flight and replays them once the `202` names the call; a call that already ended sends no offer/ICE/hangup and releases the mic | P4-04 fix `96a590d` |
| Kernel call messages (as built in **P4-06**, PR #54) | `call_state` emits every call message itself, once per transition: `request` → `call.updated` QUEUED to every console, then `call.incoming` to the app; `hangup(…, by=Side)` → `call.hangup {call_id, reason}` to the side that did not hang up; `rejected` → the citizen's `call.reject` to the call's dispatcher (counts as the citizen's hangup, no `call.hangup`); `expire` and `end_for_final` → `call.hangup` to both sides. `call_state.timeline_only(change)` applies the fake-voice rule on **every** path (call requests, timeline ticks and lifecycle close/false-alarm/cancel). `CallService` relays only `offer`/`answer`/`ice`. `LifecycleService` logs `call status` (`emergency_id`, `call_id`, `status`, `reason`) once, after the `MULTI` that ended a call | P4-03 §9, P4-06 §1/§9 |
| Voice note attach (**P4-06**) | `POST /{id}/audio` publishes the usual `alert.updated` frame (consoles only, same builder, `seq` from the `AUDIO_ATTACHED` write); no new event or frame type. An open drawer refetches `GET /{id}` and shows the clip | P4-06 R6 |
| `VOICE_PROVIDER=fake` | The app gets no `call.incoming`; consoles see only the `call.updated` timeline | P4-03 |
| Incoming call on the app | Opens the SOS status screen from any tab | P4-05 fix `be97438` |
| Foreground service (app) | Starts when the SOS attempt **begins** ("Sending your SOS…"), stops if the attempt is refused; never set `stopWithTask` in `ForegroundTaskOptions` — the manifest's `android:stopWithTask="true"` is the only switch (swipe away stops tracking, switching apps does not) | P4-05 D2, fix `a3d0ded` |
| SOS retry cap (P4-06, PR #54) | The mobile SOS send flow waits `min(max(back-off, Retry-After), 10 s)`; every other client keeps the §18 30 s cap | P4-05 §6 #8 |
| Gateway WebSocket limit (P4-06, PR #54) | Zone `ws_ip` `60r/m`, `burst=20 nodelay`, per client IP (was `10r/m` burst 5): local demos run the console, the app and the simulator behind one IP. Over the limit → `429` (clients back off) | P4-04 §6 |
| 8 GB laptops | David **and Youstina**: offline checks only when a task needs the emulator; Moaz or Shahd runs the live check (D-M3-22) | 2026-12-08 |
| Measured (Moaz laptop, 2026-12-08) | Console `position` p95 19.4 ms (P4-02); archive lag median 14.2 ms (P4-03); alert visible on the console 1–9 ms after the `201` (P4-04); on-device `201` 325 ms after the panic hold, emulator over `adb reverse` (P4-05) | reports §4 |

### 19.13 Phase 4 follow-ups (M4 technical debt unless a later task takes them)
| # | Item | Source |
|---|---|---|
| 1 | Expression index `audit_log ((details->>'source_event_id'))` (emergency + civic) | P4-03 §6 #5 |
| 2 | Trail read for consoles (a reloaded console cannot redraw a running track) | P4-04 gap 7 |
| 3 | Sub-type catalog endpoint (`GET /api/emergency/sub-types`) instead of hand-mirrored copies in web + app | P4-04 §9 |
| 4 | `GET /mine/{id}` (owner) so the app can show a final alert after a cold start | P4-05 §9 #1 |
| 5 | Optional `fix_age_s` in `LocationIn` so dispatchers can tell a stale first point | P4-05 §6 #6 |
| 6 | FCM data push for `call.incoming` (sheet when the app process is gone) | P4-05 §9 #2 |
| 7 | `seq` on citizen `status` frames; `seq`, timestamps and `audio_available` on `alert.new` | P4-05 §9 #3, P4-04 gaps 1–2 |
| 8 | Tracking in a `TaskHandler` isolate so swiping the app away does not stop it | P4-05 D1 |
| 9 | Non-modal alert drawer and stacked emergency toasts on the console | P4-04 §6 #1–#2 |
| 10 | Staff-name lookup for `handled_by` | P4-04 §9 |
| 11 | Dark OpenFreeMap style for the console | P4-04 §6 #10 |
| 12 | Archive stream entries keep `reporter_phone` until `MAXLEN` trimming | P4-03 §6 #8, ADR-011 |
| 13 | Code-split the console routes (main chunk 1.91 MB) | P4-04 §6 #6 |
| 14 | Typed OpenAPI models for `ice_servers` and the call `status` fields (enum) | P4-04 gap 5 |

---

## 20. Phase 5 civic workflow & feedback contract (kickoff, 2026-12-08 — D-M3-31)

These fill gaps the SAD leaves open for FR-09, FR-10, FR-11, FR-12. They add **no table, column, enum, endpoint, state or error code**. They add push template names (20.6), worker settings (20.8), and the read shapes below (existing columns only). `GET /crews` (Table 4.4, Admin & Analytics, MANAGER) is built **read-only** now, as `GET /zones` was in P3-01; P6-01 adds the writes and members.

### 20.1 Workflow kernel (P5-01 Part A — small PR, merged first)
| Module | Holds |
|---|---|
| `civic/domain/ticket_state_machine.py` | `Action` (`TRIAGE`, `REJECT`, `ASSIGN`, `START_TRAVEL`, `START_WORK`, `COMPLETE`, `CONFIRM`, `DISPUTE`, `ACCEPT_DISPUTE`, `REJECT_DISPUTE`, `AUTO_CLOSE`); the transition table of 20.2; `plan(action, current, role) -> Transition(from_status, to_status, sets_resolved_at, sets_closed_at, clears_resolved_at)`; `InvalidTransition(current)` (→ `409 TICKET_INVALID_TRANSITION` with `current_status`); `FINAL_STATUSES` |
| `civic/domain/workflow.py` | `Actor(user_id or None, role)` (`role` = `CITIZEN`/`WORKER`/`DISPATCHER`/`MANAGER`/`SYSTEM`); `LockedTicket(id, status, reporter_id, category_id, zone_id, location, resolved_at)`; ports `TicketTx` (`lock`, `move`, `subscribers`, `audit`) and `UnitOfWork[TxT]` (`begin()` → async context manager yielding one transaction); `PushOutbox` (collects pushes during a transaction, publishes them **after** `COMMIT`) |
| `civic/domain/notifications.py` | + the Phase 5 template names and builders of 20.6 (pure; same file as the `REPORT_*` names) |
| `civic/adapters/workflow_repository.py` | `SqlTicketTx(conn)`: `lock` = `SELECT … FROM civic.tickets WHERE id = :id FOR UPDATE`; `move` = `UPDATE civic.tickets SET status = :to, updated_at = now() [, resolved_at …, closed_at …] WHERE id = :id AND status = :expected RETURNING …` (0 rows → `InvalidTransition`) + one `ticket_status_history` row (`from_status`, `to_status`, `actor_id`, `actor_role`, `reason`); `subscribers` = `ticket_subscribers` rows; `audit` = one `civic.audit_log` row. `SqlUnitOfWork(engine, tx_factory)` (READ COMMITTED, one connection per transaction) |

**Extension rule (no shared-file edits after Part A):** a later task that needs more statements in the same transaction subclasses the kernel classes **in its own files** — domain: `class AssignmentTx(TicketTx, Protocol)`; adapter: `class SqlAssignmentTx(SqlTicketTx)`; wiring: `SqlUnitOfWork(engine, SqlAssignmentTx)`. Every ticket status change in civic (API and worker) goes through `TicketTx.move`; never write `tickets.status` anywhere else. Status changes stay single-row `UPDATE`s on `tickets` after a `FOR UPDATE` lock, so they serialise with the intake merge guard (§18).

### 20.2 Transitions (SAD Table 1.3)
| Action | From → to | Who (role, relation) | Also in the same transaction |
|---|---|---|---|
| `TRIAGE` | SUBMITTED → TRIAGED | DISPATCHER, MANAGER | `severity` set; `note` → history `reason`; audit `TICKET_TRIAGED` |
| `REJECT` | SUBMITTED, TRIAGED → REJECTED | DISPATCHER, MANAGER | `closed_at`; `reason` → history; audit `TICKET_REJECTED` |
| `ASSIGN` | SUBMITTED, TRIAGED, REOPENED → ASSIGNED | DISPATCHER, MANAGER | new `ACTIVE` work order; audit `TICKET_ASSIGNED` |
| (reassign) | ASSIGNED stays ASSIGNED | DISPATCHER, MANAGER | old work order → `CANCELLED`, new `ACTIVE` one; **no history row** (not a state change); audit `TICKET_REASSIGNED` `{from_crew_id, to_crew_id}` |
| `START_TRAVEL` | ASSIGNED → EN_ROUTE | WORKER in the work order's crew | — |
| `START_WORK` | EN_ROUTE → IN_PROGRESS | WORKER in the work order's crew | — |
| `COMPLETE` | IN_PROGRESS → RESOLVED | WORKER in the work order's crew | `resolved_at`; `COMPLETION` media row; work order → `COMPLETED` + `completed_at` |
| `CONFIRM` | RESOLVED → CLOSED_VERIFIED | CITIZEN, the reporter | `closed_at`; `ratings` row for the resolving work order |
| `DISPUTE` | RESOLVED → DISPUTED_ESCALATED | CITIZEN, the reporter | `DISPUTE` media row; `disputes` row `OPEN` |
| `ACCEPT_DISPUTE` | DISPUTED_ESCALATED → REOPENED | MANAGER | dispute `ACCEPTED`; `resolved_at` cleared; audit `DISPUTE_ACCEPTED` |
| `REJECT_DISPUTE` | DISPUTED_ESCALATED → CLOSED_BY_MANAGER | MANAGER | dispute `REJECTED`; `closed_at`; audit `DISPUTE_REJECTED` |
| `AUTO_CLOSE` | RESOLVED → CLOSED_AUTO | SYSTEM (worker timer, `actor_id` NULL) | `closed_at`; no rating |

The **resolving work order** of a ticket = its latest `COMPLETED` work order (`ORDER BY completed_at DESC LIMIT 1`). Ratings and disputes attach to it (both unique per work order).

### 20.3 Workflow endpoints (P5-01 Part B)
Checks run in the order written; the first failure answers.

| Endpoint | Rules | Success |
|---|---|---|
| `POST /tickets/{id}/triage` `{severity: LOW\|MEDIUM\|HIGH, note?}` | `note` trimmed, ≤ 500, empty → null; unknown ticket → `404 TICKET_NOT_FOUND` | `200` ticket detail (staff view, §17) |
| `POST /tickets/{id}/reject` `{reason}` | `reason` 1–500 after trim (else `422`) | `200` ticket detail |
| `POST /tickets/{id}/assignments` `{crew_id}` | Crew unknown or `is_active = false` → `422 CREW_INACTIVE`. Ticket SUBMITTED/TRIAGED/REOPENED → assign. ASSIGNED with an `ACTIVE` work order of **another** crew → reassign (20.2). ASSIGNED with the **same** crew, or EN_ROUTE/IN_PROGRESS → `409 ACTIVE_WORK_ORDER_EXISTS`. Any other state → `409 TICKET_INVALID_TRANSITION`. A unique violation on `uq_work_orders_ticket_id_active` (race) → `409 ACTIVE_WORK_ORDER_EXISTS`. Crew zone/department may differ from the ticket's (the console only suggests) | `201` `WorkOrderOut` |
| `GET /work-orders/mine?lat&lng` | WORKER. `ACTIVE` work orders of every crew the caller belongs to. `lat`/`lng` both or neither (one alone → `422`); with them: ordered by `ST_Distance` ascending and `distance_m` (1 decimal) filled; without: by `assigned_at` ascending, `distance_m: null`. Max 100 items, no cursor | `200 {items: [WorkOrderItem]}` |
| `POST /work-orders/{id}/status` `{action: START_TRAVEL\|START_WORK}` | Caller not in the work order's crew, or unknown work order → `403 NOT_ASSIGNED_CREW`; work order not `ACTIVE` or ticket not in the action's from-state → `409 TICKET_INVALID_TRANSITION` | `200` `WorkOrderOut` |
| `POST /work-orders/{id}/completion` `{media_key, capture_location: {lat, lng, accuracy_m}, captured_at}` | Crew check as above; work order `ACTIVE` and ticket IN_PROGRESS (else `409`); key must be `uploads/{sub}/{uuid}.jpg` of the caller (other user → `403 MEDIA_KEY_NOT_OWNED`, malformed → `422`); `accuracy_m` 0–10 000; `captured_at` more than 60 s in the future → `422 VALIDATION_FAILED` (field `captured_at`); older than **10 min** at the server → `422 PHOTO_TOO_OLD`; `ST_Distance(ticket.location, capture point) > 50 m` → `422 OUTSIDE_GEOFENCE` with extension member `distance_m` (1 decimal); key already in `ticket_media` → `422` (field `media_key`). The service does not `HEAD` the object (ADR-005, D7-3): a missing photo shows "Photo not available" | `200` `WorkOrderOut` (`status: COMPLETED`, `ticket_status: RESOLVED`) |
| `GET /crews` | MANAGER. All crews ordered by `id` | `200 [{id, name, zone_id, department_id, is_active}]` |

**Ticket detail addition (P5-01 B):** `GET /tickets/{id}` (every viewer allowed by §17) gains `work_order`: the ticket's `ACTIVE` work order, else its latest one, as `{id, crew_id, status, assigned_at, completed_at}`, or `null` — existing columns only; the console uses it for "Current crew" on reassign, the crew app for the work-order id.

`WorkOrderOut` = `{id, ticket_id, crew_id, status, ticket_status, assigned_at, completed_at}`. `WorkOrderItem` = `WorkOrderOut` + `{category_id, severity, location, landmark_text, distance_m}`. The crew app reads the ticket itself (photos, history) with `GET /tickets/{id}` (WORKER scope `CREW`, §17).

### 20.4 Feedback endpoints (P5-02)
| Endpoint | Rules | Success |
|---|---|---|
| `POST /tickets/{id}/confirmation` `{speed_rating, quality_rating, comment?}` | CITIZEN. Ticket not visible to the caller → `404 TICKET_NOT_FOUND`; visible but caller is not the reporter → `403 NOT_TICKET_REPORTER`; ratings integers 1–5; `comment` trimmed, ≤ 500, empty → null; ticket not RESOLVED → `409 TICKET_INVALID_TRANSITION`; rating already exists for the resolving work order (race) → `409 TICKET_INVALID_TRANSITION` | `201` ticket detail (citizen view) |
| `POST /tickets/{id}/disputes` `{reason, media_key}` | CITIZEN; same `404`/`403` as above; `reason` 1–500; key rules as completion; a dispute already exists for the resolving work order → `409 DISPUTE_EXISTS` (checked **before** the status); ticket not RESOLVED → `409 TICKET_INVALID_TRANSITION`. `DISPUTE` media row: `work_order_id` = resolving work order, `capture_location`/`captured_at` NULL | `201` `DisputeOut` |
| `GET /disputes?status&limit&cursor` | MANAGER. `status` = `OPEN` (default) \| `ACCEPTED` \| `REJECTED`; newest first; `limit` 20 (max 100); cursor as §17 | `200 {items: [DisputeItem], next_cursor}` |
| `POST /disputes/{id}/decision` `{decision: ACCEPT\|REJECT, reason}` | MANAGER; unknown dispute → `404 NOT_FOUND` (shared code); `reason` 1–500; dispute not `OPEN` → `409 DISPUTE_ALREADY_DECIDED`; ticket not DISPUTED_ESCALATED → `409 TICKET_INVALID_TRANSITION`. Sets `decided_by`, `decided_at`, `decision_reason` | `200` `DisputeOut` |

`DisputeOut` = `{id, ticket_id, work_order_id, status, reason, created_at, decided_at, decision_reason}`. `DisputeItem` = `DisputeOut` + `{crew_id, ticket: {id, category_id, status, severity, location, landmark_text, zone_id, upvote_count}, photos: {before: [Photo], after: [Photo], dispute: Photo | null}}` — `before` = the ticket's `INITIAL` photos, `after` = the resolving work order's `COMPLETION` photo, `dispute` = the dispute photo; `Photo` = the §17 photo item (presigned `GET`, 15 min). Never `reporter_id`, never a phone number.

### 20.5 Worker timers (P5-02, `worker.civic`, civic pool / `civic_svc`)
- **`civic.auto_close`** every `CIVIC_AUTO_CLOSE_INTERVAL_S` (default 300, runs on start): up to 200 tickets `WHERE status = 'RESOLVED' AND resolved_at < now() - make_interval(secs => CIVIC_AUTO_CLOSE_AFTER_S)` (default 259 200 = 72 h), each in its own short transaction through `TicketTx.move` (`AUTO_CLOSE`, actor SYSTEM); a ticket confirmed or disputed meanwhile fails the `WHERE status` check and is skipped. Pushes after each commit (20.6). Demo: set `CIVIC_AUTO_CLOSE_AFTER_S=120`.
- **`civic.refresh_views`** every `CIVIC_MV_REFRESH_INTERVAL_S` (default 300, runs on start): `REFRESH MATERIALIZED VIEW CONCURRENTLY civic.mv_defect_heatmap`, then `… civic.mv_response_times`, each its own statement with `SET LOCAL statement_timeout = '60s'`; log view name + duration ms. A failure is logged and retried next run.

### 20.6 Push templates (civic, push only; names in `civic.domain.notifications`, texts `en` + `ar` in the worker registry)
| Template | Params | To | Deep link | When |
|---|---|---|---|---|
| `WORK_ORDER_ASSIGNED` | `ticket_ref`, `work_order_id` | every member of the new crew | `citypulse://work-orders/{work_order_id}` | assign / reassign |
| `WORK_ORDER_CANCELLED` | `ticket_ref` | every member of the old crew | `citypulse://work-orders` | reassign |
| `TICKET_RESOLVED` | `ticket_ref`, `ticket_id` | the reporter | `citypulse://tickets/{ticket_id}` | → RESOLVED ("Confirm or dispute") |
| `TICKET_REJECTED` | `ticket_ref`, `ticket_id` | every subscriber | `citypulse://tickets/{ticket_id}` | → REJECTED |
| `TICKET_UPDATED` | `ticket_ref`, `ticket_id`, `status` | upvoters on RESOLVED, CLOSED_VERIFIED, REOPENED, CLOSED_BY_MANAGER; every subscriber on CLOSED_AUTO | `citypulse://tickets/{ticket_id}` | those moves |
| `DISPUTE_DECIDED` | `ticket_ref`, `ticket_id`, `decision` (`ACCEPTED`/`REJECTED`) | the reporter | `citypulse://tickets/{ticket_id}` | dispute decision |

No push to the user who made the change. TRIAGED / ASSIGNED / EN_ROUTE / IN_PROGRESS send nothing to citizens (the ticket history shows them). `dedupe_key` = `"{template}:{ticket_id}:{to_status}:{user_id}"` (reassign: `"{template}:{work_order_id}:{user_id}"`). API actions publish after `COMMIT`; a Redis error there is logged (`push not queued`, template + ticket id) and does **not** fail the request (the change is committed); the timer does the same.

**Managers and disputes (D-M3-31):** managers use only the web console and have no device tokens (the app sends MANAGER to "use the web console"), so FCM cannot reach them. SAD "managers get a push" is met by the console: it polls `GET /disputes?status=OPEN&limit=100` every 30 s, shows the count on the "Disputes" nav item (`99+` cap) and a toast when a new id appears. No notify message is published for a new dispute.

### 20.7 Clients
- **Crew app (P5-03):** `/crew` = `GET /work-orders/mine` with the current position (refresh on open, pull-to-refresh, every 30 s while visible); `/crew/work-orders/:id` = map pin + landmark + `INITIAL` photos + history (`GET /tickets/{ticket_id}`) + one primary action by `ticket_status` (Start travel → Start work → Complete). **Complete:** in-app camera only (no gallery), a **fresh fix** (≤ 10 s old) taken with the photo; a mock location (`GeoPoint.isMocked`) blocks the step with "Turn off mock location" (R-11); distance to the pin shown live (warn > 50 m, still allowed to try); compress → `POST /media/upload-urls {media_type: COMPLETION, count: 1, ticket_id}` → `PUT` (no auth header) → completion with `captured_at` = shutter time (UTC `Z`). `OUTSIDE_GEOFENCE` → "You are 63.4 m from the reported spot (limit 50 m)" + retake; `PHOTO_TOO_OLD` → retake; `409` → reload the work order. Push `WORK_ORDER_*` → `/crew/work-orders/{id}` or `/crew`.
- **Citizen app (P5-04):** ticket detail (`/tickets/:ticketId`) in RESOLVED and `source = REPORTER` → `CpBeforeAfter` (`INITIAL` vs `COMPLETION` photos) + **Confirm & rate** (`CpRatingStars`, optional comment) and **Dispute** (reason + one in-app camera photo, no gallery; upload `media_type: DISPUTE`). Upvoters see status only. Push `TICKET_*` / `DISPUTE_DECIDED` → `/tickets/{ticket_id}`. Cold start from a push tap waits for session restore before routing (§18 follow-up).
- **Web (P5-05):** `/triage` (MANAGER): tabs New (SUBMITTED), Triaged, Reopened, Assigned; triage dialog (severity + note), reject dialog (reason required), assign/reassign dialog on `GET /crews` (suggested first: same `department_id` as the category, then same `zone_id`; inactive crews disabled). `/disputes` (MANAGER): OPEN list with `CpBeforeAfter` (before, after, dispute photo) and a decision dialog (Accept → reopen / Reject → close, reason required); the 30 s badge + toast of 20.6. Category names by `code` from i18n `civic.categories.<CODE>` (falls back to the API name).

### 20.8 Settings
Civic service: none new (50 m and 10 min are domain constants `GEOFENCE_M = 50`, `PHOTO_MAX_AGE_S = 600`). Worker: `CIVIC_AUTO_CLOSE_INTERVAL_S` 300 · `CIVIC_AUTO_CLOSE_AFTER_S` 259200 · `CIVIC_MV_REFRESH_INTERVAL_S` 300 (in `.env.example` and the worker env in `compose.yaml`).

### 20.9 Phase 5 as-built (Gate G6 waived by the team — D-M3-32)

Phase 5 merged to `dev` as P5-01 A (#52) → P5-01 B (#53) → P4-06 (#54) → P5-02 (#56) → P5-05 (#57) → P5-03 (#55) → P5-04 (#58) → P5-03 AC5 report (#59). No Alembic revision. No new table, column, enum, endpoint, state or error code. Each PR passed its unit, integration and lint checks and a live check (P5-01 B4b, P5-02 §4b, P5-03 AC2–AC5 by Moaz, P5-04 §4b by Shahd, P5-05 §4b by Shahd), so the team skipped the separate clean-clone G6 run (2026-12-10). The clean-clone demo rehearsal is in P7-01.

| Topic | As built / decided | Source |
|---|---|---|
| Template sets | The 6 Phase 5 names live in `WORKFLOW_TEMPLATES`; `ALL_TEMPLATES = TEMPLATES \| WORKFLOW_TEMPLATES`. The worker registry test asserts `set(PUSH_TEMPLATES) >= ALL_TEMPLATES` | P5-01 §6 #3, P5-02 R7 |
| Assignment `dedupe_key` | `"{template}:{work_order_id}:{user_id}"` for the first assignment **and** for reassign (confirmed) | P5-01 §6 #2 |
| `pushes_for_move(…, decision=…)` | Raises `ValueError` unless the decision matches the target (`ACCEPTED`↔REOPENED, `REJECTED`↔CLOSED_BY_MANAGER); only `POST /disputes/{id}/decision` passes it, with the mapped value | P5-01 §6 #1, P5-02 §1 |
| Lock order | Ticket `FOR UPDATE` first, then the work order `FOR UPDATE`. Crew actions read the work order unlocked for the crew check (`403 NOT_ASSIGNED_CREW`, also for an unknown id), then lock the ticket and re-read the work order | P5-01 B1 |
| Geofence value | 50 m compared unrounded in PostGIS; `distance_m` and the text are rounded to 1 decimal, so "50.0 m (limit 50 m)" can appear. Clients show the server's number | P5-01 B6 #3 |
| `TicketDetailOut.work_order` | Optional in OpenAPI (always present in responses); clients treat a missing key as `null` | P5-01 B6 #2 |
| Feedback check order | DTOs check types and required fields only; ranges (ratings 1–5, comment ≤ 500, reason 1–500) and the media key are checked by the use case **after** `404`/`403`. A body with a wrong type still answers `422` first | P5-02 §1, §6 #2 |
| Dispute history row | `reason = NULL`; the citizen's text lives only in `disputes.reason` (upvoters reading the history never see it). The decision row carries the manager's reason. Kept as built | P5-02 §6 #4 |
| Auto-close run | A database error ends the run (logged by class name); the rest are taken next interval. Push texts say "72 hours" also with the demo value `CIVIC_AUTO_CLOSE_AFTER_S=120` | P5-02 §6 #3, #5 |
| Lost-response rule (clients) | Confirm, dispute and crew actions carry no `Idempotency-Key`. A **resend** answered `409 TICKET_INVALID_TRANSITION` whose `current_status` equals the action's target counts as success (crew: EN_ROUTE / IN_PROGRESS / RESOLVED; citizen: CLOSED_VERIFIED / DISPUTED_ESCALATED). For disputes a resend answered `409 DISPUTE_EXISTS` also counts. On a first send both stay errors | P5-03 §1, P5-04 §9 |
| Crew list refresh | `/crew` refreshes on open, pull-to-refresh, every 30 s while the route is on top and the app is in the foreground, and when the route comes back on top. A missing id after a cold start waits for the first `mine`, refetches once, then shows "This job is no longer assigned to your crew" | P5-03 §1, §10 |
| Completion fix | Newest fix older than 10 s → race the next stream fix against a one-shot fix for up to 5 s; none → "Waiting for GPS…", nothing sent | P5-03 §1 |
| Push taps | A tap while the session is restoring (or signed out) is held and opened after restore / sign-in if the role allows it. Crew pushes route with `Routes.crewWorkOrder(id)` / `Routes.crew` | P5-04 §1, §9 |
| `CpRatingStars` | Speed end labels "Very slow" / "Very fast"; quality end labels "Very poor" / "Excellent" | P5-04 §9 |
| `CpBeforeAfter` | Shows capture **time** only, no "distance from pin": `PhotoOut` has no capture position (both clients). Web disputes use 3 panes (Before, After, Citizen's photo in an orange frame); a card list refetches **once** on an image error, after that a failing photo shows "Photo not available" | P5-04 §9, P5-05 §9 |
| Suggested crews (web) | Active crews ordered: same department **and** zone → same department, other zones → others (same zone first); inactive crews last, in their own "Inactive" section, disabled | P5-05 §9 (replaces the §20.7 wording) |
| Dispute toasts | When one poll finds several new disputes, only the newest gets a toast; every new id is still counted, none toasts twice | P5-05 §6 #2 |
| Console error UX | `TICKET_INVALID_TRANSITION` / `TICKET_NOT_FOUND` (triage) and `DISPUTE_ALREADY_DECIDED` / `TICKET_INVALID_TRANSITION` / `NOT_FOUND` (decision) close the dialog, reload and toast. `ACTIVE_WORK_ORDER_EXISTS` (reload) and `CREW_INACTIVE` (crews reloaded) stay inline in the assign dialog | P5-05 §9 |
| Measured | Integration suite 74 passed (P5-02); backend 2 018 passed (P5-02); mobile 1 039 tests (P5-04); web 607 tests (P5-05). Live: assignment → completion → confirm through the gateway with the emulator 10 m / 80 m from the pin (P5-03 AC2–AC3) | reports §4 |

### 20.10 Phase 5 follow-ups (M4 technical debt unless a later task takes them)
| # | Item | Source | Taken by |
|---|---|---|---|
| 1 | Two civic timing tests flake on loaded Windows laptops: `test_redis_down_second_intake_is_fast_and_leaves_no_future` (< 0.1 s) and `test_fifty_timed_out_reads_leak_no_connection` | P5-01 B6 #1, P4-06 §6 #1 | **P6-05** |
| 2 | `kyc_status_screen` push filter → `event.isKyc` (unknown future templates must not reach the KYC toast) | P5-04 §6 #1 | P7-05 |
| 3 | `CpMap` `onStyleLoaded` pass-through, then the crew's own position on the work-order map | P5-03 §6 #1, §9 | M4 debt |
| 4 | Capture position on `PhotoOut` (distance from pin on before/after) — a contract change | P5-04 §9, P5-05 §6 #1 | M4 debt |
| 5 | `Idempotency-Key` on confirm / dispute / crew actions instead of the client lost-response rule | §20.9 | M4 debt |
| 6 | Lost-response memory survives closing the confirm sheet | P5-04 §6 #2 | M4 debt |
| 7 | Unused web keys `pages.triage.empty*`, `pages.disputes.empty*` | P5-05 §6 #4 | **P6-02** (i18n clean-up) |
| 8 | Notification-permission check on the demo device | P5-04 §6 #4 | P7-01 runbook |
| 9 | Language switch in the app (only in the debug Design kit today) | P5-04 §6 #5 | M4 debt (console switch: **P6-02**) |

---

## 21. Phase 6 admin, analytics & hardening contract (kickoff, 2026-12-10 — D-M3-33)

Fills the gaps SAD Table 4.4 leaves for FR-14 and QA 5.5 ("GET/POST/PATCH `/departments`, `/categories`, `/zones`, `/crews`, `/crews/{id}/members`; no deletes, rows set `is_active = false`; `409 CODE_ALREADY_EXISTS`, `422 INVALID_GEOMETRY`" and the three `/analytics/*` rows). **No new table, column, enum, state or error code. One route is added: `DELETE /crews/{id}/members/{user_id}`** (a membership is a join row with no history of its own; see the design-change log). All routes below are in civic, tag `Admin & Analytics`, MANAGER only unless written otherwise.

### 21.1 Config writes (P6-01)
**Common rules**
- Bodies are `extra="forbid"`; strings are trimmed; `name` 1–80 characters; `display_name` 1–120. A `PATCH` with no field → `422 VALIDATION_FAILED`.
- `code` (departments, categories): `^[A-Z][A-Z0-9_]{1,39}$`, set on create, **never changed** (clients key i18n on it). A duplicate code, or a unique violation in a race → `409 CODE_ALREADY_EXISTS` (detail names the code).
- Unknown id in the path → `404 NOT_FOUND`. A referenced `department_id` / `zone_id` that does not exist → `422 VALIDATION_FAILED` with `errors[].field` (inactive rows may be referenced).
- No `DELETE` on departments, categories, zones or crews: `PATCH {is_active: false}` deactivates. Existing tickets, work orders and history never change because of a config write.
- Every successful write adds one `civic.audit_log` row in the same transaction: `action` `CONFIG_CREATED` / `CONFIG_UPDATED` / `CREW_MEMBER_ADDED` / `CREW_MEMBER_UPDATED` / `CREW_MEMBER_REMOVED`; `target_type` `department` / `category` / `zone` / `crew` / `crew_member`; `target_id` the id (`"{crew_id}:{user_id}"` for members); `details` = `{fields: [changed field names], is_active?}`. Never a name, a `display_name` or a geometry in `details`.
- Category cache: D5-2 unchanged (60 s TTL, no explicit clear). A new or changed category reaches `GET /categories` within ≤ 60 s — this is the QA 5.5 measurement (P7-03).

| Endpoint | Rules | Success |
|---|---|---|
| `GET /departments` | All, ordered by `id` | `200 [DepartmentOut]` |
| `POST /departments` `{code, name}` | as above | `201 DepartmentOut` |
| `PATCH /departments/{id}` `{name?, is_active?}` | Deactivating a department hides its categories from `GET /categories` and intake rejects them (already true) | `200 DepartmentOut` |
| `GET /categories` | **Any role, unchanged:** active categories of active departments only (P6-01 fixes the catalog query to `c.is_active AND d.is_active`, matching intake), cached 60 s | `200 [CategoryOut]` |
| `GET /categories?include_inactive=true` | MANAGER only (others → `403 AUTH_ROLE_FORBIDDEN`); every category, ordered by `sort_order`, `id`; read from PostgreSQL, not the cache | `200 [CategoryOut]` |
| `POST /categories` `{code, name, department_id, sla_hours, sort_order?}` | `sla_hours` 1–720; `sort_order` 0–32 767, default `max(sort_order) + 1` | `201 CategoryOut` |
| `PATCH /categories/{id}` `{name?, department_id?, sla_hours?, sort_order?, is_active?}` | — | `200 CategoryOut` |
| `GET /zones` | unchanged | `200 [ZoneOut]` |
| `POST /zones` `{name, boundary}` | Boundary rules below | `201 ZoneOut` |
| `PATCH /zones/{id}` `{name?, boundary?, is_active?}` | A new boundary does **not** re-zone existing tickets | `200 ZoneOut` |
| `GET /crews` | unchanged | `200 [CrewOut]` |
| `POST /crews` `{name, zone_id, department_id}` | — | `201 CrewOut` |
| `PATCH /crews/{id}` `{name?, zone_id?, department_id?, is_active?}` | Inactive → no new assignment (`422 CREW_INACTIVE`, §20.3); its `ACTIVE` work orders continue | `200 CrewOut` |
| `GET /crews/{id}/members` | Unknown crew → `404 NOT_FOUND`; ordered by `is_lead` desc, `joined_at` | `200 [CrewMemberOut]` |
| `POST /crews/{id}/members` `{user_id, display_name, is_lead?}` | New member → `201`. Already a member → `200` with `display_name` / `is_lead` updated when given (audit `CREW_MEMBER_UPDATED` only if something changed). Civic cannot check the user's role (rule 6): the console offers only WORKER staff from `GET /api/identity/staff?role=WORKER` and copies `full_name` into `display_name`. A user may be in several crews | `201` / `200 CrewMemberOut` |
| `DELETE /crews/{id}/members/{user_id}` | Not a member → `404 NOT_FOUND`. The worker loses that crew's work orders at the next `GET /work-orders/mine` and gets `403 NOT_ASSIGNED_CREW` on them | `204` |

Shapes: `DepartmentOut = {id, code, name, is_active, created_at}`. `CategoryOut` (additive) `= {id, code, name, department_id, sla_hours, sort_order, is_active}`. `ZoneOut` and `CrewOut` unchanged. `CrewMemberOut = {crew_id, user_id, display_name, is_lead, joined_at}`.

**Zone boundary (`422 INVALID_GEOMETRY`, `errors[].field` = `boundary`):** GeoJSON `Polygon` with **one** ring (no holes in M3); ring closed (first = last position); 4–500 positions; each `[lng, lat]` with `lng` −180..180, `lat` −90..90; PostGIS `ST_IsValid` true and area > 0. Overlapping zones are allowed: intake picks the lowest active `id` that covers the point (as built, §18).

### 21.2 Analytics (P6-01, FR-14)
**Common rules:** `from` / `to` are ISO 8601 with an offset or `Z`. Defaults: `to` = now, `from` = `to` − 30 days. `from ≥ to` → `422` (field `from`); window > 90 days → `422` (field `from`), both `VALIDATION_FAILED`. Each query runs with `SET LOCAL statement_timeout = '5s'`; a timeout or a lost database → `503 SERVICE_UNAVAILABLE` (`retryable: true`). The views are refreshed every 5 min (§20.5), so numbers can be up to 5 min old; clients say so.

| Endpoint | Rules | Success |
|---|---|---|
| `GET /analytics/heatmap?category_id&from&to&bbox` | `bbox` = `min_lng,min_lat,max_lng,max_lat` (4 numbers, valid ranges, min < max; else `422`, field `bbox`). **No `from`/`to`** → read `mv_defect_heatmap` ("open now", `source: "view"`). **`from` or `to` given** → live query on `civic.tickets` with the view's open statuses and grid, `created_at` in `[from, to)` ("open now, reported in the window", `source: "live"`, D-M3-24). Without `category_id` the cells are summed across categories (`category_id: null`); an unknown `category_id` → empty collection. At most 5 000 features, largest `open_count` first; `truncated: true` when cut | `200` GeoJSON `FeatureCollection` |
| `GET /analytics/response-times?group_by=crew\|category&from&to` | `group_by` required (`crew` or `category`, else `422`). Rows from `mv_response_times` with `resolved_at` in `[from, to)`; `p50` / `p90` = `percentile_cont` of `minutes_to_resolve`, 1 decimal; groups with no rows omitted; ordered by `group` | `200 {rows: [{group, p50_minutes, p90_minutes, count}], overall}` |
| `GET /analytics/crew-ratings?from&to` | `ratings` joined to `work_orders` for `crew_id`, `ratings.created_at` in `[from, to)`; averages 2 decimals; crews with no ratings omitted; ordered by `crew_id` | `200 {rows: [{crew_id, avg_speed, avg_quality, count}], overall}` |

- Heatmap feature: `{"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]}, "properties": {"category_id": 1, "open_count": 3}}`. The point is the grid point of a 0.002° cell (about 190 m × 220 m in Cairo). Foreign members on the collection: `cell_size_deg: 0.002`, `source`, `truncated` (RFC 7946 allows them).
- `group` is the crew id or the category id (integer); clients take names from `GET /crews` and `GET /categories?include_inactive=true`. `overall` = the same numbers over all rows (`{p50_minutes, p90_minutes, count}` / `{avg_speed, avg_quality, count}`), or `null` when `count` is 0 — the KPI tiles use it.
- Response time = from the assignment of a work order to the ticket's first RESOLVED after it (the view's definition, §4.2).

### 21.3 Console (P6-02, P6-03, P6-06)
- Routes (all MANAGER): `/analytics` (P6-02); `/admin` → redirect to `/admin/departments`; `/admin/departments`, `/admin/categories`, `/admin/zones` (P6-03, which also builds the admin layout and its sub-navigation); `/admin/crews`, `/admin/staff` (P6-06). Public: `/set-password` (P6-06; staff set or reset a password with the OTP `RESET` flow, D-M3-25). Admin sub-pages are registered in `pages/admin/adminRoutes.tsx` (child routes of the guarded `/admin`) and `pages/admin/adminNav.ts` (sub-navigation), both created by P6-03; each task adds only its own lines there and in `app/router.tsx`.
- Analytics page: KPI row (`CpKpiTile`: open defects = sum of heatmap `open_count`; median response time = `overall.p50_minutes`; average rating = `overall.avg_quality` with speed under it; open disputes = count of `GET /disputes?status=OPEN&limit=100`, `99+`), heatmap on MapLibre with the DS §7 amber ramp (never red) and a category filter, response-time bars by crew or category (p50 bar + p90 marker, minutes), crew-ratings table, period filter (7 / 30 / 90 days) in the URL. Charts are plain SVG/CSS bars (DS §7 rules: no pie, no 3-D, units shown) — **no new chart dependency**.
- Admin pages: tables (`CpDataTable`) with create / edit dialogs (`CpDialog`) and an Active switch (deactivate asks for confirmation and says what it hides); `code` shown read-only after create. Zones: a map polygon editor built on MapLibre sources/layers (click to add a vertex, drag a vertex, undo, close, clear) plus "paste GeoJSON" — **no draw-plugin dependency**. `INVALID_GEOMETRY` and `CODE_ALREADY_EXISTS` show under the field.
- Crews & members: crew table + dialogs; member panel lists `GET /crews/{id}/members`, adds from WORKER staff (`GET /api/identity/staff?role=WORKER`, searchable), lead toggle (POST again), remove (DELETE, confirm). Staff page: `GET/POST/PATCH /api/identity/staff` (role change, activate / deactivate). Phone numbers are shown to the manager but never put in a URL, a query key or a log.
- Console language switch (P6-02, from §18 follow-ups): English / العربية in the header, saved in `localStorage` (`try`/`catch`), sets `lang` and `dir` on `<html>`; every console page must read correctly in RTL.

### 21.4 Hardening and evidence (P6-04, P6-05)
- **Contract tests (P6-04):** a checked-in table of every SAD Table 4.3–4.5 row plus the M3 additions (ADR-011 call routes, §21 member `DELETE`, `include_inactive`) — method, path, tag, roles, success status, error codes — compared with `docs/api/openapi-*.json`: every row exists with its tag and documents its codes; every route in OpenAPI is in the table.
- **Security tests (QA 5.3, P6-04):** a role matrix over every route from OpenAPI (no token → `401 AUTH_REQUIRED`, wrong role → `403 AUTH_ROLE_FORBIDDEN`, except the public routes); live checks against the stack: anonymous and tampered/expired presigned access to both buckets → `403`; no phone number, OTP, bearer token, presigned signature or SDP in any container log after the e2e flows; `pg_dump` of `identity_db` holds no plaintext National ID; every Nginx error (`404` unknown `/api/*`, `413` oversized SOS, `429`, `502` with civic stopped) is problem+json. Database: one revision per package revokes `UPDATE`, `DELETE` on the insert-only tables (`audit_log` ×3, `ticket_status_history`, `emergency_status_history`) and every write on `alembic_version` from the runtime logins. Storage: `kyc-private` gets MinIO SSE-S3 (bucket default encryption, KMS key from `make keys`).
- **End-to-end and resilience (P6-05):** black-box tests through the gateway against the running stack (`make e2e`): civic repair loop to a rating visible in `GET /analytics/crew-ratings`; dispute → manager decision; SOS → console `alert.new` < 1 s → close → archive row; new department + category visible to a citizen within 65 s and usable in a report. Fault tests (`make resilience`): worker `SIGKILL` during 50 reports → 0 lost; PostgreSQL paused 20 s during SOS → `201` within 500 ms and archive catches up; Redis stopped for 5 s, then started (P7-02 stimulus) → the §18 rule (first `503` ≤ 4 s, every later request ≤ 1 s) and recovery; a poison `civic.intake` entry → `.dlq` after 5 deliveries, `make dlq-list` / `make dlq-replay`. Results go to `docs/m3/qa/` and feed M4.

### 21.5 Phase 6 as built (Gate G7 waived by the team — D-M3-34)

Phase 6 merged to `dev` as P6-01 (#62, live-check docs #63) → P6-03 (#64) → P6-02 (#65) → P6-06 (#66) → P6-05 (#67) → P6-07 (#68) → P6-04 (#69). Alembic: one revision per package (P6-04 REVOKEs). No new table, column, enum, state or error code.

| Topic | As built / decided | Source |
|---|---|---|
| No-op `PATCH` | A `PATCH` whose values equal the stored ones answers `200` and writes **no** audit row | P6-01 |
| Admin transactions | `AdminConfigRepository.begin()` = one transaction per request | P6-01 |
| Zone editor checks | The client blocks only real edge crossings; self-touching shapes go to the server (`422 INVALID_GEOMETRY`) | P6-03 |
| Admin `403` | An API `403` on an admin page shows an error state, not the role screen | P6-03 |
| Query keys | Shared `queryKeys.civic.departments()`; staff list under `queryKeys.identity.staff()`; worker picker `identity.staff({role:'WORKER', scope:'all'})`; member list `[...civic.crews(), crewId, 'members']`. Staff writes invalidate the `identity.staff()` prefix, crew writes `civic.crews()` | P6-03, P6-06 |
| Heatmap | `?map=now\|period` in the console URL picks view vs live query; the first heatmap call is sent without `bbox` | P6-02 |
| Worker picker | `GET /api/identity/staff?role=WORKER&limit=100`, cursor followed for at most 5 pages (500), active only, current members hidden | P6-06 |
| Crew member UI | Member count shows "—" until the drawer is opened (no bulk count route). Inactive crews have no "Add worker"; `CREW_INACTIVE` shown inline | P6-06 |
| Own staff row | Read-only in the console (role and Active), matching identity's `422` for self role change / self deactivation | P6-06 |
| `/set-password` errors | `410 OTP_EXPIRED` and `429 OTP_ATTEMPTS_EXCEEDED` → back to step 1 ("request a new code"); `429 OTP_LIMIT` / `503` → §18 wait with countdown; `422 OTP_INVALID` → under the code (server's neutral text); `422` on `new_password` → under the password. Resend replaces `otp_id` and clears the code. Step 1 always shows the neutral "If this number has an account…" text | P6-06 |
| Phone privacy (console) | Phone numbers only in the staff table and dialogs; tests check query and mutation caches, URLs, toasts and console output | P6-06 |
| Contract + matrix | 67 table rows = 67 OpenAPI operations (18 identity, 35 civic, 14 emergency); role matrix 305 calls, 0 unexpected | P6-04 |
| `kyc-private` | MinIO SSE-S3 bucket default encryption, KMS key from `make keys`; new KYC objects show `AES256` in `mc stat` | P6-04 |
| `otp_attempts.phone_number` | Holds phone numbers by design (§15); the QA 5.3 dump check allows it explicitly | P6-04 |
| e2e / resilience | `make e2e` 4/4 (E4 category visible 56.5 s); F1 0 lost, drain 2.4 s; F2 SOS `201` p95 59.7 ms with PostgreSQL paused, archive catch-up 0.3 s; F3 see §18; F4 5 deliveries → `.dlq`. A malformed `civic.intake` entry goes to the DLQ on delivery 1 (`PermanentError`) | P6-05, P6-07 |
| Flaky timing tests | Both civic timing tests 20/20; fifty-reads allows one slow read among the last 49 (first read strict). A first-read failure is a product problem (P3-06 area) | P6-05 |

### 21.6 Phase 6 follow-ups
| # | Item | Source | Taken by |
|---|---|---|---|
| 1 | Console login converts Arabic-Indic / Persian digits (today `401`); one shared `shared/lib/digits.ts` used by login, admin-staff, set-password | P6-06 §6 #2 | **P7-04** |
| 2 | Gateway `Retry-After` on `429` / `503` and `trace_id` in Nginx problem bodies; remove the 3 xfails | P6-04 | **P7-01** |
| 3 | Six operations document FastAPI's default `422` instead of problem+json (runtime already correct or unreachable); fix the OpenAPI docs, remove the xfails | P6-04 | **P7-01** |
| 4 | `tests/resilience` F3 bound → §18 rule: requests sent before civic detects Redis is down may take up to 4 s to answer `503 INTAKE_UNAVAILABLE`; once the first `503` is returned, every later request answers within 1 s. Nothing may hang. The P7 script measures the 1 s bound after the first `503` and records the slow requests before it | D-M3-34 | **P7-02** |
| 5 | Civic map page `h-96` (0 px below `xl`) and its table showing API category names instead of `categoryLabel` | P6-02 review | **P7-04** (before the demo) |
| 6 | Console `ready` frame to close the `GET /active` registration window | P6-07 §9 | M4 debt + risk (D-M3-35: no protocol change after the freeze) |
| 7 | Track sockets follow the feed-loss rule (citizen app can miss a status frame in the gap) | P6-07 §6 | M4 debt + risk (D-M3-35) |
| 8 | Move the copied admin helpers (`ActiveSwitch`, `ConfirmDialog`, `FormBits`) to `shared/ui` | P6-06 | M4 debt |
| 9 | `make help` hides targets with digits (`e2e`) | P6-05 §10 | **P7-01** |
| 10 | English zone / crew / department names in the Arabic console; duplicate open-disputes request | P6-02 review | M4 debt |
| 11 | OpenFreeMap tile gaps | P6-02 review | **P7-01** runbook |
| 12 | Per-service MinIO users; `otp_attempts` phone retention | P6-04 | M4 debt |
| 13 | Four unexplained one-off failures in one full P6-04 run (named in its report); reopen if any recurs | P6-04 §5 | watch |

---

## 22. Phase 7 evidence & release contract (kickoff, 2026-12-14 — D-M3-35)

Phase 7 turns the built system into M3 evidence and a release. **No new table, column, enum, endpoint, state, error code, stream or WebSocket frame.** Product code changes only for the polish items in §22.9. Test tooling, scripts, docs and one local-only identity CLI subcommand (§22.3) are added.

### 22.1 Team and order
Only **Moaz** and **Shahd** take Phase 7 tasks (D-M3-35). Two lanes run in parallel, one task at a time per laptop:

| Lane | Laptop | Order | Reviewer of the lane's PRs |
|---|---|---|---|
| Moaz | demo laptop (Windows 11, 32 GB) + the Mac for P7-06 | P7-01 → P7-03 → P7-06 (optional) | Shahd |
| Shahd | backup demo laptop (Windows 11, 32 GB, `citypulse_pixel`) | P7-02 → P7-04 → P7-05 | Moaz |

Merge order on `dev`: P7-01 and P7-02 in any order → P7-04 (after P7-01: regenerated API types) → P7-03 → P7-05 last → P7-06 when the Mac is free.

### 22.2 Evidence contract (every QA task)
- **Folder per scenario:** `docs/m3/qa/<folder>/` — `qa51/`, `qa52/`, `resilience/` (exists), `qa53/` (exists), `qa54/`, `qa55/`, `web-e2e/`, `mobile-e2e/`, `clean-clone/`, `ios/`. Each holds `results.md` (written by the agent), `runs.md` when a script generates the per-run tables (the existing generated `resilience/results.md` and `qa53/results.md` stay; their analysis goes in `analysis.md`), one raw JSON per run (`<scenario>-<UTC stamp>.json`), small aggregated CSVs, and `graphs/*.png`. The index `docs/m3/qa/README.md` is written by P7-05.
- **`results.md` layout:** (1) run header — date and time (UTC), `git rev-parse --short HEAD`, laptop (CPU, RAM, OS), Docker Desktop CPU/RAM limits, stack mode (`docker compose up` defaults or `make demo`), exact command, tool versions (k6, Playwright, Flutter); (2) the scenario in the six M1 parts (source, stimulus, artifact, environment, response, response measure, from SAD Tables 3.7, 3.8 and 6.1); (3) method; (4) results table `Measure | Target | Measured | Pass`; (5) graphs with one-line captions; (6) interpretation — what the numbers show, which tactic/ADR explains them, limits and threats to validity; (7) **"For the M3 PDF"** — a ready table (scenario, method, stimulus, measure, target, result, pass) and the graph file names; (8) **"For M4 (ATAM)"** — the numbers the ATAM draft waits for (§7 of the draft: SOS p95, `alert.new` p95, QA 5.2 lost/availability, time-to-visible, restarts, first-try rate, analytics p95, time-to-healthy), each with its unit.
- **Graphs** are generated by a committed script from committed data (never drawn by hand or edited): PNG, 1600 × 900, title, axis labels with units, the target drawn as a labelled line, fault windows as shaded bands, colour-blind-safe colours, no 3D or pie charts. Scripts run with `uv run --with matplotlib python <script>` so no lockfile changes.
- **Never in evidence:** tokens, phone numbers, presigned URLs, stream payloads, National ID numbers, face photos, real names of test users (QA 5.4 uses P1..Pn). Scripts redact before writing; reviewers grep for `+20`, `eyJ`, `X-Amz-` before merging.
- **Repeat rule:** a measured claim comes from ≥ 3 runs (QA 5.4: ≥ 5 sessions) unless the task says otherwise; report every run, failed ones included, and say which run the PDF quotes.

### 22.3 QA 5.1 — SOS receipt and console alert (P7-01)
- **Tool:** k6 sends `POST /api/emergency/sos` (panic `UNCLASSIFIED`, < 10 KB, fresh `Idempotency-Key`) through the gateway at a constant arrival rate, then `POST /{id}/cancel` after ~2 s so each citizen has one active alert at a time. A console listener (Python, reusing `backend/tests/e2e/client.py`) keeps **two** dispatcher sockets (Dina, Karim) open and records `alert.new` arrival per alert id. A verifier joins both on `emergency_id`. Same host, wall clock in ms.
- **Load users:** `python -m identity.cli load-citizens --count N` upserts CITIZEN / `UNVERIFIED` users with ids `7c1a0000-0000-4000-9000-<12 hex>` and phones `+2010900<5 digits>`, password = `SEED_USER_PASSWORD`. It refuses to run when `APP_ENV=demo`, is never part of the seed manifest, and the users disappear with `make reset`. k6 logs them in during setup within the gateway login limit (10/min, burst 5).
- **Runs:** **R1 normal** — 2 SOS/s for 3 min with 20 load citizens, nothing else running; **R2 busy** — the same while `make load-qa52 ARGS="--rate 300 --duration 5m --no-faults"` runs (shows ADR-001: civic load does not slow SOS). Three runs each.
- **Measures:** SOS `201` p50/p95/p99/max (**p95 < 500 ms**); `alert.new` latency per console = frame arrival − SOS send (**p95 < 1 s**); missing alerts (a `201` not seen on a console within 5 s) **= 0**; non-`201` answers (other than a documented `200` re-attach) **= 0**.
- **Analytics probe (M4 #9):** 30 sequential requests to each of `GET /api/civic/analytics/heatmap`, `/response-times`, `/crew-ratings` as Mona after the runs; p50/p95 per endpoint.

### 22.4 QA 5.2 and fault injection (P7-02)
- **Official runs:** each from `printf 'reset\n' | make reset`, then `make load-qa52 ARGS="--rate 300 --duration 5m --faults 60,90,100,170"` × 3, plus one `--no-faults` baseline. Pass = the existing verdict (`lost=0`, `failed=0`, `queued_left=0`, `dup_tickets=0`, availability ≥ 99.9 %, k6 thresholds).
- **Time series:** `run-qa52.sh --timeseries` keeps k6's per-request output in `tests/load/out/` (gitignored) and an aggregator writes 5 s buckets to `docs/m3/qa/qa52/qa52-<stamp>-series.csv` (sent, `202`, non-`202`, intake p50/p95/max).
- **Graphs:** requests per 5 s and non-`202` count with the four fault times shaded; intake latency p50/p95 per 5 s with the 500 ms line; queued → final time distribution; the three official runs side by side (lost, availability, p95, drain).
- **Resilience:** `tests/resilience` F3 stops Redis for 5 s, then starts it, and follows §18 (§21.6 #4): the first `503 INTAKE_UNAVAILABLE` ≤ 4 s, every request after the first `503` ≤ 1 s, nothing hangs; then a full `make resilience` and one graph per scenario.

### 22.5 QA 5.5 and QA 5.4 (P7-03)
- **QA 5.5 protocol:** `make reset` → `make load-qa52 ARGS="--rate 300 --duration 10m --no-faults"` → at about +60 s a **person** (manager role, stopwatch on screen) uses the console only: department **Park Maintenance** (`PARK_MAINT`), category **Damaged playground equipment** (`PLAYGROUND_DAMAGE`, SLA 72 h) under it, crew **Park Maintenance Crew 1**, member Tarek. An observer script (`make qa55`) polls the API as Mona and as citizen Nour, timestamps when each object appears, sends one report in the new category as soon as Nour's `GET /categories` shows it, and records every container's `RestartCount` and `State.StartedAt` before and after. Nobody runs a `docker compose` command during the exercise except the load. ×2 runs.
- **QA 5.5 measures:** human time from start to the member added (**< 2 h**); category visible to the citizen after its creation (**≤ 60 s**, D5-2 cache TTL, plus the poll interval); the report in the new category `ACCEPTED`; **container restarts = 0**; intake availability during the exercise ≥ 99.9 % and intake p95 before / during / after.
- **QA 5.4 protocol:** facilitated sessions (target 8, minimum 5) on the demo stack: each tester signs up with a phone number they are given, reads the OTP from the facilitator (console provider) or receives it from the SMS gateway phone, pins an address, scans their own synthetic demo card (`make_demo_card.py --face`, output only in `local/`, deleted after the session) and takes the blink selfie. Testers are named P1..Pn; consent line read before the session.
- **QA 5.4 measures (from `identity_db`, read-only, `make qa54-stats`):** sign-up duration = first OTP request → first KYC submission (**< 3 min**), KYC decision time (submission → decision), **first-try rate = first KYC record `VERIFIED` (target ≥ 85 %)**, rejection reasons; plus the facilitator's stopwatch and a 1–7 ease score per tester. Small-sample limits stated in the interpretation.
- **Amendment D-M3-36 (2026-12-15) — how these were actually measured.** No human operator or testers were available within the Phase 7 time box. **QA 5.5:** two **automated console runs** — Playwright performs the operator steps in the web console during the 10-min load (`make qa55 ARGS="--auto-go"`); the observer measures from its own clock. **Human operator time: NOT MEASURED.** **QA 5.4:** no facilitated sessions; an **automated API walkthrough** (n = 8, plus a repeat batch of 8) with synthetic cards exercises sign-up and the KYC pipeline. The liveness check rejects the card-cropped selfie by design (8/8), so the walkthrough proves the pipeline runs end to end, not a first-try rate. **The ASR-03 citizen measures (≥ 85 % first try, < 3 min, ease) are NOT MEASURED WITH USERS.** `docs/m3/qa/qa54/PROTOCOL.md` and `sessions-template.csv` are ready for a real study (local stack, console SMS only — never the SMS gateway with the `+2010950000NN` numbers). Every automated result is labelled as automated in its JSON, graphs, `results.md`, the README and the reports, and must stay so in the M3 PDF and M4.

### 22.6 Web and mobile end-to-end (P7-04, P7-05)
- **Web:** `@playwright/test` (Chromium) as a web devDependency; specs in `frontend/web/e2e/`, config `frontend/web/playwright.config.ts`, `npm run test:e2e` against the gateway (`http://localhost:8080`, console rebuilt into the gateway image). Not part of Vitest or web CI. One worker, serial. Logins stay within the gateway login limit; the web refresh token lives in `sessionStorage` (§13), which Playwright's `storageState` does not keep. Results and PDF screenshots in `docs/m3/qa/web-e2e/`.
- **Mobile:** `frontend/mobile/integration_test/` — civic report (Sara) and SOS (Ali) against the live stack on the emulator after `make android-ports`; onboarding on in-process fakes (no live OTP). Run with `flutter test integration_test/<file> -d <emulator> --dart-define-from-file=env/local.json`. Not part of mobile CI (needs an emulator); `flutter analyze` covers the files. Results in `docs/m3/qa/mobile-e2e/`.

### 22.7 Docs, diagrams and runbooks
- **`README.md` (root, P7-05):** what CityPulse is, architecture summary (containers, styles, tactics with ADR links), quick start (one command), demo credentials (seed accounts and the local `SEED_USER_PASSWORD` default), repository map, how to run every test suite, QA evidence index, design changes (ADR-010..014), team and how contributions are shown (`git shortlog -sne`), known limits.
- **`docs/m3/CONFORMANCE.md` (P7-05):** every C4 container and Level 3 component (SAD Tables 3.2, 3.4–3.6) → package / module / folder → the rule that guards it (import-linter contract, ESLint boundaries, `tool/check_layers.sh`, CI job, contract test, role matrix); erosion-prevention section; `tests/conformance/check_conformance.py` fails if a listed path or rule file is missing.
- **Diagrams (P7-05):** `c4-level1-context`, `c4-level2-container`, `c4-level3-emergency`, `c4-level3-identity`, `deployment.mmd`, `seq-ekyc-onboarding.puml`, `seq-sos-live-tracking.puml` updated to ADR-011..014 (no Twilio, Mapbox or cloud VM; WebRTC call with WebSocket signalling, SMS gateway phone, OpenFreeMap + Nominatim, presenter laptop, digit classifier); ERDs refreshed from the migrations; PNGs re-rendered into `docs/diagrams/png/`. Project diagram rules apply (C4 labels, legends, no crossing lines or overlapping labels).
- **Demo set-up (P7-01, P7-04):** written as `docs/m3/DEMO_RUNBOOK.md` and `docs/m3/DEMO_SCRIPT.md`; both removed on 2026-12-16 (D-M3-38). The demo-stack rules now live in `README.md`, section "Demo day".
- **ADR files:** `docs/adr/` is protected; P7-05 checks it against §6 and the design-change log and proposes fixes in its report §9; the Phase 7 wrap-up applies them.

### 22.8 Gate G8 and release
G8 passes when: P7-01..P7-05 are merged (P7-06 optional); `docs/m3/qa/` holds results for QA 5.1, 5.2 (+ F1–F4), 5.3 (re-run after P7-01), 5.4 and 5.5 plus web and mobile E2E; the clean clone worked on both laptops (Moaz with `make demo` in P7-01, Shahd following only the README in P7-05); the Phase 7 wrap-up docs PR is merged. Then `dev` → `main` with a merge commit, tag `m3-phase-7`, and tag **`m3-submission`** on the same commit (only after `git log -1` on `main` shows the merge).

### 22.9 Polish items taken in Phase 7
| Item | Source | Task |
|---|---|---|
| Arabic-Indic / Persian digits on console login, staff, set-password | §21.6 #1 | P7-04 |
| Gateway `Retry-After` on `429` / `503`, `trace_id` in gateway problem bodies | §21.6 #2 | P7-01 |
| OpenAPI `422` docs for six operations | §21.6 #3 | P7-01 |
| `tests/resilience` F3 bound → §18 rule | §21.6 #4 | P7-02 |
| Civic map height below `xl`, table `categoryLabel` | §21.6 #5 | P7-04 |
| `make help` shows targets with digits | §21.6 #9 | P7-01 |
| OpenFreeMap tile gaps, notification permission on the demo device | §21.6 #11, §20.10 #8 | P7-01 runbook |
| `kyc_status_screen` push filter → `event.isKyc` | §20.10 #2 | P7-05 |
| OTP "resend allowed at" absolute time | §16 (P2-04 §6 #5) | P7-05 |
| ERD refresh + `severity DEFAULT 'MEDIUM'` | §14 (P1-01 §8) | P7-05 |

Not taken (M4 debt and risk, D-M3-35): console `ready` frame (§21.6 #6), track sockets on feed loss (§21.6 #7), and every other §19.13 / §20.10 / §21.6 item marked M4 debt.

### 22.10 Phase 7 as built (Gate G8 — D-M3-37)

Phase 7 merged to `dev` as P7-02 (#73) → P7-07 (#74) → P7-01 (#75) → P7-08 (#76) → P7-04 (#77) → P7-03 (#78) → P7-05 (#79). **P7-06 (optional iOS check) skipped by the team.** No Alembic revision; no new endpoint, field, state, error code, stream or frame.

| Topic | As built / decided | Source |
|---|---|---|
| QA 5.1 | 6/6 runs PASS. Median of three: SOS receipt p95 15.8 ms normal / 9.9 ms during 300 civic reports/min; `alert.new` p95 16.5 ms / 11.2 ms; 2165 SOS, 0 missing, 0 refused. Analytics p95: heatmap 24.2 ms, response times 12.7 ms, crew ratings 11.8 ms | P7-01 |
| QA 5.2 | Baseline + 3 official fault runs from a fresh stack: 6004 reports, 0 lost, 100 % availability; intake p95 305 ms with faults, 7.3 ms without (commit `a1fbcbb`). Regression run after P7-07: 1501/1501, 0 lost | P7-02, P7-07 |
| Resilience F1–F4 | F1, F2, F4 PASS; F3 FAIL at `e0ea6c4` (4.15 s before the first `503`) → fixed by P7-07 (§18 as built) → F3 PASS at `7950c4d`. Both runs kept | P7-02, P7-07 |
| QA 5.3 | `make security` 15/15, 0 known gaps (after P7-01, P7-08). It needs fresh data: the web E2E set-password spec leaves `RESET` OTP rows for a seeded number that fail the dump check until `make reset` | P7-01, P7-08, P7-05 §5 #5 |
| QA 5.5 / QA 5.4 | Automated evidence only (D-M3-36, §22.5): QA 5.5 citizen-visible 48 s / 23 s (≤ 60 s), 0 restarts on 14 containers, availability 100 %, intake p95 before/during/after 7.7/8.1/7.9 ms and 8.5/9.7/8.1 ms; human time NOT MEASURED. QA 5.4 API walkthrough: about 1 s sign-up (± 0.4 s), 2.0 s decision median; user study NOT MEASURED WITH USERS | P7-03 |
| Web E2E | Playwright 8 specs / 16 tests through the gateway, 22 full runs reported, runs 20–22 three green in a row with retries 0; SOS on the console 25 ms after its `201` (median). **Exception to CLAUDE.md §9:** this manual suite (not in CI) loads the live OpenFreeMap style and tiles; no spec asserts on tile content; a run failed by the tile service counts as failed | P7-04 |
| Mobile E2E | Flutter `integration_test` on `citypulse_pixel`: civic report 3/3 (submit → `ACCEPTED` median 1.30 s), SOS 3/3 (`POST /sos` → `201` median 311 ms), onboarding on fakes 3/3 at `d6ebcc7` after one failed run (test timing bug, kept and explained). Helpers: `grant_permissions.sh` (runtime permissions after each install), screenshots through the log | P7-05 |
| Demo-stack safety | `make demo` / `make tunnel` refuse an empty or public-default `SEED_USER_PASSWORD` (exit 2, nothing printed); the seed job runs with `APP_ENV=demo` and refuses the default; `identity` on the demo stack starts after the seed job succeeds. Six live-stack test targets refuse the demo stack (`infra/scripts/require-local-stack.sh`, reads the running worker's `SMS_PROVIDER`/`APP_ENV`). A new target that signs in on a live stack needs the `require-local-stack` prerequisite **and** `@$(WITH_SEED_PASSWORD)`. QA 5.3 uses the spare range `+2010000001xx`; the protection is the guard, not the number | P7-08 |
| Compose project name | `compose.yaml` pins `name: citypulse`: two checkouts on one machine share volumes. A second clone needs `COMPOSE_PROJECT_NAME=<other>` or `docker compose down -v` in the old checkout first | P7-05 §5 #6 |
| Fresh-clone backend tests | `cd backend && uv sync --all-packages --frozen` once (as CI does); `uv run` alone syncs only the workspace root | P7-05 §5 #8 |
| `docker compose up --wait` | Exits 1 on a fresh start (the one-shot `seed-identity` has no dependant in `compose.yaml`); the README uses a wait loop. Fix → M4 debt | P7-05 §5 #7 |
| Clean clone | Moaz (P7-01, demo stack, live providers) and Shahd (P7-05, local README path, cached build: healthy 57 s, smoke, console + app logins, `make e2e` 4/4) | P7-01, P7-05 |
| Docs | Root `README.md` (13 sections), `docs/m3/CONFORMANCE.md` + `tests/conformance/check_conformance.py` (137 paths, 9 contracts), evidence index `docs/m3/qa/README.md` (demo runbook and script removed 2026-12-16, D-M3-38); diagrams per §5.3 | P7-01, P7-04, P7-05 |

### 22.11 Phase 7 follow-ups → M4 debt and risks
| # | Item | Source |
|---|---|---|
| 1 | **QA 5.5 human operator time** — run `make qa55` (Enter-key GO) with a manager who did not build the admin screens | D-M3-36 |
| 2 | **QA 5.4 user study (ASR-03, R-07)** — 5–8 testers per `docs/m3/qa/qa54/PROTOCOL.md` on a device (the app's selfie needs a live blink) | D-M3-36 |
| 3 | Mixed timestamp sources in identity rows (out of order by up to 0.37 s; app clock vs PostgreSQL `now()` at transaction start) — check before using sub-second cross-row DB time differences as evidence | P7-03 |
| 4 | Frozen (not stopped) Redis: civic socket timeout 2 s × 2 tries would miss the 4 s bound in the same way | P7-07 §9 #2 |
| 5 | Leftover `load-citizens` users keep the public default password and survive `make demo` on reused data — today's rule: `docker compose down -v` before `make demo`; fix: `make demo` refuses when load users exist, or a random load password | P7-08 §9 |
| 6 | `require-local-stack.sh` inside the load and resilience scripts too (today only a Makefile prerequisite) | P7-08 §9 |
| 7 | `compose.yaml`: a long-running service `depends_on: seed-identity: service_completed_successfully` so `--wait` works | P7-05 §9 |
| 8 | QA 5.3 and web E2E share data (set-password `RESET` rows) — isolate the spec or clean up after it | P7-05 §9 |
| 9 | Lint `tests/` in CI with the same ruff ignores as `backend/**/tests/**` | P7-02 §9 #3 |
| 10 | Route-level `422` tests for `GET /receipts/{id}` and `DELETE /me/devices/{token}`; `emergency`/`civic` `depends_on` a healthy `identity` | P7-01 §9 |
| 11 | Console SMS provider printing OTPs in demo mode when chosen on purpose — declined for M3 (demo uses the gateway phone) | P7-01 §9 |
| 12 | Mobile `kyc_status_controller.dart` still polls on any non-`REPORT_*` push (`isKyc` filter as in R4); camera plug-in not exercised by the integration tests | P7-05 §6 #2, #3 |
| 13 | `seq-civic-report-dedup.puml`, `seq-repair-feedback-loop.puml` still carry `skinparam ParticipantPadding` (warning box on PlantUML ≥ 1.2026.10) — remove when next edited | P7-05 §6 #4 |
| 14 | SAD Tables 3.2, 3.3, 3.5 still name Mapbox GL JS / Twilio — the M3 PDF text uses the as-built names (ADR-011..014) | P7-05 §9 |
| 15 | First-build clean-clone time and the backup laptop's `make demo` path not rehearsed | P7-05 §6 #1, #6 |
| 16 | Web E2E findings P7-04 §6 #1–#3 (the crew list grows with every run) | P7-04 §9 |
| 17 | Optional iOS simulator check (P7-06) not done; Constraint 4 evidence = Android only | D-M3-37 |

---

## 23. Milestone 4 architecture evaluation (ATAM, approved 2026-12-16)

PDF in `docs/Milestones/`; Figure 1.1 = `docs/diagrams/m4-utility-tree.mmd`. Evaluated the as-built M3 system (tag `m3-submission`, ADR-001..014). This section is the index; the PDF holds the tables.

| Part | Content |
|---|---|
| Business drivers | D1 SOS < 1 s (QA 5.1, ASR-01) · D2 no lost report (QA 5.2, ASR-02/04/05) · D3 no ID leak (QA 5.3, ASR-03) · D4 one-time e-KYC (QA 5.4, ASR-03) · D5 config without a developer (QA 5.5, C-02) · D6 zero budget, no card (ADR-012/013) |
| Top scenarios (I, D) | S1 QA 5.1 (H,H) · S2 QA 5.2 + F1/F4 (H,H) · S3 F2/F3 (H,H) · S5 QA 5.4 (H,H) · S4 QA 5.3 (H,M) · S6 QA 5.5 (M,L); 6 more leaves (live tracking, analytics, proof of work, new SOS branch, one command, boundary rules) |
| Sensitivity points | SP1 SOS ↔ Redis round trip + single Emergency loop · SP2 first `503` ↔ Redis connect timeout/retries (F3) · SP3 intake during PG pause ↔ last-good category cache · SP4 config visibility ↔ 60 s TTL (D5-2) · SP5 ID confidentiality ↔ worker-only keys · SP6 dedup ↔ geohash-7 3×3 lock cell · SP7 e-KYC first-try rate ↔ face threshold 0.6 + digit classifier |
| Trade-off points | TP1 Redis-first SOS vs durability until archive · TP2 `202` + receipt vs immediate consistency · TP3 service-based shared PG/Redis vs SPOF · TP4 zero-card providers + laptop vs reliability · TP5 local JWT vs 15-min revocation delay · TP6 60 s cache vs staleness |
| Risks | RK1 single PostgreSQL (R-01) · RK2 single Redis (R-02) · RK3 Emergency in-memory call state, Pub/Sub gaps (§21.6 #6/#7) · RK4 WebRTC without TURN (R-09, R-M3-7) · RK5 no key rotation, one MinIO credential, no TLS (R-06) · RK6 e-KYC not measured with live users (R-07) · RK7 stream trimming (R-08) · RK8 one SMS phone, one laptop (R-M3-6/8) |
| Non-risks | NR1 PG pause doesn't delay SOS (F2) · NR2 civic load doesn't slow SOS · NR3 worker crash loses nothing (F1) · NR4 no duplicate tickets · NR5 poison message dead-lettered (F4) · NR6 config needs no restart · NR7 no cross-service data access · NR8 no image bytes through the API |
| Risk themes | (1) strong application tactics on single-instance infrastructure · (2) zero-cost providers carry most operational risk · (3) human-facing evidence lags automated evidence |

### 23.1 Prioritized technical debt (M4 Table 1.14 — supersedes the order of §19.13, §20.10, §21.6, §22.11)
| Priority | Change | Fixes | Effort (pd) |
|---|---|---|---|
| 1 | PostgreSQL streaming replica + PgBouncer; Redis replica + Sentinel | RK1, RK2 | 4 |
| 2 | TLS at the gateway; per-service MinIO users; key rotation (AES/HMAC, JWT signing); `otp_attempts` phone retention | RK5 | 3 |
| 3 | Live QA 5.4 trials (5–8 first-time users, phone, live blink); repeat QA 5.5 with a manager who did not build the screens | RK6 | 2 |
| 4 | TURN server for WebRTC; FCM data push for `call.incoming` | RK4 | 2.5 |
| 5 | Console `ready` frame; track sockets on feed loss; `seq` on `alert.new` + citizen `status`; trail read for reloaded consoles | RK3 | 3 |
| 6 | Call state "connected from both sides" → Redis hash | RK3; evolution | 1.5 |
| 7 | `Idempotency-Key` on confirm / dispute / crew actions | exactly-once writes | 1.5 |
| 8 | Drop `twilio_call_sid`; opaque media keys; trim `reporter_phone` from archive entries | privacy, schema | 1 |
| 9 | Sub-type catalog endpoint; `handled_by` names; console code-splitting; in-app language switch; Arabic zone/crew names; shared admin UI helpers | duplication, load time, i18n | 3 |
| 10 | One timestamp source for identity rows; `audit_log` expression index on `source_event_id` | evidence accuracy, query speed | 1 |

### 23.2 Evolution scenario — user base ×10
3,000 reports/min, ~20 SOS/s, ×10 sockets and analytics rows. Scale out with no change to service boundaries, the 67 operations, frames, stream messages, data model (except partitions) or clients. Affected: gateway (2 Nginx + LB + TLS), Identity/Civic replicas, Emergency replicas (call state → Redis hash), worker consumers + separate KYC CV deployment, Redis Sentinel + split instances, PostgreSQL read replica + PgBouncer + monthly partitions (`ticket_status_history`, `audit_log`), managed S3 / distributed MinIO, paid SMS + TURN + geocoder, cloud hosting, distributed k6 + F1–F4 re-run, docs. **23.5 person-days** (~2 weeks for 5 at half time). Proposed (not accepted): **ADR-015** cloud hosting (supersedes ADR-013), **ADR-016** paid providers (amends ADR-012), **ADR-017** HA data stores.
