# CityPulse — Living Software Architecture

> Last synced: 2026-12-05 — **Gate G1 passed; Phase 1 prompts issued** (D-M3-17..20: no AI attribution, auth guard codes, migrate/seed jobs on every `up`, release-PR checks). 2026-12-04 — Phase 0 complete (P0-01..P0-05 merged to `dev`, PRs #5–#9). ADR-014 (National ID digit recognizer) added. Earlier M3 changes: ADR-011 (FR-13 in-app WebRTC, supersedes ADR-010), ADR-012 (SMS Gateway for Android, OpenFreeMap + MapLibre, Nominatim), ADR-013 (laptop-hosted local + demo, MinIO everywhere). As-built Phase 0 facts: §12. Implementation rules: repo `CLAUDE.md`; M3 tracker: `docs/m3/progress_implementation.md`; UI: `docs/design/DESIGN_SYSTEM.md`. C4 **and Deployment** diagrams in Mermaid `.mmd`; State/Sequence/ERD in PlantUML.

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
| 3      | 3.1         | [System Context] CityPulse (C4 Level 1)                                         | `c4-level1-context.mmd`                                                    | Done                                                                                 |
| 4      | 3.2         | [Container] CityPulse (C4 Level 2)                                              | `c4-level2-container.mmd`                                                  | Done                                                                                 |
| 5      | 3.3.1       | [Component] Civic Workflow Service (C4 Level 3)                                 | `c4-level3-civic.mmd`                                                      | Done (1 explained crossing)                                                          |
| 6      | 3.3.2       | [Component] Emergency Realtime Service (C4 Level 3)                             | `c4-level3-emergency.mmd`                                                  | Done                                                                                 |
| 7      | 3.3.3       | [Component] Identity & e-KYC Service (C4 Level 3)                               | `c4-level3-identity.mmd`                                                   | Done                                                                                 |
| 8      | 3.4.1       | [Dynamic] SOS, live tracking, dispatcher handling (QA 5.1)                      | `seq-sos-live-tracking.puml`                                               | Done; **team: re-render with "(QA 5.1)" title**                                      |
| 9      | 3.4.2       | [Dynamic] Civic report, 30 m check, queued intake (QA 5.2 = peak-load scenario) | `seq-civic-report-dedup.puml`                                              | Done                                                                                 |
| 10     | 3.4.3       | [Dynamic] One-time e-KYC onboarding (QA 5.3, 5.4)                               | `seq-ekyc-onboarding.puml`                                                 | Done                                                                                 |
| 11     | 3.4.4       | [Dynamic] Repair, completion proof, feedback loop                               | `seq-repair-feedback-loop.puml`                                            | Done                                                                                 |
| 12     | 3.5         | [Deployment] Demo environment (Docker Compose on one Linux VM)                  | `deployment.mmd`                                                           | Done (M2). M3: P7-05 updates labels — host = presenter laptop, storage = MinIO, externals per ADR-012 (ADR-013)         |
| 13–15  | 3.6.3–3.6.5 | [Data View] identity_db / civic / emergency ERDs                                | `data-erd-identity.puml`, `data-erd-civic.puml`, `data-erd-emergency.puml` | Done; **team: add `reporter_kyc_status` line to emergency ERD (D6-3) and re-render** |

---

## 6. ADR Register (SAD Section 5)

| ADR     | Title                                                                                   | Status                     | Notes                                                                                                                                                                                      |
| ------- | --------------------------------------------------------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ADR-001 | Service-based architecture with event-driven paths                                      | Accepted                   | Refined 25 Nov: single-VM Compose deployment                                                                                                                                               |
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
| ADR-014 | National ID number read by a dedicated Arabic-Indic digit classifier, not Tesseract | Accepted (4 Dec 2026, M3) | P0-03 spike: Tesseract read 0/6 numbers, segmentation 6/6; refines SAD §3.4.3, R-07, ADR-004 HMAC input; no interface change |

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

