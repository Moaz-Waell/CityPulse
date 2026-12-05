# CityPulse — Software Architecture Document (M2 final text, submitted 27 Nov 2026)

# **1. Updated Requirements Summary**

## **1.1 What carried over from Milestone 1**

- M1 scope still holds: 4 roles (Citizen, Emergency Services dispatcher, Field Crew worker, Manager), 14 FRs (FR-01 to FR-14), 5 QA scenarios in six-part form [1], 5 constraints.
- Same 3 trade-off pairs: security vs. usability, performance vs. consistency, availability vs. modifiability.
- This section covers what we refined, what we corrected, and 1 new ASR.

## **1.2 Architecturally significant requirements**

**Table 1.1: ASR recap**

| ID     | ASR                               | FRs               | QA scenario                 | Target                                                            | Architectural effect                                                     |
| :----- | :-------------------------------- | :---------------- | :-------------------------- | :---------------------------------------------------------------- | :----------------------------------------------------------------------- |
| ASR-01 | Sub-second SOS + live tracking    | FR-06, 07, 08, 13 | 5.1 Performance             | Receipt < 500 ms; map alert < 1 s; GPS every 3 s; payload < 10 KB | Own Emergency service; Redis-only hot path; WebSockets via Redis Pub/Sub |
| ASR-02 | 30 m duplicate check              | FR-03, 05         | 5.2 (consistency)           | No 2 open same-category tickets within 30 m                       | PostGIS + GiST index; final check in DB transaction                      |
| ASR-03 | One-time e-KYC                    | FR-01, 02         | 5.3 Security, 5.4 Usability | No leaks; 403 if unauthorized; ≥ 85% sign up first try, < 3 min   | Own Identity service + DB; AES-256 ID data; private bucket               |
| ASR-04 | Client compression, direct upload | FR-03, 04, 10, 12 | 5.2 Availability            | No image bytes via API; ~400 KB/photo                             | Phone compresses; presigned URLs (15 min)                                |
| ASR-05 | Spike-tolerant intake (new)       | FR-03, 05         | 5.2 Availability            | 300 reports/min, 0 lost; 99.9% uptime                             | Redis Streams + worker; 202 Accepted + receipt                           |

- ASR-05 is new: M1 scenario 5.2 already asked for an async queue, but no ASR covered it. The queue now drives 2 parts of the system (Redis Streams queue + background worker), so we promoted it.
- Ranked fifth so ASR-01 to ASR-04 keep their M1 numbers and ranking.

## **1.3 Changes since Milestone 1**

**Table 1.2: Changes since M1**

| #    | Area             | M1                                                                   | M2                                                                                                                                                       | Reason                                                                                             |
| :--- | :--------------- | :------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------- |
| C-01 | SMS/push         | FCM sent SMS OTP                                                     | Twilio: SMS OTP; FCM: push only                                                                                                                          | FCM has no SMS                                                                                     |
| C-02 | Categories       | 4: roads, water, lighting, trash                                     | 5: Roads & Pavement, Street Lighting, Water & Sewage, Waste Management, Parks & Public Property; config table (name, department, SLA hours, active flag) | Parks missing; scenario 5.5: new dept < 2 h, no downtime                                           |
| C-03 | Ticket statuses  | 2 conflicting lists                                                  | 1 civic state machine + separate emergency lifecycle (1.4)                                                                                               | Data view, API, sequences need 1 list                                                              |
| C-04 | Civic intake     | Sync check + insert; 5.2 wanted async queue; Redis vs. RabbitMQ open | GET /tickets/nearby offers upvote; POST /tickets → Redis Streams, 202 + receipt; worker rechecks 30 m in DB transaction                                  | Upvote prompt; spike buffer (ASR-05); exact rule (ASR-02); Redis already used                      |
| C-05 | Backend split    | Core API + Live Streaming Service                                    | Nginx gateway; Identity & e-KYC, Civic Workflow, Emergency Realtime; 1 worker                                                                            | ID data isolated (Constraint 1); OCR/face match off SOS path                                       |
| C-06 | Data model       | national_id_encrypted in users; 1 mixed tickets table                | kyc_records in Identity-only DB; own emergencies table; new: categories, zones, crews, work_orders, ticket_status_history, emergency_tracks, audit_log   | PII isolation (Constraint 1); different owners/lifecycles; FR-09, FR-14 need zones, crews, history |
| C-07 | Panic audio      | 10 s clip inside alarm                                               | Alert (< 10 KB) first; clip via presigned upload, linked later                                                                                           | Clip ~40 KB; breaks Constraint 5, delays alert                                                     |
| C-08 | e-KYC processing | Not specified                                                        | OCR + face match as jobs on kyc.verify; progress screen; result by push/polling                                                                          | 1 to 5 s CPU each; API stays responsive; fits 3 min target                                         |
| C-09 | Prototype scope  | Only FR-01 to FR-11 marked for M3                                    | All 14 FRs in M3 scope; MoSCoW labels unchanged (FR-12, 13 Should; FR-14 Could)                                                                          | Team decided to build the full system                                                              |

## **1.4 Unified ticket state machine**

[Figure 1 image: unchanged]

**Figure 1: [State] Civic ticket lifecycle (UML state machine [5]).** Source: `docs/diagrams/state-ticket-lifecycle.puml`

- Before a ticket exists, only its receipt has a status: QUEUED in the Redis stream, then ACCEPTED (new ticket), MERGED (upvote) or FAILED (invalid).
- Receipts live 24 h in Redis; they are not ticket states.
  **Table 1.3: Civic ticket states (Civic Workflow Service)**

| State              | Meaning                                     | Set by              | Next states                                      |
| :----------------- | :------------------------------------------ | :------------------ | :----------------------------------------------- |
| SUBMITTED          | Passed 30 m check; saved to DB              | Worker              | TRIAGED, ASSIGNED, REJECTED                      |
| TRIAGED            | Category confirmed; priority set            | Dispatcher, Manager | ASSIGNED, REJECTED                               |
| ASSIGNED           | Work order for a crew; reassign keeps state | Dispatcher, Manager | EN_ROUTE                                         |
| EN_ROUTE           | Crew travelling                             | Field crew          | IN_PROGRESS                                      |
| IN_PROGRESS        | Crew working on site                        | Field crew          | RESOLVED                                         |
| RESOLVED           | Live photo ≤ 50 m from pin; awaits reporter | Field crew          | CLOSED_VERIFIED, DISPUTED_ESCALATED, CLOSED_AUTO |
| CLOSED_VERIFIED    | Confirmed & rated (speed + quality)         | Citizen             | Final                                            |
| DISPUTED_ESCALATED | Disputed with new photo; manager alerted    | Citizen             | REOPENED, CLOSED_BY_MANAGER                      |
| REOPENED           | Dispute accepted; redo job                  | Manager             | ASSIGNED                                         |
| CLOSED_BY_MANAGER  | Dispute rejected with written reason        | Manager             | Final                                            |
| CLOSED_AUTO        | No reply in 72 h; no rating                 | Worker (timer)      | Final                                            |
| REJECTED           | Spam, invalid or not city's job             | Dispatcher, Manager | Final                                            |

Civic ticket rules:

1. Open for the 30 m check: SUBMITTED, TRIAGED, ASSIGNED, EN_ROUTE, IN_PROGRESS, RESOLVED, DISPUTED_ESCALATED, REOPENED. RESOLVED counts, so a new report at a just-fixed spot becomes an upvote and warns the manager the repair may have failed.
2. Only the original reporter confirms, disputes or rates. Upvoters sit in ticket_subscribers and only get notifications.
3. Every transition goes to ticket_status_history (old state, new state, actor, time); FR-14 analytics read it.
4. A state-machine module in the Civic Workflow Service enforces the rules; illegal moves return 409 Conflict.
5. RESOLVED needs an in-app camera photo within 50 m of the pin (PostGIS ST_DWithin).
   [Figure 2 image: unchanged]

**Figure 2: [State] Emergency SOS lifecycle (UML state machine [5]).** Source: `docs/diagrams/state-emergency-lifecycle.puml`

- Owned by the Emergency Realtime Service: RECEIVED → ACKNOWLEDGED → DISPATCHED → ON_SCENE → CLOSED.
- Citizen can cancel before dispatch (CANCELLED); dispatcher can mark FALSE_ALARM.
- "Immediate SOS / Unsure" alerts: same states, priority P1, class UNCLASSIFIED; dispatcher classifies on acknowledge.
- FR-13 call trigger available from RECEIVED.
- Live GPS runs from RECEIVED to a final state; the worker then saves the Redis trail once as a PostGIS LINESTRING in emergency_tracks.
  **Table 1.4: Emergency SOS states (Emergency Realtime Service)**

| State        | Meaning                                                | Set by           | Next states                          |
| :----------- | :----------------------------------------------------- | :--------------- | :----------------------------------- |
| RECEIVED     | Alert (< 10 KB) in Redis; receipt < 500 ms; GPS starts | Citizen (System) | ACKNOWLEDGED, CANCELLED, FALSE_ALARM |
| ACKNOWLEDGED | Opened; UNCLASSIFIED alerts classified; GPS on         | Dispatcher       | DISPATCHED, CANCELLED, FALSE_ALARM   |
| DISPATCHED   | Police, Ambulance or Fire sent; GPS on                 | Dispatcher       | ON_SCENE                             |
| ON_SCENE     | Unit arrived; GPS on until closed                      | Dispatcher       | CLOSED                               |
| CLOSED       | Handled; WebSocket closes; trail archived (LINESTRING) | Dispatcher       | Final                                |
| CANCELLED    | Citizen cancelled pre-dispatch; trail archived         | Citizen          | Final                                |
| FALSE_ALARM  | Prank or accidental; trail archived                    | Dispatcher       | Final                                |

"Dispatcher" in Table 1.4 means the Emergency Services dispatcher.



---

# **2. Architectural Styles and Patterns**

## **2.1 Candidate styles**

**Table 2.1: Candidate styles**

|     | Candidate                          | Description                                                                                                                                                             |
| :-- | :--------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A   | Layered monolith                   | 1 FastAPI app (presentation, service, data layers); 1 DB; 1 container                                                                                                   |
| B   | Microservices                      | 8 to 10 small services (auth, KYC, tickets, dedup, work orders, ratings, notifications, tracking, analytics); DB each; message broker                                   |
| C   | Service-based + event-driven paths | 3 coarse domain services + 1 worker behind an API gateway; REST for workflows; events (Redis Streams, Redis Pub/Sub, WebSockets) for emergency path and spike buffering |

## **2.2 Comparison against the ASRs**

Ratings: Strong = supports it naturally; Partial = possible with extra work; Weak = works against it.

**Table 2.2: Styles vs. ASRs**

| Criterion                                                               | A. Layered monolith                                                                         | B. Microservices                                                           | C. Service-based + events                                                |
| :---------------------------------------------------------------------- | :------------------------------------------------------------------------------------------ | :------------------------------------------------------------------------- | :----------------------------------------------------------------------- |
| ASR-01: SOS < 500 ms / 1 s, live GPS                                    | Weak: shares 1 process and event loop with OCR, face match, PostGIS; slow KYC delays alerts | Strong: tracking fully separate                                            | Strong: own Emergency process; Redis-only hot path                       |
| ASR-02: 30 m duplicate check                                            | Strong: 1 DB, 1 transaction                                                                 | Weak: tickets, dedup, upvotes split; needs distributed transaction or saga | Strong: all civic data in 1 service; 1 transaction                       |
| ASR-03: e-KYC, PII isolation                                            | Partial: relies on coding discipline; 1 codebase, 1 DB user                                 | Strong: own service + DB                                                   | Strong: Identity has own DB + credentials; no other service can query it |
| ASR-04: Direct upload                                                   | Neutral: presigned URLs fit any style                                                       | Neutral                                                                    | Neutral                                                                  |
| ASR-05: 300 reports/min, 0 lost                                         | Partial: queue possible, but worker and API share 1 deployment                              | Strong: broker is central                                                  | Strong: Redis Streams + separate worker                                  |
| Availability vs. modifiability (change civic rules without risking SOS) | Weak: every change redeploys all, incl. SOS                                                 | Strong                                                                     | Strong: redeploy Civic while Emergency keeps running                     |
| Fit for 5 people, M3 due 9 Dec                                          | Strong: simplest to build                                                                   | Weak: ~10 services, broker, tracing, contract tests too much for ~2 weeks  | Strong: 3 services split well across 5 people                            |
| Operational cost                                                        | Strong: 1 app, 1 DB                                                                         | Weak: many containers; harder debugging                                    | Partial: ~10 containers in Docker Compose; still 1 command               |

## **2.3 Decision**

We chose style C, service-based with event-driven paths [2].

- Only candidate rated Strong on every ASR the style affects (ASR-04 is neutral for all).
- A fails the SOS timing goal and the availability vs. modifiability trade-off: every deploy restarts the SOS path.
- B isolates data well but makes the 30 m check a distributed transaction, and ~10 services + broker + contract tests in 2 weeks is too much for 5 people.
  Why not fully event-driven:

- Most civic steps (assign, update status, rate, dispute) are short request/response calls governed by the state machine.
- As events, they would be harder to follow and test, with no quality gain.
- Events are used in 2 places only: the emergency path (speed) and civic intake (spike absorption).
  Accepted costs:

- New tickets appear 1 to 2 s after 202 Accepted; the app shows "Report received, processing" until the receipt resolves.
- Redis holds SOS state, Pub/Sub channels and the intake queue, so a Redis failure hits several features. Mitigation: AOF persistence (appendfsync everysec), health checks, and the emergency.archive stream copies every alert to PostgreSQL.
- Prototype: 1 PostgreSQL server hosts both logical DBs. Separate DB users isolate data, but the server is a single point of failure (see Section 7).
- Docker Compose runs ~10 containers instead of 2; 1 command still starts everything.
  Team split (1 service per member):

- Identity & e-KYC service + Flutter onboarding screens.
- Civic Workflow service + deduplication worker.
- Emergency Realtime service + Redis.
- React web console for dispatchers and managers.
- Flutter reporting, crew and camera flows.

## **2.4 Resulting building blocks**

- Preview of the containers shown in full in the C4 Level 2 diagram (Section 3).
- Versions checked in Nov 2026 and pinned in the M3 Docker images. PostgreSQL 19 came out on 19 Nov 2026, but the PostGIS images we checked supported only up to 18, so we use 18. Redis 8.12 was still a release candidate, so we use 8.10 (newest GA).
  **Table 2.3: Containers**

|  #  | Container                         | Technology                                      | Responsibility                                                                                                                                                     |
| :-: | :-------------------------------- | :---------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|  1  | Mobile app (Citizen, Field Crew)  | Flutter 3.50 (Dart 3.14)                        | e-KYC capture, civic reports, SOS, live GPS foreground service, crew work orders, completion camera, confirm/dispute/rate                                          |
|  2  | Web console (Dispatcher, Manager) | React 19.3; Mapbox GL JS or Leaflet             | Live SOS map, civic map, triage/assignment, call trigger, dispute review, analytics, heatmaps                                                                      |
|  3  | API gateway                       | Nginx 1.30                                      | TLS; path routing (/api/identity, /api/civic, /api/emergency, /ws/emergency); WebSocket upgrade; rate and size limits                                              |
|  4  | Identity & e-KYC Service          | Python 3.15, FastAPI 0.163                      | Sign-up, OTP, address pin, KYC scan presigned URLs, KYC submission, JWT issuing, roles, profiles                                                                   |
|  5  | Civic Workflow Service            | Python 3.15, FastAPI 0.163                      | Categories, nearby check, intake to stream, state machine, upvotes, zones/crews, work orders, completion proof, ratings, disputes, analytics, civic presigned URLs |
|  6  | Emergency Realtime Service        | Python 3.15, FastAPI 0.163 + WebSockets         | SOS intake, panic-audio presigned URL, live GPS, dispatcher WebSocket feed, emergency lifecycle, call trigger                                                      |
|  7  | Background worker                 | Python 3.15; Redis Streams consumer groups      | Consumers: civic.intake, kyc.verify, emergency.archive, notify.outbound; timers: auto-close, analytics refresh                                                     |
|  8  | Relational DB                     | PostgreSQL 18 + PostGIS 3.6                     | identity_db (Identity only); citypulse_db with schemas civic, emergency                                                                                            |
|  9  | In-memory store                   | Redis 8.10                                      | Streams (queues), Pub/Sub (live updates), GEO keys + TTL (positions), receipts, category cache                                                                     |
| 10  | Object storage                    | S3-compatible (Supabase Storage; MinIO locally) | Private buckets: kyc-private, media                                                                                                                                |
|     | External systems                  | Mapbox or Google Maps, Twilio, FCM              | Map tiles + reverse geocoding; SMS OTP + voice calls; push                                                                                                         |

Data ownership rules:

- Each service reads and writes only its own data.
- The worker is a separate process, but each consumer belongs to 1 service's code and touches only that service's data.
- No service queries another's DB; they talk via internal REST or events.
- Identity signs JWTs with a private key (RS256); other services verify with the public key, so Emergency keeps accepting SOS even if Identity is down.

## **2.5 Patterns and tactics mapped to quality attributes**

Tactic names follow Bass, Clements and Kazman [1].

**Table 2.4: Patterns and tactics**

|  #  | Pattern / tactic                                                 | Where                                                                                     | QA                                    | Scenario / ASR            | Benefit                                                                        |
| :-: | :--------------------------------------------------------------- | :---------------------------------------------------------------------------------------- | :------------------------------------ | :------------------------ | :----------------------------------------------------------------------------- |
|  1  | Service-based decomposition (separate entities, reduce coupling) | 3 domain services                                                                         | Availability, modifiability, security | 5.2, 5.3, 5.5; ASR-01, 03 | Civic changes never redeploy Emergency; PII in 1 service                       |
|  2  | API gateway (intermediary, limit exposure)                       | Nginx                                                                                     | Security, availability, modifiability | 5.2, 5.3                  | 1 public entry with TLS + rate limits; services move without client changes    |
|  3  | Publish-subscribe                                                | Redis Pub/Sub → dispatcher WebSockets                                                     | Performance                           | 5.1; ASR-01               | Alerts and GPS reach every console at once; no polling                         |
|  4  | Queue load leveling (bound queues, concurrency)                  | Redis Streams + consumer groups                                                           | Availability                          | 5.2; ASR-05               | Spikes wait in stream, not on PostgreSQL; unacked messages redelivered, 0 lost |
|  5  | In-memory hot store (multiple data copies)                       | Redis GEO keys + TTL                                                                      | Performance                           | 5.1; ASR-01               | 3 s GPS updates skip PostgreSQL; trail saved once on close                     |
|  6  | Manage sampling rate                                             | GPS every 3 s, only while moving                                                          | Performance                           | 5.1; ASR-01               | Fixed, predictable load per emergency; saves battery                           |
|  7  | Prioritize events                                                | Unclassified panic alerts = P1                                                            | Performance                           | 5.1; FR-13                | Jump to top of dispatcher queue                                                |
|  8  | Valet key (presigned URLs) + client compression                  | All photos, ID scans, audio                                                               | Performance, availability, security   | 5.2, 5.3; ASR-04          | No image bytes via API; 15 min links; private buckets                          |
|  9  | Repository (encapsulate)                                         | Data access per service; PostGIS SQL behind repos                                         | Modifiability, testability            | 5.5                       | Logic independent of SQL; testable with fakes                                  |
| 10  | Defer binding (data-driven config)                               | categories table + Redis cache                                                            | Modifiability                         | 5.5                       | New department = new row; no code change, no restart                           |
| 11  | Authenticate + authorize (JWT RS256, RBAC)                       | Gateway + every service                                                                   | Security, usability                   | 5.3, 5.4; ASR-03          | Verify once at sign-up; refresh tokens; 403 Forbidden if unauthorized          |
| 12  | Encrypt data, limit access                                       | AES-256-GCM ID fields; server-side encryption on kyc-private; own DB user for identity_db | Security                              | 5.3; ASR-03, Constraint 1 | IDs unreadable even in a dump; no PII access from other services               |
| 13  | Retry with backoff + circuit breaker                             | Twilio/FCM calls in notify.outbound; Identity's sync reverse-geocoding                    | Availability                          | 5.2                       | Slow external APIs don't block our services                                    |
| 14  | Idempotency keys                                                 | Client UUID on POST /tickets, POST /sos                                                   | Availability, consistency             | 5.1, 5.2                  | 3G retries never duplicate a ticket or SOS                                     |
| 15  | CQRS-lite (separate read models)                                 | Materialized views (heatmaps, response times), worker-refreshed                           | Performance                           | FR-14                     | Dashboards don't slow ticket writes                                            |
| 16  | Ping/echo + heartbeat                                            | Docker health checks + restart policy; WebSocket pings                                    | Availability                          | 5.2; ASR-01               | Failed containers auto-restart; app detects dropped GPS link and reconnects    |
| 17  | Maintain task model (usability)                                  | Guided ID overlay (alignment, glare, tilt); step-by-step onboarding                       | Usability                             | 5.4; ASR-03               | Fewer failed scans; more first-try sign-ups                                    |



---

# **3. Architectural Views**

- C4 (Levels 1 to 3) [3] and deployment diagrams: Mermaid [14]. State, sequence and ERD diagrams: PlantUML [15].
- All sources live in `docs/diagrams/`. Each figure has its own legend and an element catalog after it.

## **3.1 System context view (C4 Level 1)**

[Figure 3 image: unchanged]

**Figure 3: [System Context] CityPulse (C4 Level 1).** Source: `docs/diagrams/c4-level1-context.mmd`

CityPulse as one system, its 4 user types and 3 external systems.

**Table 3.1: System context element catalog**

| Element                  | Type                                      | Responsibility                                                                                                                                     |
| :----------------------- | :---------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------- |
| Verified Citizen         | Person                                    | One-time e-KYC sign-up; reports issues; confirms, disputes, rates repairs; can send SOS once the account exists, even while e-KYC is still running |
| Field Crew Worker        | Person                                    | Gets nearby work orders; updates repair status; uploads on-site completion photo                                                                   |
| Emergency Dispatcher     | Person                                    | Watches live SOS + GPS; dispatches units; assigns civic work orders; calls citizens with an unclassified SOS                                       |
| Municipal Manager        | Person                                    | Tracks response times + crew ratings; decides disputes; views defect heatmaps                                                                      |
| CityPulse                | Software system (in scope)                | Civic reports with 30 m merging; SOS with live tracking; field repair workflow; citizen feedback; identity verified once at sign-up                |
| Maps & Geocoding         | External (Mapbox or Google Maps Platform) | Map tiles for both apps; home pin → street address at sign-up                                                                                      |
| Twilio                   | External                                  | SMS OTP; voice call bridging dispatcher and citizen (FR-13)                                                                                        |
| Firebase Cloud Messaging | External                                  | Push to Android/iOS: repair done, dispute update, KYC result, new work order                                                                       |

- Citizens and crews use the mobile app; dispatchers and managers use the web console.
- Object storage is not shown here: the buckets belong to CityPulse and appear as containers in Figure 4.

## **3.2 Container view (C4 Level 2)**

[Figure 4 image: unchanged]

**Figure 4: [Container] CityPulse (C4 Level 2).** Source: `docs/diagrams/c4-level2-container.mmd`

The CityPulse boundary opened: 12 containers, their technologies and how they talk. Notation (legend inside the figure):

- Solid grey arrow: synchronous request.
- Dashed orange arrow: async message over Redis Streams. The stream name sits on the producer → consumer arrow (C4 queue guidance), not on a central bus.
- Dotted green arrow: direct client ↔ storage transfer via presigned URL.
- Thick red border: the 2 containers holding personal identity data.
- The Realtime Store is still a container, since Redis also holds live GPS, receipts and the category cache.
  **Table 3.2: Container element catalog**

|  #  | Container                  | Technology                             | Responsibilities                                                                                                                                                                                                        | Data owned                                                               |
| :-: | :------------------------- | :------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------- |
|  1  | Mobile App                 | Flutter 3.50 (Dart 3.14)               | e-KYC capture (guided ID overlay, liveness selfie); civic reports, photos ~400 KB; SOS < 10 KB, foreground GPS every 3 s; crew work orders; in-app completion camera (gallery off); confirm/dispute/rate                | None (secure token store on phone only)                                  |
|  2  | Web Console                | React 19.3, Mapbox GL JS               | Live SOS map (WebSocket), civic map, triage/assignment, call trigger, dispute review, analytics, heatmaps                                                                                                               | None                                                                     |
|  3  | API Gateway                | Nginx 1.30                             | TLS, path routing, WebSocket upgrade, rate + size limits                                                                                                                                                                | None                                                                     |
|  4  | Identity & e-KYC Service   | Python 3.15, FastAPI 0.163             | Sign-up, OTP, home pin + reverse geocoding, KYC submission, JWT (RS256), roles, profiles                                                                                                                                | Identity DB, KYC Document Bucket                                         |
|  5  | Civic Workflow Service     | Python 3.15, FastAPI 0.163             | Categories, 30 m nearby check, intake to civic.intake, ticket state machine, upvotes, zones/crews, work orders, 50 m proof check, ratings, disputes, analytics                                                          | civic schema; civic photos (Media Bucket)                                |
|  6  | Emergency Realtime Service | Python 3.15, FastAPI 0.163, WebSockets | SOS intake, GPS updates, dispatcher feed via Redis Pub/Sub, emergency lifecycle, call trigger                                                                                                                           | emergency schema; live keys (Realtime Store); audio clips (Media Bucket) |
|  7  | Background Worker          | Python 3.15                            | civic.intake (30 m recheck + insert); kyc.verify (OCR + face match); emergency.archive (alert + GPS trail); notify.outbound (Twilio SMS, FCM push; retry + circuit breaker); timers: 72 h auto-close, analytics refresh | None; each consumer writes only its owner service's data                 |
|  8  | Identity Database          | PostgreSQL 18                          | users, kyc_records (AES-256-GCM fields), device_tokens, refresh_tokens, otp_attempts                                                                                                                                    | Identity service                                                         |
|  9  | Operations Database        | PostgreSQL 18, PostGIS 3.6             | Schema civic (tickets with GiST points, work orders, ratings, disputes, status history, analytics views); schema emergency (alerts, GPS trails)                                                                         | Civic (civic); Emergency (emergency)                                     |
| 10  | Realtime Store             | Redis 8.10                             | Live alerts; GPS as GEO keys + TTL; Pub/Sub; receipts (24 h); category cache; 4 streams                                                                                                                                 | Emergency (live keys); Civic (receipts, cache)                           |
| 11  | KYC Document Bucket        | S3-compatible storage                  | ID scans + selfies; server-side encryption; 15 min presigned URLs only                                                                                                                                                  | Identity service                                                         |
| 12  | Media Bucket               | S3-compatible storage                  | Report, completion, dispute photos; panic SOS audio                                                                                                                                                                     | Civic + Emergency services                                               |

- Prototype: the 2 DBs share 1 PostgreSQL server, and the 2 buckets share 1 storage server (Section 3.5).
- They are still drawn as separate containers: each has its own credentials, which is how we meet Constraint 1.
  **Table 3.3: Main communication paths**

| From                       | To                  | Purpose                                                              | Protocol                                       | Style           |
| :------------------------- | :------------------ | :------------------------------------------------------------------- | :--------------------------------------------- | :-------------- |
| Mobile App, Web Console    | API Gateway         | All API calls; live GPS (app); live alerts (console)                 | HTTPS/JSON, WSS                                | Sync            |
| Mobile App, Web Console    | KYC + Media Buckets | Upload compressed images/audio; load before/after photos             | HTTPS + presigned URL                          | Direct transfer |
| API Gateway                | 3 services          | Routes /api/identity, /api/civic, /api/emergency, /ws/emergency      | HTTP/JSON, WebSocket                           | Sync            |
| Identity, Civic, Emergency | Background Worker   | Jobs on kyc.verify, civic.intake, emergency.archive, notify.outbound | Redis Streams, consumer groups (at-least-once) | Async           |
| Emergency Realtime Service | Realtime Store      | Write alerts + GPS; publish to consoles                              | RESP (GEO, PUBLISH)                            | Sync            |
| Identity & e-KYC Service   | Maps & Geocoding    | Reverse-geocode home pin while user waits                            | HTTPS/JSON                                     | Sync            |
| Background Worker          | Twilio, FCM         | SMS OTP; push                                                        | HTTPS/JSON; retry + circuit breaker            | Sync            |
| Emergency Realtime Service | Twilio              | FR-13 dispatcher ↔ citizen call                                      | HTTPS/JSON (Twilio Voice API)                  | Sync            |

Easy-to-miss details:

- Services sign presigned URLs locally with their storage credentials and never contact storage, so there is no service → bucket arrow. The only arrows into buckets are client transfers and the worker reading ID scans for OCR.
- FR-13: the dispatcher presses "Call"; Emergency asks Twilio Voice to ring the dispatcher's line and bridge it to the citizen, so the citizen's number never shows on the console. The number comes from the JWT phone claim, stored with the alert at SOS time, with no call to Identity.
- Worker → data store arrows point upward because the worker sits below the stores. Every arrow still runs from caller to receiver.

## **3.3 Component view (C4 Level 3)**

- One diagram per service, each with a different top quality attribute: consistency (Civic), latency (Emergency), privacy (Identity).
- Per C4 guidance, each diagram also shows the Gateway, Background Worker, data stores and external systems as supporting elements.
  All three services share 4 internal layers:

1. API Router & Auth Guard: one FastAPI app object; verifies the RS256 JWT locally (ADR-008), checks the role, hands off to a controller.
2. Controllers: thin FastAPI routers, one per endpoint group; validate input and call domain components; never touch a DB or Redis.
3. Domain components: business rules with no web code (state machines, spatial rules, token signing).
4. Adapters: the only components that talk to PostgreSQL, Redis or external APIs.

- M3 check: an import-linter rule fails the build on a layer break (e.g., a controller importing sqlalchemy or redis).
- The worker reuses these packages. Each consumer is a module owned by 1 service (Section 3.6, Table 3.14) and imports only its owner's domain and adapter packages. Example: civic.intake uses Geo Rules, the Ticket State Machine and the Civic Repository, so the 30 m rule is written once. The same import-linter rule checks this.

### **3.3.1 Civic Workflow Service**

[Figure 5 image: unchanged]

**Figure 5: [Component] CityPulse – Civic Workflow Service (C4 Level 3).** Source: `docs/diagrams/c4-level3-civic.mmd`

**Table 3.4: Civic Workflow Service component catalog**

| Component                    | Technology            | Responsibility                                                                                                                      | Requirements                 |
| :--------------------------- | :-------------------- | :---------------------------------------------------------------------------------------------------------------------------------- | :--------------------------- |
| API Router & Auth Guard      | FastAPI router, PyJWT | Verifies JWT (Identity public key); checks role (citizen, worker, dispatcher, manager); routes                                      | QA 5.3, ADR-008              |
| Intake Controller            | FastAPI router        | GET /tickets/nearby; POST /tickets for report or upvote (validate, queue, 202 + receipt); GET /receipts/{id}                        | FR-03, 05; ASR-05            |
| Workflow Controller          | FastAPI router        | Triage; crew assignment; crew status (EN_ROUTE, IN_PROGRESS, RESOLVED); completion-photo check                                      | FR-09, 10                    |
| Feedback Controller          | FastAPI router        | Confirm + rate; dispute with photo; manager accept/reject                                                                           | FR-11, 12                    |
| Admin & Analytics Controller | FastAPI router        | Departments, categories, zones, crews (manager only); heatmap + response-time endpoints on materialized views                       | FR-14; QA 5.5; ADR-009       |
| Media Controller             | FastAPI router, boto3 | 1 endpoint: presigned PUT URLs (INITIAL, COMPLETION, DISPUTE) + GET URLs; signed locally, no storage call                           | FR-04; Constraint 3; ADR-005 |
| Ticket State Machine         | Python module         | Transition table from Table 1.3; UPDATE … WHERE status = :expected; writes history row; 409 on illegal move; requests notifications | FR-09 to FR-12               |
| Geo Rules                    | GeoAlchemy2, PostGIS  | 30 m duplicate search (ST_DWithin); 50 m proof check; zone lookup (ST_Within)                                                       | FR-05, 10; ASR-02            |
| Event Publisher              | redis-py              | XADD to civic.intake, notify.outbound; receipts; idempotency keys; category cache (60 s TTL)                                        | ASR-05; ADR-002              |
| Civic Repository             | SQLAlchemy 2, asyncpg | Only SQL on the civic schema; civic_svc DB user                                                                                     | Constraint 1 (ownership)     |

- Figure 5 has 1 crossing: "Runs spatial queries" (Geo Rules → Repository) passes over "Queues notifications" (State Machine → Event Publisher).
- Cause: Geo Rules and the State Machine both use the Repository, and each also uses a different neighbour, so any top-to-bottom layout needs at least 1 crossing. We kept every real dependency.

### **3.3.2 Emergency Realtime Service**

[Figure 6 image: unchanged]

**Figure 6: [Component] CityPulse – Emergency Realtime Service (C4 Level 3).** Source: `docs/diagrams/c4-level3-emergency.mmd`

**Table 3.5: Emergency Realtime Service component catalog**

| Component               | Technology                 | Responsibility                                                                                                                                        | Requirements                |
| :---------------------- | :------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------- |
| API Router & Auth Guard | FastAPI router, PyJWT      | Verifies JWT on REST calls + first WebSocket frame (a token in the URL would leak to logs); works when Identity is down                               | ASR-01; ADR-008             |
| SOS Intake Handler      | FastAPI router, boto3      | POST /sos (< 10 KB, idempotency key, receipt < 500 ms); signs panic-audio upload URL; links clip to alert                                             | FR-06; QA 5.1; Constraint 5 |
| Live Tracking Handler   | FastAPI WebSocket          | WSS /ws/emergency/{id}/track; 1 GPS point every 3 s; listens to emergency:dispatch to tell the citizen about status changes and close at alert end    | FR-07                       |
| Dispatcher Feed Hub     | FastAPI WebSocket          | Holds console connections; subscribes to emergency:dispatch; pushes alerts + positions; 5 s sweep reports signal lost for expired position keys       | FR-08; QA 5.1               |
| Lifecycle Controller    | FastAPI router             | Acknowledge, classify, dispatch, on scene, close, false alarm (dispatcher); cancel (citizen); past alerts list                                        | FR-06, 08                   |
| Call Controller         | FastAPI router, Twilio SDK | POST /{id}/call (dispatcher only) starts bridged Twilio call; POST /twilio/call-status checks Twilio signature, records result (callback via Gateway) | FR-13                       |
| Emergency State Machine | Python module              | Transition table from Table 1.4; increments per-alert event sequence number                                                                           | FR-06                       |
| Realtime Gateway        | redis-py                   | Only Redis code: alert hash, GEO set, position keys + TTL, trail list, Pub/Sub, XADD to emergency.archive + notify.outbound                           | ASR-01; ADR-006             |
| History Reader          | SQLAlchemy 2, asyncpg      | Read-only emergency schema queries for history screens; the service never writes to PostgreSQL, the archive consumer does (Section 3.6.5)             | Section 3.6                 |

- The SOS path never waits on PostgreSQL or another service: the SOS Intake Handler talks only to the Realtime Gateway, and the caller's phone number already arrives in the JWT.

### **3.3.3 Identity & e-KYC Service**

[Figure 7 image: unchanged]

**Figure 7: [Component] CityPulse – Identity & e-KYC Service (C4 Level 3).** Source: `docs/diagrams/c4-level3-identity.mmd`

**Table 3.6: Identity & e-KYC Service component catalog**

| Component                                  | Technology            | Responsibility                                                                                   | Requirements            |
| :----------------------------------------- | :-------------------- | :----------------------------------------------------------------------------------------------- | :---------------------- |
| API Router & Auth Guard                    | FastAPI router, PyJWT | Sign-up, OTP, login open; JWT required on everything else                                        | QA 5.3                  |
| Onboarding Controller (handles e-KYC data) | FastAPI router, boto3 | Sign-up; OTP request + verify; kyc-private presigned upload URLs; KYC submission; status polling | FR-01, 02; QA 5.4       |
| Address Controller                         | FastAPI router        | Home pin + manual details (building, floor, apartment)                                           | FR-01                   |
| Session Controller                         | FastAPI router        | Login, refresh, logout; publishes the public key other services use to verify tokens             | ADR-008                 |
| Profile Controller                         | FastAPI router        | Profile; FCM device tokens; staff accounts + roles (manager only)                                | FR-08 to FR-14 (roles)  |
| Token Issuer                               | PyJWT, RS256          | Signs access + refresh tokens (sub, role, kyc_status, phone); private key never leaves it        | ADR-008                 |
| Geocoding Client                           | httpx                 | Reverse geocoding with timeout, retry, circuit breaker; on failure the user types the address    | FR-01; Table 2.4 row 13 |
| Job Publisher                              | redis-py              | XADD to kyc.verify and notify.outbound (OTP SMS)                                                 | C-08; ADR-002           |
| Identity Repository                        | SQLAlchemy 2, asyncpg | Only SQL on identity_db; identity_svc user                                                       | Constraint 1; ADR-004   |

- Figure 7 has no Crypto Vault: AES-256-GCM encryption and the National ID HMAC run only in the worker's kyc.verify consumer.
- The Identity service never sees a decrypted National ID; it stores upload keys and reads the verification result.



---

## **3.4 Dynamic view**

- The rubric asks for 2+ sequence diagrams, 1 of them for a QA scenario such as peak load. We drew 4, one per main flow.
- Figure 9 is the peak-load scenario (QA 5.2: a storm, 300 civic reports/min). Figure 8 covers QA 5.1 (SOS intake speed).
- Tables 3.7 and 3.8 map each part of those two M1 scenarios to the steps that answer it.
  Shared conventions:

- Lifelines = the Level 3 components from Section 3.3, in one shaded box per container; data stores are cylinders.
- UML 2.5.1 sequence notation [5]. Solid arrow, filled head: sync call. Open head: async message (Pub/Sub, stream entry, WebSocket frame, push). Dashed: reply. Activation bars: component busy.
- alt / opt / loop fragments: choices, optional steps, repetition. Steps are numbered for reference.
- Every client call passes through the API Gateway and the service's API Router & Auth Guard; both are left out for readability (stated in each legend).
- Paths, WebSocket frames and stream messages match Section 4.

### **3.4.1 Emergency SOS and live tracking**

[Figure 8 image: unchanged]

**Figure 8: [Dynamic] CityPulse – Emergency SOS, live tracking and dispatcher handling (QA 5.1).** Source: `docs/diagrams/seq-sos-live-tracking.puml`

1. Alert intake (steps 1–14): POST /api/emergency/sos with Idempotency-Key, body < 10 KB. Realtime Gateway claims the key first; a retry from a weak connection gets the existing alert back. Otherwise one Redis MULTI … EXEC stores the alert, adds its GEO position, queues ALERT_RECEIVED on emergency.archive and publishes alert.new. App gets 201 at once; Pub/Sub → Dispatcher Feed Hub → every open console.
2. Live tracking (steps 15–24): app opens the tracking WebSocket, token in the first frame, then 1 GPS frame every 3 s. Gateway updates the GEO set, the 15 s position key and the trail list, then publishes the position. No point for 15 s → the Feed Hub's 5 s sweep sends signal.lost.
3. Dispatcher handling (steps 25–49): acknowledge (and classify a panic SOS). Each state change: Lifecycle Controller → Realtime Gateway → seq + 1, archive event, publish. The Live Tracking Handler gets the same update and tells the citizen. Optional FR-13 branch: Twilio rings the dispatcher's line and bridges to the citizen; the number never reaches the console. On close, the app gets close code 4000 and stops tracking.
4. Archiving (steps 50–56): the archive consumer handles each event in 1 transaction: upsert emergencies (guarded by last_event_seq), then the child row. ALERT_CLOSED also turns the trail list into 1 LineString. XACK only after commit.
   **Table 3.7: QA 5.1 (emergency ingestion speed) mapped to Figure 8**

| Scenario part    | Milestone 1 scenario                                  | Where Figure 8 answers it                                                                                                            |
| :--------------- | :---------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------- |
| Source           | Citizen reporting an active emergency                 | Citizen lifeline + Mobile App (step 1)                                                                                               |
| Stimulus         | Taps an emergency category, submits SOS               | Steps 1–2: picks branch + sub-type; POST /api/emergency/sos, idempotency key, body < 10 KB                                           |
| Artifact         | Emergency Ingestion API                               | Emergency Realtime Service: SOS Intake Handler + Realtime Gateway (steps 2–11); Realtime Store is the only data store                |
| Environment      | Normal server operation                               | All containers up; path skips PostgreSQL, Identity and worker, so their state doesn't matter                                         |
| Response         | Server receives coordinates, alerts dispatchers       | Step 8: store alert + position, publish alert.new; step 11: receipt; steps 12–13: push to every console                              |
| Response measure | Citizen confirmation < 500 ms; dispatcher map < 1.0 s | Receipt: 1 idempotency check + 1 Redis transaction, no DB write. Map: 1 Pub/Sub message + 1 WebSocket push. M3 measures both with k6 |

Why it holds under load too:

- No PostgreSQL write until the archive consumer runs; a busy DB delays history, not the alert.
- No calls to other services: the JWT already carries role, KYC status and phone, and each service verifies it itself.
- GPS frame ≈ 150 bytes; Redis fans each update out to all consoles.
- No per-IP limit on /sos (many phones share 1 IP on mobile networks); instead, 1 active alert per citizen.
- Emergency runs in its own process, apart from OCR, face match and PostGIS, so KYC bursts can't slow it.

### **3.4.2 Civic report with presigned upload and the 30 m duplicate check**

[Figure 9 image: unchanged]

**Figure 9: [Dynamic] CityPulse – Civic report with presigned upload, 30 m duplicate check and queued intake (QA 5.2).** Source: `docs/diagrams/seq-civic-report-dedup.puml`

1. Photos (steps 1–7): app compresses each photo to ~400 KB, gets presigned URLs from the Media Controller (signed locally, 15 min), uploads straight to the Media Bucket. No image bytes via the API (Constraint 3, ASR-04).
2. Nearby check (steps 8–18): while the citizen is on the map, Geo Rules finds the closest open same-category ticket within 30 m; if found, the app offers an upvote.
3. Queued submit (steps 19–30): POST /tickets carries a new report or an upvote. Intake Controller checks every photo key starts with the caller's user id. Event Publisher claims the idempotency key + body hash, saves a QUEUED receipt, adds to civic.intake. Citizen gets 202 at once.
4. Worker recheck (steps 31–42): civic.intake consumer takes an advisory lock on the point's geohash cell and repeats the 30 m query in the same transaction → upvote (MERGED) or new ticket (ACCEPTED). intake_receipt_id is unique, so a redelivery changes nothing. After 5 failed deliveries: civic.intake.dlq, receipt FAILED.
5. Result (steps 43–49): app polls the receipt and shows the ticket.
   **Table 3.8: QA 5.2 (stability during spikes) mapped to Figure 9**

| Scenario part    | Milestone 1 scenario                                 | Where Figure 9 answers it                                                                                                                                                                                                                                  |
| :--------------- | :--------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Source           | Many citizens reporting in a sudden storm            | Many Citizen + Mobile App copies; Figure 9 shows 1, all follow the same path                                                                                                                                                                               |
| Stimulus         | 300 reports per minute                               | Steps 19–29 run per report, ~5 per second                                                                                                                                                                                                                  |
| Artifact         | Ingestion queue (Redis or RabbitMQ) and database     | Redis Streams chosen (C-04, ADR-002): civic.intake stream in the Realtime Store; civic schema in the Operations DB, written only by the civic.intake consumer during intake (steps 31–41)                                                                  |
| Environment      | High system load                                     | Intake Controller + Event Publisher write only to Redis (steps 22, 27); worker drains the backlog at its own pace (step 31), so PostgreSQL never sees the full spike                                                                                       |
| Response         | Reports go to an async queue; immediate receipt code | Step 27 adds to civic.intake; step 29 returns 202 + receipt_id                                                                                                                                                                                             |
| Response measure | 0 lost reports (100% saved); 99.9% API availability  | XACK only after COMMIT (steps 36, 39, 41), so a worker crash means redelivery; repeat failures → dead-letter stream + FAILED receipt (step 42), kept for replay; idempotency key blocks duplicates; no request waits on the DB. M3 runs this spike with k6 |

### **3.4.3 One-time e-KYC onboarding**

[Figure 10 image: unchanged]

**Figure 10: [Dynamic] CityPulse – One-time e-KYC onboarding with background verification (QA 5.3, 5.4).** Source: `docs/diagrams/seq-ekyc-onboarding.puml`

1. Account + OTP (steps 1–18): code saved only as a hash. SMS goes via notify.outbound, addressed by phone (no account yet); the worker deletes the message after sending. After the check, the account is created as UNVERIFIED and the first tokens are returned.
2. Home address (steps 19–30): reverse geocoding with a 2 s timeout, 1 retry, circuit breaker. On failure the citizen types the address, so a Maps outage never blocks sign-up.
3. ID + selfie (steps 31–43): guided overlay scan; 3 images upload straight to the private KYC bucket; submission recorded as PENDING; kyc.verify job queued; app shows a progress screen.
4. Background verification (steps 44–56): kyc.verify consumer reads the images, runs OCR, liveness and face match, computes the National ID HMAC. ID already verified on another account → reject. Otherwise encrypt the ID number + OCR fields (AES-256-GCM), mark VERIFIED, push to the app.
5. New token (steps 57–67): the step 17 token still says PENDING, so after VERIFIED the app refreshes and gets a VERIFIED token. Civic reporting opens then; SOS works from step 18, whatever the KYC status.

- QA 5.4 (sign-up < 3 min): slow checks (1 to 5 s CPU each) run in the background while the citizen continues.
- QA 5.3: no other service sees the ID images or the decrypted ID; only the worker's Identity module holds the encryption and HMAC keys.

### **3.4.4 Repair, completion proof and citizen feedback**

[Figure 11 image: unchanged]

**Figure 11: [Dynamic] CityPulse – Repair, completion proof and citizen feedback loop.** Source: `docs/diagrams/seq-repair-feedback-loop.puml`

1. Assignment (steps 1–9): dispatcher or manager assigns a crew. In 1 transaction the Ticket State Machine runs UPDATE … WHERE status = :expected, creates the work order, writes history, then requests a crew push. Triage (SUBMITTED → TRIAGED) works the same way and is optional, so it is left out.
2. Travel + work (steps 10–16): crew sees orders sorted by distance; moves the ticket to EN_ROUTE, then IN_PROGRESS.
3. Completion proof (steps 17–37): in-app camera only (gallery off), with GPS + capture time. Upload URL signed only for a member of the crew with the active work order. Geo Rules checks ≤ 50 m from the ticket. Too far or photo > 10 min old → 422, ticket stays IN_PROGRESS. Otherwise RESOLVED; reporter + upvoters get a push with before/after photos.
4. Citizen feedback (steps 38–64): reporter only. Confirm → both ratings saved, CLOSED_VERIFIED. Dispute → new photo, DISPUTED_ESCALATED, managers alerted; manager accepts (ticket reopened for a new assignment) or rejects with a reason (CLOSED_BY_MANAGER). No reply in 72 h → worker timer closes it as CLOSED_AUTO, no actor.

- Every state change goes through the Ticket State Machine; when two requests race, the second finds a different state and gets 409.

## **3.5 Deployment view**

- Shows the nodes CityPulse runs on, its 2 environments, and where each Figure 4 container is deployed.
- Figure 12 = demo environment (M3 and M4 demos); Table 3.12 lists how local development differs.
- Both use the same Docker Compose [13] file: 1 docker compose up starts everything.
  [Figure 12 image: unchanged]

**Figure 12: [Deployment] CityPulse – demo environment (Docker Compose on one Linux VM).** Source: `docs/diagrams/deployment.mmd`

Notation (UML deployment stereotypes [5], drawn in Mermaid like the C4 diagrams):

- `<<device>>`: physical or virtual machine. `<<execution environment>>`: software that runs software (browser, Docker Engine). `<<container>>`: 1 Docker container with its image and artifact.
- Cylinders: containers keeping data on a volume. Clouds: managed or external services.
- Dashed frames group the 2 client devices, the 2 Docker networks (edge, backend) and the external services.
- To avoid crossings, the 4 app containers share 1 Application tier frame and the 3 external systems share 1 External services frame; a frame's arrow stands for its containers' paths, labelled with the user. Table 3.11 lists every path, incl. those the figure omits (Twilio webhook, FCM pushes, map tiles).

### **3.5.1 Element catalog**

**Table 3.9: Deployment element catalog**

| Node                      | UML type              | Software or image                                                               | Runs or stores                                                                       | Ports and protocols                                                                                  | Notes                                                                                                                                                |
| :------------------------ | :-------------------- | :------------------------------------------------------------------------------ | :----------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------- |
| Citizen or crew phone     | Device                | Android or iOS                                                                  | Mobile app (Flutter 3.50 build)                                                      | Out: HTTPS/WSS to gateway; HTTPS to storage (presigned); in: FCM pushes                              | Camera + precise GPS permissions (Constraint 4); 1 app for citizens and crews, JWT role picks screens                                                |
| Dispatcher or manager PC  | Device                | Any desktop OS                                                                  | Browser running the Web Console                                                      | Out: HTTPS/WSS to gateway; HTTPS GET to storage (photos)                                             | Nothing installed; console loaded from gateway                                                                                                       |
| Application host          | Device                | Linux VM: 4 vCPU, 8 GB RAM, 80 GB disk; any provider (e.g., Azure for Students) | Docker Engine + Compose                                                              | Only 80 and 443 open in cloud firewall                                                               | 1 VM hosts every server-side container                                                                                                               |
| Docker Engine and Compose | Execution environment | Docker Engine + Compose plugin                                                  | All containers below; 2 networks; 2 named volumes                                    | n/a                                                                                                  | Health check + restart: unless-stopped on every container                                                                                            |
| gateway                   | Container             | nginx:1.30                                                                      | API Gateway (container 3) + Web Console static files (container 2)                   | Publishes 80 (→ HTTPS) and 443; forwards to services on 8000                                         | On edge + backend; Let's Encrypt cert; rate + body limits (Table 4.2)                                                                                |
| identity                  | Container             | python:3.15-slim (fallback 3.14-slim)                                           | Identity & e-KYC Service (container 4)                                               | Listens 8000 (backend); calls PostgreSQL 5432, Redis 6379, Maps API (HTTPS)                          | Only holder of the JWT private key                                                                                                                   |
| civic                     | Container             | python:3.15-slim                                                                | Civic Workflow Service (container 5)                                                 | Listens 8000; calls PostgreSQL 5432, Redis 6379                                                      | Signs civic presigned URLs locally                                                                                                                   |
| emergency                 | Container             | python:3.15-slim                                                                | Emergency Realtime Service (container 6)                                             | Listens 8000 (HTTP + WebSocket); calls Redis 6379, PostgreSQL 5432 (read only), Twilio Voice (HTTPS) | Logs in as emergency_svc (read only)                                                                                                                 |
| worker                    | Container             | python:3.15-slim (fallback 3.14-slim)                                           | Background Worker (container 7): civic, identity, emergency modules                  | No listening port; calls PostgreSQL, Redis, storage, Twilio SMS, FCM                                 | Only holder of AES-256 + HMAC keys; 1 connection pool per module, each with its own login                                                            |
| postgres                  | Container             | postgis/postgis:18-3.6                                                          | Identity DB (container 8, identity_db) + Operations DB (container 9, citypulse_db)   | 5432, backend only                                                                                   | pgdata volume; 4 logins: identity_svc, civic_svc, emergency_svc (read only), emergency_archive (archive consumer only); nightly pg_dump, kept 7 days |
| redis                     | Container             | redis:8.10                                                                      | Realtime Store (container 10)                                                        | 6379, backend only                                                                                   | redisdata volume; AOF, appendfsync everysec; password required                                                                                       |
| Supabase Storage          | Managed service       | S3-compatible API                                                               | KYC Document Bucket (container 11, kyc-private) + Media Bucket (container 12, media) | HTTPS 443                                                                                            | Private buckets; server-side encryption on kyc-private; 15 min presigned URLs only                                                                   |
| External services         | External systems      | Mapbox or Google Maps, Twilio, FCM                                              | Maps + reverse geocoding; SMS + voice; push                                          | HTTPS 443                                                                                            | Each container holds only the credentials it needs (Table 3.11)                                                                                      |

### **3.5.2 Container-to-node mapping**

**Table 3.10: Where each C4 container runs**

| #   | Container (Figure 4)       | Demo environment                                | Local environment                              |
| :-- | :------------------------- | :---------------------------------------------- | :--------------------------------------------- |
| 1   | Mobile App                 | Release build on team Android + iOS test phones | Debug build on emulator or phone on same Wi-Fi |
| 2   | Web Console                | Static build served by gateway, run in browser  | Vite dev server, or the same static build      |
| 3   | API Gateway                | gateway container                               | gateway container, HTTP on localhost, no cert  |
| 4   | Identity & e-KYC Service   | identity container                              | Same                                           |
| 5   | Civic Workflow Service     | civic container                                 | Same                                           |
| 6   | Emergency Realtime Service | emergency container                             | Same                                           |
| 7   | Background Worker          | worker container                                | Same                                           |
| 8   | Identity Database          | identity_db in postgres container               | Same                                           |
| 9   | Operations Database        | citypulse_db in postgres container              | Same                                           |
| 10  | Realtime Store             | redis container                                 | Same                                           |
| 11  | KYC Document Bucket        | Supabase Storage bucket kyc-private             | Bucket kyc-private in a minio container        |
| 12  | Media Bucket               | Supabase Storage bucket media                   | Bucket media in a minio container              |

- Containers 8 + 9 share 1 PostgreSQL server; 11 + 12 share 1 storage service (Section 3.2).
- Figure 4 still shows them separately because each has its own credentials. Section 7 lists the single PostgreSQL server as a risk.

### **3.5.3 Communication paths**

**Table 3.11: Communication paths in the deployment**

| From                               | To                         | Protocol and port        | Purpose                                                 |
| :--------------------------------- | :------------------------- | :----------------------- | :------------------------------------------------------ |
| Phone, browser                     | gateway                    | HTTPS + WSS, 443         | All API calls, live GPS, dispatcher feed                |
| Phone, browser                     | Supabase Storage           | HTTPS 443, presigned URL | Upload photos, ID scans, audio; download photos         |
| Phone, browser                     | Mapbox or Google Maps      | HTTPS 443                | Map tiles (client SDK)                                  |
| gateway                            | identity, civic, emergency | HTTP + WebSocket, 8000   | Path-prefix routing                                     |
| identity, civic, worker            | postgres                   | TCP 5432                 | SQL, own login each                                     |
| emergency                          | postgres                   | TCP 5432                 | Read-only history queries                               |
| identity, civic, emergency, worker | redis                      | RESP 6379                | Streams, Pub/Sub, live keys, receipts, caches           |
| identity                           | Mapbox or Google Maps      | HTTPS 443                | Reverse geocoding                                       |
| emergency                          | Twilio Voice               | HTTPS 443                | Start FR-13 call                                        |
| Twilio                             | gateway                    | HTTPS 443                | Call-status webhook → /api/emergency/twilio/call-status |
| worker                             | Twilio SMS                 | HTTPS 443                | OTP codes                                               |
| worker                             | FCM                        | HTTPS 443                | Push notifications                                      |
| FCM                                | Phone                      | FCM + APNs               | Push delivery                                           |
| worker                             | Supabase Storage           | HTTPS 443                | Read ID scans + selfies for OCR, face match             |

- Only the gateway accepts connections from outside the host; PostgreSQL and Redis publish no ports (backend network only).
- backend still allows outgoing traffic, since services must reach Twilio, Maps, FCM and storage.

### **3.5.4 Environment**

**Table 3.12: Environments**

|                | Local (development)                                                                 | Demo (Milestones 3 and 4)                               |
| :------------- | :---------------------------------------------------------------------------------- | :------------------------------------------------------ |
| Host           | Developer laptop + Docker Desktop                                                   | 1 cloud Linux VM, 4 vCPU, 8 GB RAM                      |
| Start command  | docker compose up                                                                   | docker compose -f compose.yml -f compose.demo.yml up -d |
| Gateway        | HTTP on localhost, no cert                                                          | HTTPS, Let's Encrypt cert on demo domain                |
| Object storage | minio container; port 9000 published for emulator presigned URLs                    | Supabase Storage                                        |
| Twilio         | Test credentials; worker also logs each OTP                                         | Trial account; calls/texts only team's verified numbers |
| FCM            | Firebase test project                                                               | Same project, demo app IDs                              |
| Seed data      | Script: 5 departments + categories, 3 zones, 2 crews, demo accounts for all 4 roles | Same script, run once                                   |
| Secrets        | .env.local, never committed                                                         | Docker secret files on the VM, root-only                |

### **3.5.5 How the deployment supports the quality attributes**

- **Availability (QA 5.2):** every container auto-restarts with a health check (/healthz on services, pg_isready, redis-cli ping). Services start only after PostgreSQL and Redis are healthy. Redis AOF on a volume: a restart loses ≤ ~1 s of writes; unacked stream messages are redelivered.
- **Performance (QA 5.1):** Emergency has its own container and CPU share, so worker OCR bursts don't slow SOS intake. Services and Redis talk over the Docker bridge on one host.
- **Security (QA 5.3):** firewall opens only 80 and 443. Each secret reaches only its container: JWT private key → identity; AES-256 + HMAC keys → worker; Twilio keys → emergency + worker; each DB login has its own password. Buckets are private, presigned URLs only.
- **Modifiability (QA 5.5):** 1 image per service; `docker compose up -d --build civic` rebuilds Civic while Emergency keeps running.
- **Scaling (later):** prototype runs 1 copy of each container. Worker can scale with --scale worker=3 (consumer groups split messages); Emergency can too (Pub/Sub reaches every copy). Input for M4's evolution scenario.

## **3.6 Data view**

- Lists the main stored entities, each one's owner, and why each kind of data lives in PostgreSQL, Redis or object storage.
- Ownership rule (Section 2): each service reads and writes only its own data; no service connects to another's DB or schema. Foreign data comes from the JWT, a REST call or a stream message.
- 3 ERD figures, 1 per owner (Identity DB, civic schema, emergency schema), each matching 1 ownership boundary in Figure 4. All use Information Engineering (crow's foot) notation with their own notation key.

### **3.6.1 Storage choices**

**Table 3.13: Storage choice for each kind of data**

| Kind of data                                          | Store                                                     | Reason                                                                                                              | Rejected alternative                                                         |
| :---------------------------------------------------- | :-------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------ | :--------------------------------------------------------------------------- |
| Users, e-KYC results, tokens                          | Identity DB (PostgreSQL 18, own DB user)                  | ACID; unique phone + National ID; separate credential, no other service reads PII (Constraint 1, ADR-004)           | users table in the shared ops DB, joinable to tickets by mistake             |
| Civic tickets, work orders, ratings, disputes, config | Operations DB, civic schema (PostgreSQL 18 + PostGIS 3.6) | 30 m + 50 m checks are ST_DWithin on a GiST index (Constraint 2) [12]; state machine needs transactions + row locks | MongoDB geo: weaker multi-row transactions; Constraint 2 names PostGIS       |
| Emergency records, GPS trails, call log               | Operations DB, emergency schema                           | Durable audit/reporting record; trail saved once as a LineString at alert end                                       | Writing every 3 s GPS point to PostgreSQL: DB write on SOS hot path (ASR-01) |
| Live alerts, positions, receipts, caches, job queues  | Realtime Store (Redis 8.10, AOF every second)             | Sub-ms reads/writes; GEO; Pub/Sub fan-out; Streams + consumer groups for 4 queues [11] (ADR-002, ADR-006)           | RabbitMQ + separate cache: 2 systems to run                                  |
| ID scans, selfies                                     | KYC Document Bucket (S3-compatible, private)              | Large binaries; server-side encryption; 15 min presigned URLs only (QA 5.3)                                         | BYTEA in PostgreSQL: big, slow-to-back-up DB                                 |
| Report, completion, dispute photos; SOS audio         | Media Bucket (S3-compatible)                              | Direct client upload; API never carries image bytes (Constraint 3, ADR-005)                                         | Upload via API: breaks Constraint 3, ties up API workers in spikes           |

### **3.6.2 Data ownership**

**Table 3.14: Ownership matrix**

| Data set                                             | Owner (only writer)                                                         | Code that writes it                                                                                            | Other readers (how)                                                                     |
| :--------------------------------------------------- | :-------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------- |
| identity_db (all tables)                             | Identity & e-KYC Service                                                    | Identity service; worker kyc.verify + notify.outbound consumers (Identity module, Identity DB user)            | None directly; others read sub, role, kyc_status, phone from the JWT (ADR-008)          |
| kyc-private bucket                                   | Identity & e-KYC Service                                                    | Mobile App via presigned PUT                                                                                   | kyc.verify consumer (OCR read); manager reviewing a failed KYC via 15 min presigned GET |
| citypulse_db.civic                                   | Civic Workflow Service                                                      | Civic service; civic.intake consumer; 72 h auto-close + analytics-refresh timers (Civic module, Civic DB user) | Web Console + Mobile App, Civic REST only                                               |
| civic-media/ prefix (Media Bucket)                   | Civic Workflow Service                                                      | Mobile App via presigned PUT                                                                                   | Web Console + Mobile App via presigned GET from Civic                                   |
| citypulse_db.emergency                               | Emergency Realtime Service                                                  | emergency.archive consumer only (Emergency module, emergency_archive login)                                    | Web Console via Emergency REST, which never returns reporter_phone                      |
| emergency-media/ prefix (Media Bucket)               | Emergency Realtime Service                                                  | Mobile App via presigned PUT (panic audio)                                                                     | Web Console via presigned GET from Emergency                                            |
| Redis keys civic:\*                                  | Civic Workflow Service                                                      | Civic service; civic.intake consumer                                                                           | Civic only                                                                              |
| Redis keys emergency:\* + emergency:dispatch channel | Emergency Realtime Service                                                  | Emergency service                                                                                              | Emergency only; consoles get updates over WebSocket, never from Redis                   |
| Redis streams                                        | Producing service writes; owning module's consumer group reads (Table 3.18) |                                                                                                                |                                                                                         |

- Each DB user reaches exactly 1 database or schema. The worker is 1 process but opens 1 pool per module, each logged in as that module's user, so a civic consumer bug cannot write to identity_db.
- emergency schema has 2 logins: emergency_svc (read only, Emergency service) and emergency_archive (write, archive consumer only), so the DB itself stops the Emergency service from writing.
- civic and emergency tables refer to users by the JWT sub UUID (e.g., tickets.reporter_id): logical references, marked LR in the figures. No cross-DB foreign keys (PostgreSQL can't enforce them, and they would couple services).
- To show a name (e.g., a crew member on the console), Civic uses crew_members.display_name, copied when a manager adds the worker to a crew.

### **3.6.3 Identity Database**

[Figure 13 image: unchanged]

**Figure 13: [Data View] Identity Database (identity_db).** Source: `docs/diagrams/data-erd-identity.puml`

**Table 3.15: Identity Database entity catalog**

| Entity         | Contents                                                                                                                                                                                               | Rules                                                                                                                                                                  |
| :------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| users          | 1 row per account: phone, name, password hash, role (CITIZEN, DISPATCHER, WORKER, MANAGER), kyc_status, home pin, address details as JSONB (governorate, district, street, building, floor, apartment) | phone_number unique; home pin = 2 numbers, so no PostGIS needed here                                                                                                   |
| kyc_records    | 1 row per e-KYC attempt: storage keys (ID front, ID back, selfie), OCR result, face-match score, liveness result, status                                                                               | National ID + OCR fields AES-256-GCM encrypted before insert; national_id_hmac unique over VERIFIED rows (1 ID can't verify 2 accounts); many attempts, max 1 VERIFIED |
| device_tokens  | FCM tokens for the user's phones                                                                                                                                                                       | Read by notify.outbound consumer for push                                                                                                                              |
| refresh_tokens | Refresh token hashes, expiry + revocation times                                                                                                                                                        | Hash only; logout or password change revokes rows                                                                                                                      |
| otp_attempts   | Hashed SMS codes, expiry, attempt count                                                                                                                                                                | No FK (code sent before the user row exists); attempt count limits brute force                                                                                         |
| audit_log      | Security events: logins, KYC decisions, every presigned GET of a KYC document                                                                                                                          | Insert-only                                                                                                                                                            |

### **3.6.4 Operations Database, schema civic**

[Figure 14 image: unchanged]

**Figure 14: [Data View] Operations Database, schema civic.** Source: `docs/diagrams/data-erd-civic.puml`

**Table 3.16: civic schema entity catalog**

| Entity                | Contents                                                                                                              | Rules                                                                                                                                                                  |
| :-------------------- | :-------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| departments           | Municipal departments (Roads, Lighting, Water, Waste, Parks)                                                          | Config data; new department = 1 INSERT, no code change, no restart (QA 5.5, ADR-009)                                                                                   |
| categories            | 5 report categories, each with a department + SLA hours                                                               | Cached in Redis 60 s, so a manager's change shows within a minute                                                                                                      |
| zones                 | City zones as PostGIS polygons                                                                                        | New ticket's zone_id from ST_Within(location, boundary)                                                                                                                |
| crews, crew_members   | Crews by zone + department; workers per crew                                                                          | crew_members.user_id = logical ref to identity_db.users                                                                                                                |
| tickets               | 1 row per civic issue: reporter, category, zone, severity, status, location point, landmark, upvote count, timestamps | GiST index on location (30 m check); intake_receipt_id unique (no duplicate ticket on redelivery); UPDATE ... WHERE status = <expected>; illegal change → 409 Conflict |
| ticket_subscribers    | Reporter + every upvoter                                                                                              | Key (ticket_id, user_id) blocks double upvotes; only source = REPORTER can confirm, dispute, rate                                                                      |
| ticket_media          | Keys of INITIAL (1–3 per ticket), COMPLETION, DISPUTE photos                                                          | COMPLETION photo: capture_location within 50 m of ticket (ST_DWithin); linked to its work order                                                                        |
| work_orders           | Each crew assignment                                                                                                  | Many per ticket over time (e.g., after accepted dispute); partial unique index allows 1 ACTIVE                                                                         |
| ticket_status_history | Every state change, actor + reason                                                                                    | Insert-only; actor_id empty when the 72 h timer closes (CLOSED_AUTO); source of response-time analytics                                                                |
| ratings               | Response Speed + Repair Quality (1–5 each), optional comment                                                          | 1 per work order; CHECK keeps both 1–5                                                                                                                                 |
| disputes              | Reporter's reason, new photo, manager's decision                                                                      | 1 per work order; accept → REOPENED; reject → CLOSED_BY_MANAGER                                                                                                        |
| audit_log             | Manager + dispatcher actions on tickets                                                                               | Insert-only                                                                                                                                                            |

- FR-14 analytics read 2 materialized views built from tickets + ticket_status_history: mv_defect_heatmap (open tickets per grid cell and category) and mv_response_times (time between states per category and crew).
- The worker refreshes both every 5 min with REFRESH MATERIALIZED VIEW CONCURRENTLY, so dashboards never run heavy queries on live tables.

### **3.6.5 Operations Database, schema emergency**

[Figure 15 image: unchanged]

**Figure 15: [Data View] Operations Database, schema emergency.** Source: `docs/diagrams/data-erd-emergency.puml`

- While an alert is active, its live copy is in Redis (Table 3.18), keeping PostgreSQL off the SOS hot path (ASR-01).
- The Emergency service never writes to PostgreSQL. It publishes each durable change on emergency.archive (alert received, status changed, audio attached, call requested, call status, alert closed); the archive consumer writes them, usually within seconds.
- Each event has a per-alert sequence number + a small alert snapshot. Per event, 1 transaction: upsert emergencies from the snapshot (INSERT ... ON CONFLICT DO UPDATE, applied only if seq > last_event_seq), write the child row, XACK after commit.
- Result: the parent row always exists before any child row, even if 2 workers handle one alert's events out of order. No call record fails its FK, and a late event can't overwrite newer state.
  **Table 3.17: emergency schema entity catalog**

| Entity                   | Contents                                                                                                                                                                                                                | Rules                                                                                                                                                                                                                                                                               |
| :----------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| emergencies              | 1 row per SOS: reporter, reporter's KYC status at send time, branch (POLICE, AMBULANCE, FIRE, UNCLASSIFIED), sub-type, priority, status, first location, optional audio key, handling dispatcher, 1 timestamp per state | id created at intake, also the Redis key; reporter_phone from JWT phone claim, in no API response, set to NULL by a worker timer 90 days after close; reporter_kyc_status from JWT kyc_status: any signed-in citizen can SOS, and this tells the dispatcher if e-KYC isn't finished |
| emergency_status_history | Every state change, actor + time                                                                                                                                                                                        | Insert-only; source_event_id (stream entry id) unique, so a redelivered event isn't recorded twice                                                                                                                                                                                  |
| emergency_tracks         | Full GPS trail as 1 LineString; point count; start + end times                                                                                                                                                          | Written once from the Redis trail list at close                                                                                                                                                                                                                                     |
| emergency_calls          | Each FR-13 call: dispatcher, Twilio call SID, status, times, duration                                                                                                                                                   | Created from call-requested event; updated from Twilio status callbacks (as call-status events)                                                                                                                                                                                     |
| audit_log                | Dispatcher actions (acknowledge, dispatch, false alarm, call)                                                                                                                                                           | Insert-only                                                                                                                                                                                                                                                                         |

### **3.6.6 Realtime Store (Redis)**

**Table 3.18: Redis keys and streams**

| Key or stream                                                                | Redis type                    | Owner                                                 | Lifetime                      | Purpose                                                                                                 |
| :--------------------------------------------------------------------------- | :---------------------------- | :---------------------------------------------------- | :---------------------------- | :------------------------------------------------------------------------------------------------------ |
| civic.intake                                                                 | Stream, group civic-workers   | Civic                                                 | Trimmed to ~100,000 entries   | Reports + upvotes awaiting the 30 m recheck                                                             |
| kyc.verify                                                                   | Stream, group kyc-workers     | Identity                                              | Trimmed                       | OCR + face-match jobs                                                                                   |
| emergency.archive                                                            | Stream, group archive-workers | Emergency                                             | Trimmed                       | Alert events (seq + snapshot) to write to PostgreSQL                                                    |
| notify.outbound                                                              | Stream, group notify-workers  | Identity consumes; Identity, Civic, Emergency produce | Trimmed                       | SMS + push by user_id; OTP addressed by phone (no account yet), deleted after send                      |
| civic.intake.dlq, kyc.verify.dlq, emergency.archive.dlq, notify.outbound.dlq | Stream                        | Same as main stream                                   | 7 days, trimmed to ~10,000    | Dead letters after 5 failed deliveries, so they can't block the group; inspected + replayed after a fix |
| civic:receipt:{receipt_id}                                                   | Hash                          | Civic                                                 | 24 h                          | Receipt status: QUEUED, ACCEPTED, MERGED, FAILED                                                        |
| civic:idem:{user_id}:{key}                                                   | String                        | Civic                                                 | 24 h                          | Idempotency-Key → receipt + body hash; same body = same receipt; different body = rejected              |
| civic:categories                                                             | String (JSON)                 | Civic                                                 | 60 s                          | Category list for app + console                                                                         |
| emergency:idem:{user_id}:{key}                                               | String                        | Emergency                                             | 24 h                          | Same protection for POST /sos: key → alert id + body hash                                               |
| emergency:alert:{id}                                                         | Hash                          | Emergency                                             | 24 h after final state        | Live alert: status, branch, priority, reporter phone, reporter KYC status, event seq counter            |
| emergency:live                                                               | GEO set                       | Emergency                                             | Member removed at final state | Latest position of every active alert (dispatcher map)                                                  |
| emergency:pos:{id}                                                           | String                        | Emergency                                             | 15 s                          | Expires after 15 s with no GPS → console shows "signal lost"                                            |
| emergency:trail:{id}                                                         | List                          | Emergency                                             | Deleted after archiving       | Every GPS point, capped at 2,000 (~100 min at 3 s), builds the LineString                               |
| emergency:dispatch                                                           | Pub/Sub channel               | Emergency                                             | Not stored                    | New alerts + position updates to every console                                                          |

- AOF with appendfsync everysec: a crash loses ≤ ~1 s of writes. A lost GPS point is fine; the next arrives 3 s later.
- XACK only after the DB commit, so a worker crash loses no report or alert event; a message failing 5 deliveries moves to its dead-letter stream.

### **3.6.7 Object storage**

**Table 3.19: Buckets and key layout**

| Bucket or prefix               | Key pattern                                                     | Owner     | Protection                                                                            | Retention                              |
| :----------------------------- | :-------------------------------------------------------------- | :-------- | :------------------------------------------------------------------------------------ | :------------------------------------- |
| kyc-private                    | {user_id}/{kyc_record_id}/id_front.jpg, id_back.jpg, selfie.jpg | Identity  | Private; server-side encryption; 15 min presigned URLs; every GET logged in audit_log | Deleted 30 days after account deletion |
| Media Bucket, civic-media/     | uploads/{user_id}/{uuid}.jpg                                    | Civic     | Private; presigned URLs only                                                          | While the ticket exists                |
| Media Bucket, emergency-media/ | sos/{emergency_id}/audio.m4a                                    | Emergency | Private; presigned URLs only                                                          | While the emergency record exists      |

- Civic photos are uploaded before the ticket exists (the worker creates it later), so keys start with the uploader's id, not a ticket id.
- The civic.intake consumer links them in ticket_media to the new ticket, or to the existing one for an upvote.
- The service checks the user id in each key against the JWT sub, so nobody can attach another person's photo.

### **3.6.8 Integrity and consistency rules**

- **Inside one owner, strong consistency:** ticket creation, upvote merging and every status change run in 1 PostgreSQL transaction. The 30 m recheck takes an advisory lock on the point's geohash cell, so 2 simultaneous reports of one pothole can't both create a ticket.
- **Between owners, eventual consistency:** data moves only via Redis Streams (at-least-once). Every consumer is idempotent: tickets.intake_receipt_id unique; emergency events guarded by last_event_seq + unique source_event_id; KYC job checks record status before writing.
- **No distributed transactions:** a job still failing after 5 deliveries goes to a dead-letter stream and ends FAILED (e.g., a FAILED receipt) with the user notified, so nothing is left half-written across 2 stores.
- **Protection at 3 levels:** disk encryption on DB + storage servers; AES-256-GCM field encryption for National ID + OCR data; TLS on every connection.



---

# **4. Interfaces**

- Covers every interface that crosses a container boundary in Figure 4.
- REST APIs the clients call via the Gateway; the Emergency service's 2 WebSocket channels; messages on the 4 Redis streams; calls to external systems; and the shared error model.

## **4.1 Common conventions**

**Table 4.1: Conventions shared by all REST endpoints**

| Topic                  | Rule                                                                                                                                                                             |
| :--------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Base paths             | Gateway routes /api/identity/\*, /api/civic/\*, /api/emergency/\*, /ws/emergency/\* to the owning service; clients never call a service directly                                 |
| Format                 | JSON (application/json, UTF-8); snake_case fields; errors as application/problem+json (Section 4.7)                                                                              |
| Ids and time           | UUIDs (config tables: small integers); ISO 8601 UTC, e.g., 2026-11-24T19:30:05Z                                                                                                  |
| Coordinates            | WGS 84 decimal degrees, {"lat": 30.0444, "lng": 31.2357}; zones + heatmaps in GeoJSON                                                                                            |
| Authentication         | Authorization: Bearer \<access JWT\> everywhere except sign-up, OTP, login, refresh, JWKS, Twilio callback; each service verifies the RS256 JWT [9] locally (ADR-008)            |
| Tokens                 | Access 15 min; refresh 30 days, rotated on every refresh                                                                                                                         |
| Roles                  | CITIZEN, WORKER, DISPATCHER, MANAGER from the JWT role claim; each endpoint lists its roles; others get 403                                                                      |
| KYC gate               | Civic reporting needs kyc_status = VERIFIED; SOS works for any signed-in citizen                                                                                                 |
| Idempotency            | POST /api/civic/tickets + POST /api/emergency/sos need Idempotency-Key (UUID v4). Same key + same body within 24 h → first response; different body → 422 IDEMPOTENCY_KEY_REUSED |
| Optimistic concurrency | State changes name the action, not the new state (e.g., POST …/acknowledge); not allowed now → 409 with current state                                                            |
| Pagination             | Cursor: ?limit= (default 20, max 100), ?cursor=; responses carry next_cursor (null on last page)                                                                                 |
| Tracing                | Gateway adds X-Request-ID if missing; every service logs it and returns it as trace_id in errors                                                                                 |
| Versioning             | No version segment; additive-only changes (new optional fields, new endpoints); breaking change → new prefix, e.g., /api/v2/civic                                                |
| Personal data          | No response contains reporter_phone, National ID number or OCR fields; phone numbers + tokens never logged                                                                       |
| CORS                   | Web Console origin only; Mobile App needs no CORS                                                                                                                                |

**Table 4.2: Gateway limits (Nginx)**

| Route                             | Rate limit                    | Max body | Read timeout | Note                                                                                                                                                            |
| :-------------------------------- | :---------------------------- | :------- | :----------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| /api/identity/otp/request         | 3 req/min per IP              | 4 KB     | 10 s         | Service also caps 5 codes per phone per hour (otp_attempts)                                                                                                     |
| /api/identity/auth/login          | 10 req/min per IP             | 4 KB     | 10 s         |                                                                                                                                                                 |
| /api/emergency/sos                | No IP limit                   | 16 KB    | 5 s          | Egyptian carriers put many phones behind 1 IP (carrier-grade NAT); an IP limit could block real emergencies. Per-user limit instead: 1 active alert per citizen |
| /api/emergency/twilio/call-status | 30 req/s                      | 16 KB    | 10 s         | Twilio form posts; no JWT                                                                                                                                       |
| /ws/emergency/\*                  | 10 new connections/min per IP | n/a      | 60 s idle    | Server ping every 20 s keeps it open                                                                                                                            |
| All other /api/\*                 | 30 req/s per IP, burst 60     | 64 KB    | 10 s         | No image bytes pass the Gateway (Constraint 3)                                                                                                                  |

- Nginx's own errors (413, 429, 502, 503, 504) return the same problem+json body via error_page rules (Section 4.7), so apps parse 1 error format.

## **4.2 Identity & e-KYC Service API (/api/identity)**

**Table 4.3: Identity endpoints**

| Method & path                                           | Tag (controller) | Roles   | Request → success response                                                                                                                                         | Main errors                                                                                        | FR                     |
| :------------------------------------------------------ | :--------------- | :------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------- | :--------------------- |
| POST /otp/request                                       | Onboarding       | public  | {phone_number, purpose: SIGNUP\|RESET} → 202 {otp_id, expires_in: 300, resend_after: 60}; SMS queued on notify.outbound                                            | 409 PHONE_ALREADY_REGISTERED (signup), 429 OTP_LIMIT                                               | FR-01                  |
| POST /signup                                            | Onboarding       | public  | {otp_id, code, full_name, phone_number, password} → 201 {user, access_token, refresh_token}, kyc_status = UNVERIFIED                                               | 422 OTP_INVALID, 410 OTP_EXPIRED, 429 OTP_ATTEMPTS_EXCEEDED, 422 VALIDATION_FAILED (weak password) | FR-01                  |
| POST /kyc/upload-urls                                   | Onboarding       | CITIZEN | {} → 200 {kyc_record_id, uploads: {id_front, id_back, selfie: {url, key, method: "PUT", headers, expires_at}}}; keys {user_id}/{kyc_record_id}/…; URLs live 15 min | 409 KYC_ALREADY_VERIFIED, 409 KYC_IN_PROGRESS                                                      | FR-02                  |
| POST /kyc                                               | Onboarding       | CITIZEN | {kyc_record_id, liveness: {challenge, completed_at}} → 202 {kyc_record_id, status: PENDING}; job on kyc.verify                                                     | 403 KYC_KEY_NOT_OWNED, 409 KYC_IN_PROGRESS                                                         | FR-02                  |
| GET /kyc/status                                         | Onboarding       | CITIZEN | → 200 {status: UNVERIFIED\|PENDING\|VERIFIED\|REJECTED, rejection_code?, updated_at}                                                                               | n/a                                                                                                | FR-02, QA 5.4          |
| GET /address/lookup?lat&lng                             | Address          | CITIZEN | → 200 {governorate, district, street} (reverse geocoding, 2 s timeout, 1 retry)                                                                                    | 503 GEOCODING_UNAVAILABLE → app shows manual fields                                                | FR-01                  |
| PUT /me/address                                         | Address          | CITIZEN | {home: {lat, lng}, governorate, district, street, building, floor, apartment} → 200 {address}                                                                      | 422 VALIDATION_FAILED                                                                              | FR-01                  |
| POST /auth/login                                        | Session          | public  | {phone_number, password} → 200 {access_token, refresh_token, expires_in: 900, user}                                                                                | 401 INVALID_CREDENTIALS, 403 ACCOUNT_DISABLED                                                      | n/a                    |
| POST /auth/refresh                                      | Session          | public  | {refresh_token} → 200 {access_token, refresh_token}; old refresh token revoked                                                                                     | 401 TOKEN_REVOKED (reusing an old token revokes all the user's refresh tokens)                     | n/a                    |
| POST /auth/logout                                       | Session          | any     | {refresh_token} → 204                                                                                                                                              | n/a                                                                                                | n/a                    |
| POST /auth/password-reset                               | Session          | public  | {otp_id, code, new_password} → 204; all refresh tokens revoked                                                                                                     | 422 OTP_INVALID, 410 OTP_EXPIRED                                                                   | n/a                    |
| GET /.well-known/jwks.json                              | Session          | public  | → 200 JWKS: current + previous public key (kid)                                                                                                                    | n/a                                                                                                | ADR-008                |
| GET /me                                                 | Profile          | any     | → 200 {id, full_name, role, kyc_status, address}                                                                                                                   | n/a                                                                                                | n/a                    |
| PUT /me/devices                                         | Profile          | any     | {fcm_token, platform: ANDROID\|IOS} → 204 (upsert)                                                                                                                 | n/a                                                                                                | FR-11 (push)           |
| DELETE /me/devices/{fcm_token}                          | Profile          | any     | → 204                                                                                                                                                              | n/a                                                                                                | n/a                    |
| GET /staff?role= · POST /staff · PATCH /staff/{user_id} | Profile          | MANAGER | Create {full_name, phone_number, role: WORKER\|DISPATCHER\|MANAGER} → 201; update {role?, is_active?} → 200                                                        | 409 PHONE_ALREADY_REGISTERED                                                                       | FR-08 to FR-14 (roles) |

- Other services fetch /.well-known/jwks.json once at start-up and cache it: the only service-to-service REST call in CityPulse, and no user request waits on it.
- If Identity is down, the cached key keeps verifying tokens.

## **4.3 Civic Workflow Service API (/api/civic)**

**Table 4.4: Civic endpoints**

| Method & path                                                                 | Tag (controller)  | Roles                                 | Request → success response                                                                                                                                                                                                                                      | Main errors                                                                                                                       | FR                |
| :---------------------------------------------------------------------------- | :---------------- | :------------------------------------ | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------- | :---------------- |
| GET /categories                                                               | Admin & Analytics | any                                   | → 200 [{id, code, name, department_id, sla_hours}] (Redis cache, 60 s)                                                                                                                                                                                          | n/a                                                                                                                               | FR-03             |
| POST /media/upload-urls                                                       | Media             | CITIZEN, WORKER                       | {media_type: INITIAL\|DISPUTE\|COMPLETION, count: 1 to 3, ticket_id?} → 200 {items: [{key, url, method: "PUT", headers, max_bytes: 1048576, expires_at}]}; ticket_id required for DISPUTE + COMPLETION; COMPLETION only for the crew with the active work order | 403 NOT_TICKET_REPORTER, 403 NOT_ASSIGNED_CREW, 422 VALIDATION_FAILED                                                             | FR-04, 10, 12     |
| GET /tickets/nearby?lat&lng&category_id                                       | Intake            | CITIZEN                               | → 200 {match: null} or {match: {ticket_id, status, distance_m, upvote_count, photo_url}} (closest open ticket ≤ 30 m)                                                                                                                                           | 403 KYC_REQUIRED                                                                                                                  | FR-05             |
| POST /tickets                                                                 | Intake            | CITIZEN (VERIFIED)                    | Header Idempotency-Key. Report: {category_id, location, landmark_text?, media_keys: [1 to 3]}. Upvote: {upvote_ticket_id, location, media_keys: [0 to 3]}. → 202 {receipt_id, status: QUEUED, poll: "/api/civic/receipts/{id}"}                                 | 403 KYC_REQUIRED, 403 MEDIA_KEY_NOT_OWNED, 422 VALIDATION_FAILED, 422 IDEMPOTENCY_KEY_REUSED, 503 INTAKE_UNAVAILABLE (Redis down) | FR-03, 05; ASR-05 |
| GET /receipts/{receipt_id}                                                    | Intake            | CITIZEN (owner)                       | → 200 {status: QUEUED\|ACCEPTED\|MERGED\|FAILED, ticket_id?, failure_code?}                                                                                                                                                                                     | 404 RECEIPT_NOT_FOUND (older than 24 h)                                                                                           | ASR-05            |
| GET /tickets/mine · GET /tickets/{id}                                         | Intake            | CITIZEN; staff                        | Ticket + status history + photos (presigned GET, 15 min); citizens see only tickets they reported or upvoted                                                                                                                                                    | 404 TICKET_NOT_FOUND                                                                                                              | FR-11             |
| GET /tickets?status&zone_id&category_id&bbox                                  | Workflow          | DISPATCHER, MANAGER                   | → 200 {items, next_cursor} (triage queue, civic map)                                                                                                                                                                                                            | n/a                                                                                                                               | FR-09             |
| POST /tickets/{id}/triage                                                     | Workflow          | DISPATCHER, MANAGER                   | {severity: LOW\|MEDIUM\|HIGH, note?} → 200 {ticket} (SUBMITTED → TRIAGED)                                                                                                                                                                                       | 409 TICKET_INVALID_TRANSITION                                                                                                     | FR-09             |
| POST /tickets/{id}/reject                                                     | Workflow          | DISPATCHER, MANAGER                   | {reason} → 200 (→ REJECTED)                                                                                                                                                                                                                                     | 409 TICKET_INVALID_TRANSITION                                                                                                     | FR-09             |
| POST /tickets/{id}/assignments                                                | Workflow          | DISPATCHER, MANAGER                   | {crew_id} → 201 {work_order} (→ ASSIGNED)                                                                                                                                                                                                                       | 409 ACTIVE_WORK_ORDER_EXISTS, 422 CREW_INACTIVE                                                                                   | FR-09             |
| GET /work-orders/mine?lat&lng                                                 | Workflow          | WORKER                                | → 200 {items}, sorted by distance                                                                                                                                                                                                                               | n/a                                                                                                                               | FR-09             |
| POST /work-orders/{id}/status                                                 | Workflow          | WORKER (crew member)                  | {action: START_TRAVEL\|START_WORK} → 200 (→ EN_ROUTE, → IN_PROGRESS)                                                                                                                                                                                            | 403 NOT_ASSIGNED_CREW, 409 TICKET_INVALID_TRANSITION                                                                              | FR-09             |
| POST /work-orders/{id}/completion                                             | Workflow          | WORKER (crew member)                  | {media_key, capture_location: {lat, lng, accuracy_m}, captured_at} → 200 (→ RESOLVED); reporter gets a push                                                                                                                                                     | 422 OUTSIDE_GEOFENCE {distance_m}, 422 PHOTO_TOO_OLD (> 10 min), 409 TICKET_INVALID_TRANSITION                                    | FR-10             |
| POST /tickets/{id}/confirmation                                               | Feedback          | CITIZEN (reporter)                    | {speed_rating: 1 to 5, quality_rating: 1 to 5, comment?} → 201 (→ CLOSED_VERIFIED)                                                                                                                                                                              | 403 NOT_TICKET_REPORTER, 409 TICKET_INVALID_TRANSITION                                                                            | FR-11             |
| POST /tickets/{id}/disputes                                                   | Feedback          | CITIZEN (reporter)                    | {reason, media_key} → 201 {dispute} (→ DISPUTED_ESCALATED); managers get a push                                                                                                                                                                                 | 403 NOT_TICKET_REPORTER, 409 DISPUTE_EXISTS                                                                                       | FR-12             |
| GET /disputes?status=OPEN                                                     | Feedback          | MANAGER                               | → 200 {items} with before, after + dispute photos                                                                                                                                                                                                               | n/a                                                                                                                               | FR-12             |
| POST /disputes/{id}/decision                                                  | Feedback          | MANAGER                               | {decision: ACCEPT\|REJECT, reason} → 200 (→ REOPENED or → CLOSED_BY_MANAGER)                                                                                                                                                                                    | 409 DISPUTE_ALREADY_DECIDED                                                                                                       | FR-12             |
| GET/POST/PATCH /departments, /categories, /zones, /crews, /crews/{id}/members | Admin & Analytics | MANAGER (GET /categories open to all) | Config CRUD; zones take a GeoJSON Polygon; no deletes, rows set is_active = false                                                                                                                                                                               | 409 CODE_ALREADY_EXISTS, 422 INVALID_GEOMETRY                                                                                     | QA 5.5; ADR-009   |
| GET /analytics/heatmap?category_id&from&to&bbox                               | Admin & Analytics | MANAGER                               | → 200 GeoJSON FeatureCollection of grid cells with open_count (mv_defect_heatmap)                                                                                                                                                                               | n/a                                                                                                                               | FR-14             |
| GET /analytics/response-times?group_by=crew\|category&from&to                 | Admin & Analytics | MANAGER                               | → 200 {rows: [{group, p50_minutes, p90_minutes, count}]} (mv_response_times)                                                                                                                                                                                    | n/a                                                                                                                               | FR-14             |
| GET /analytics/crew-ratings?from&to                                           | Admin & Analytics | MANAGER                               | → 200 {rows: [{crew_id, avg_speed, avg_quality, count}]}                                                                                                                                                                                                        | n/a                                                                                                                               | FR-14             |

## **4.4 Emergency Realtime Service API (/api/emergency)**

**Table 4.5: Emergency REST endpoints**

| Method & path                                           | Tag (controller) | Roles                    | Request → success response                                                                                                                                                                                                                                                                                 | Main errors                                                                                                                                | FR                          |
| :------------------------------------------------------ | :--------------- | :----------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------- |
| POST /sos                                               | SOS Intake       | CITIZEN (any KYC status) | Header Idempotency-Key. {branch: POLICE\|AMBULANCE\|FIRE\|UNCLASSIFIED, sub_type?, location: {lat, lng, accuracy_m}, client_time} → 201 {emergency_id, status: RECEIVED, priority, track_url: "/ws/emergency/{id}/track"} in < 500 ms. Active alert already exists → 200 with that alert (app re-attaches) | 413 SOS_PAYLOAD_TOO_LARGE (> 10 KB), 422 VALIDATION_FAILED, 503 SOS_UNAVAILABLE → direct-dial screen (122 Police, 123 Ambulance, 180 Fire) | FR-06; QA 5.1; Constraint 5 |
| POST /{id}/audio-url                                    | SOS Intake       | CITIZEN (owner)          | → 200 {key: "sos/{id}/audio.m4a", url, expires_at}                                                                                                                                                                                                                                                         | 409 ALERT_FINAL                                                                                                                            | FR-06 (C-07)                |
| POST /{id}/audio                                        | SOS Intake       | CITIZEN (owner)          | {key} → 204 (emits AUDIO_ATTACHED)                                                                                                                                                                                                                                                                         | 403 NOT_ALERT_OWNER                                                                                                                        | FR-06                       |
| POST /{id}/cancel                                       | Lifecycle        | CITIZEN (owner)          | {reason?} → 200 (→ CANCELLED, only before dispatch)                                                                                                                                                                                                                                                        | 409 EMERGENCY_INVALID_TRANSITION                                                                                                           | FR-06                       |
| GET /mine/active                                        | Lifecycle        | CITIZEN                  | → 200 {alert} or 204                                                                                                                                                                                                                                                                                       | n/a                                                                                                                                        | FR-06                       |
| GET /active                                             | Lifecycle        | DISPATCHER               | → 200 [{alert summary, last position, signal_lost}] from Redis; console calls it on start + every reconnect, then follows the WebSocket feed                                                                                                                                                               | n/a                                                                                                                                        | FR-08                       |
| GET /{id}                                               | Lifecycle        | DISPATCHER, MANAGER      | → 200 {alert, history, calls, audio_url?} (Redis while live, PostgreSQL after)                                                                                                                                                                                                                             | 404 EMERGENCY_NOT_FOUND                                                                                                                    | FR-08                       |
| GET /history?from&to&branch&status                      | Lifecycle        | DISPATCHER, MANAGER      | → 200 {items, next_cursor} (History Reader)                                                                                                                                                                                                                                                                | n/a                                                                                                                                        | FR-08                       |
| POST /{id}/acknowledge                                  | Lifecycle        | DISPATCHER               | {branch?, sub_type?, priority?} → 200 (→ ACKNOWLEDGED; panic SOS classified here)                                                                                                                                                                                                                          | 409 EMERGENCY_INVALID_TRANSITION, 409 ALREADY_HANDLED_BY_OTHER                                                                             | FR-06, 08                   |
| POST /{id}/dispatch · /on-scene · /close · /false-alarm | Lifecycle        | DISPATCHER (handler)     | {note?} (reason required for false alarm) → 200                                                                                                                                                                                                                                                            | 409 EMERGENCY_INVALID_TRANSITION, 403 NOT_HANDLER                                                                                          | FR-08                       |
| POST /{id}/call                                         | Call             | DISPATCHER               | {} → 202 {call_id, status: QUEUED}; Twilio rings the dispatcher's line, then bridges to the citizen; number never reaches the console                                                                                                                                                                      | 409 CALL_IN_PROGRESS, 409 ALERT_FINAL, 502 TELEPHONY_UNAVAILABLE                                                                           | FR-13                       |
| POST /twilio/call-status                                | Call             | Twilio only              | Form-encoded Twilio callback, checked with X-Twilio-Signature → 204 (emits CALL_STATUS)                                                                                                                                                                                                                    | 403 INVALID_SIGNATURE                                                                                                                      | FR-13                       |

## **4.5 WebSocket channels (/ws/emergency)**

- Both WebSocket [8] channels use JSON text frames.
- First frame must be auth (closed if missing after 5 s): browsers can't set an Authorization header on a WebSocket, and a token in the URL would land in Gateway logs with the phone claim.
  **Table 4.6: Live tracking channel WSS /ws/emergency/{id}/track (Mobile App ↔ Live Tracking Handler)**

| Direction    | Frame     | Fields                                                                                                        | Rule                                                                                |
| :----------- | :-------- | :------------------------------------------------------------------------------------------------------------ | :---------------------------------------------------------------------------------- |
| App → server | auth      | {"type":"auth","token":"\<access JWT\>"}                                                                      | Must be the alert's reporter                                                        |
| Server → app | ready     | {"type":"ready","status":"RECEIVED","last_seq":0}                                                             | last_seq lets the app resume after a reconnect                                      |
| App → server | gps       | {"type":"gps","seq":42,"lat":30.0444,"lng":31.2357,"acc":8,"spd":1.4,"hdg":90,"ts":"…Z"}                      | 1 frame every 3 s (~150 bytes); frames < 2 s apart dropped, not rejected            |
| App → server | gps_batch | {"type":"gps_batch","points":[…up to 50 gps objects…]}                                                        | Points buffered while offline; added to the trail; only the newest goes to consoles |
| Server → app | ack       | {"type":"ack","seq":42}                                                                                       | Every 5 points, so the app can drop its buffer                                      |
| Server → app | status    | {"type":"status","status":"DISPATCHED","at":"…Z"}                                                             | Tells the citizen help is coming                                                    |
| Server → app | close     | 4000 alert final; 4401 bad/missing auth; 4403 not the reporter; 4404 unknown alert; 4408 no auth frame in 5 s | App stops tracking on 4000                                                          |

**Table 4.7: Dispatcher feed WSS /ws/emergency/console (Web Console ↔ Dispatcher Feed Hub)**

| Direction        | Frame                     | Fields                                                                                                                    |
| :--------------- | :------------------------ | :------------------------------------------------------------------------------------------------------------------------ |
| Console → server | auth                      | {"type":"auth","token":"…"} (role DISPATCHER or MANAGER)                                                                  |
| Server → console | alert.new                 | {"type":"alert.new","alert":{"id","branch","sub_type","priority","status","location","reporter_kyc_status","created_at"}} |
| Server → console | alert.updated             | {"type":"alert.updated","id","status","branch","priority","handled_by","seq"}                                             |
| Server → console | position                  | {"type":"position","id","lat","lng","acc","ts"}                                                                           |
| Server → console | signal.lost / signal.back | {"type":"signal.lost","id","last_ts"}; Feed Hub checks every 5 s for active alerts whose emergency:pos:{id} key expired   |
| Server → console | call.updated              | {"type":"call.updated","id","call_id","status"}                                                                           |
| Both             | ping / pong               | Every 20 s; 3 missed pongs close the socket; console reconnects with back-off and calls GET /active                       |

- The console applies alert.updated only if seq is higher than the last one seen, so a late frame after a reconnect can't roll an alert back.

## **4.6 Redis Stream messages**

Every stream entry has the same fields:

| Field       | Meaning                                                                 |
| :---------- | :---------------------------------------------------------------------- |
| type        | Message type, e.g., civic.report.submitted                              |
| v           | Schema version (integer); unknown versions go to the dead-letter stream |
| producer    | identity, civic or emergency                                            |
| trace_id    | X-Request-ID of the causing request                                     |
| occurred_at | UTC timestamp                                                           |
| data        | JSON object (below)                                                     |

- The stream entry id is also the event id (source_event_id in the emergency schema).
- At-least-once delivery; consumers XACK only after their DB commit. After 5 failed deliveries → \<stream\>.dlq, and the user-facing result becomes FAILED.
  **Table 4.8: Stream message types**

| Stream            | type                                                                                         | data fields                                                                                                                                                                                                                                                                            | Consumer result                                                                           |
| :---------------- | :------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------- |
| civic.intake      | civic.report.submitted v1                                                                    | receipt_id, reporter_id, category_id, location {lat,lng}, landmark_text?, media_keys[], upvote_ticket_id?, submitted_at                                                                                                                                                                | Ticket created (receipt ACCEPTED) or subscriber added (MERGED); push to reporter          |
| kyc.verify        | kyc.submitted v1                                                                             | kyc_record_id, user_id, keys {id_front, id_back, selfie}, liveness, submitted_at                                                                                                                                                                                                       | kyc_records + users.kyc_status → VERIFIED or REJECTED; push                               |
| notify.outbound   | notify.sms v1                                                                                | to {user_id} or {phone_number} (OTP only), template, params, dedupe_key                                                                                                                                                                                                                | Twilio SMS sent; OTP messages XDEL'd after sending                                        |
| notify.outbound   | notify.push v1                                                                               | user_id, template, params, deep_link, dedupe_key                                                                                                                                                                                                                                       | FCM push to every device token of the user                                                |
| emergency.archive | ALERT_RECEIVED, STATUS_CHANGED, AUDIO_ATTACHED, CALL_REQUESTED, CALL_STATUS, ALERT_CLOSED v1 | emergency_id, seq, snapshot {id, reporter_id, reporter_phone, reporter_kyc_status, branch, sub_type, priority, status, initial_location, audio_key, handled_by, timestamps}, detail (per type: from_status/to_status/actor_id, audio_key, call_id/twilio_call_sid/status/duration_sec) | Parent upsert guarded by last_event_seq, then child row, in 1 transaction (Section 3.6.5) |

- Every snapshot carries reporter_phone and reporter_kyc_status: a later event can arrive before ALERT_RECEIVED and create the parent row, and the seq guard then skips the older event's update, so these fields must come with whichever event is first.
  Example emergency.archive entry:

```text
type        STATUS_CHANGED
v           1
producer    emergency
trace_id    7f3c9a…
occurred_at 2026-11-24T19:30:07Z
data        {"emergency_id":"0b6e…","seq":3,
             "snapshot":{"id":"0b6e…","reporter_id":"9d1a…","reporter_phone":"+2010…",
                         "reporter_kyc_status":"VERIFIED","branch":"AMBULANCE",
                         "sub_type":"HEART_BREATHING","priority":"P1","status":"ACKNOWLEDGED",
                         "initial_location":{"lat":30.0444,"lng":31.2357},
                         "handled_by":"5c2e…","created_at":"2026-11-24T19:30:02Z",
                         "acknowledged_at":"2026-11-24T19:30:07Z"},
             "detail":{"from_status":"RECEIVED","to_status":"ACKNOWLEDGED","actor_id":"5c2e…"}}
```

## **4.7 Error handling**

All REST errors, Nginx's included, use RFC 9457 Problem Details [7] (application/problem+json) plus 3 fields: code, trace_id, retryable.

```json
{
  "type": "/errors/ticket-invalid-transition",
  "title": "Illegal ticket state change",
  "status": 409,
  "code": "TICKET_INVALID_TRANSITION",
  "detail": "Action ASSIGN is not allowed when the ticket is CLOSED_VERIFIED.",
  "instance": "/api/civic/tickets/3f9b…/assignments",
  "trace_id": "7f3c9a…",
  "retryable": false,
  "current_status": "CLOSED_VERIFIED"
}
```

- 422 VALIDATION_FAILED adds errors: [{field, code, message}].
- detail is English, for logs; apps show their own Arabic or English text keyed on code.
- No error ever contains a stack trace, SQL, a token or personal data.
- Status codes follow standard HTTP semantics [6] (Table 4.9).
  **Table 4.9: HTTP status codes and client behaviour**

| Status | Used for                                                                        | Client behaviour                                                                                             |
| :----- | :------------------------------------------------------------------------------ | :----------------------------------------------------------------------------------------------------------- |
| 400    | Malformed JSON, missing header                                                  | Fix request; no retry                                                                                        |
| 401    | Missing, expired or invalid token (WWW-Authenticate: Bearer)                    | Refresh once, retry; refresh fails → log in again                                                            |
| 403    | Wrong role, KYC not verified, not the owner, bad Twilio signature               | Show message; no retry                                                                                       |
| 404    | Unknown id, or one the caller may not see (no existence leak)                   | No retry                                                                                                     |
| 409    | State conflicts + duplicates (\*\_INVALID_TRANSITION, ACTIVE_WORK_ORDER_EXISTS) | Reload resource; user decides                                                                                |
| 410    | Expired OTP                                                                     | Ask for a new code                                                                                           |
| 413    | Body over limit (SOS > 10 KB)                                                   | App bug; SOS app drops optional fields, resends                                                              |
| 422    | Validation, geofence, idempotency-key reuse                                     | Show field errors                                                                                            |
| 429    | Rate limit (Retry-After)                                                        | Wait Retry-After seconds                                                                                     |
| 500    | Unexpected error                                                                | Retry once if idempotent or has an Idempotency-Key                                                           |
| 502    | External system failed (Twilio, Maps)                                           | Show fallback (manual address; dispatcher dials by hand)                                                     |
| 503    | Service dependency down (Retry-After)                                           | Back-off retry, same Idempotency-Key; SOS app shows direct-dial screen at once, keeps retrying in background |
| 504    | Gateway timeout                                                                 | Same as 503                                                                                                  |

**Table 4.10: Error code families**

| Prefix                                                                                       | Service               | Examples                                       |
| :------------------------------------------------------------------------------------------- | :-------------------- | :--------------------------------------------- |
| AUTH*, TOKEN*, INVALID_CREDENTIALS                                                           | Identity / all guards | TOKEN_EXPIRED, TOKEN_REVOKED                   |
| OTP*, KYC*, PHONE\_                                                                          | Identity              | OTP_INVALID, KYC_REQUIRED, KYC_IN_PROGRESS     |
| TICKET*, WORK_ORDER*, DISPUTE*, MEDIA*, OUTSIDE_GEOFENCE                                     | Civic                 | TICKET_INVALID_TRANSITION, MEDIA_KEY_NOT_OWNED |
| SOS*, EMERGENCY*, CALL*, TELEPHONY*                                                          | Emergency             | SOS_UNAVAILABLE, CALL_IN_PROGRESS              |
| VALIDATION_FAILED, IDEMPOTENCY_KEY_REUSED, RATE_LIMITED, INTERNAL_ERROR, SERVICE_UNAVAILABLE | Shared                | n/a                                            |

- Background jobs have no HTTP response; their failures reach the user through the resource the app already watches (Table 4.11).
  **Table 4.11: How background failures reach the user**

| Job               | Failure                                                                 | What the user sees                                                                                                                                   |
| :---------------- | :---------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------- |
| Civic intake      | Invalid category, photo missing in storage, or 5 failed deliveries      | Receipt FAILED + failure_code (MEDIA_MISSING, CATEGORY_INACTIVE, UPVOTE_TARGET_CLOSED, INTAKE_FAILED) + push                                         |
| e-KYC             | Blurry ID, face mismatch, missing upload, ID already verified elsewhere | kyc_status = REJECTED + rejection_code (ID_UNREADABLE, FACE_MISMATCH, LIVENESS_FAILED, UPLOAD_MISSING, DUPLICATE_IDENTITY); app offers a new attempt |
| Notifications     | Twilio or FCM down                                                      | Back-off retry + circuit breaker; OTP screen offers "resend" after 60 s; dead FCM tokens deleted                                                     |
| Emergency archive | PostgreSQL down                                                         | Nothing visible: live alert keeps running from Redis; events wait in the stream until PostgreSQL returns                                             |

- Services never contact storage, so they can't confirm an upload arrived. The worker finds a missing photo or ID scan when reading it (MEDIA_MISSING, UPLOAD_MISSING); a missing panic audio clip shows only as "audio not available" on the console.
- Upvote target closed before the worker ran → normal 30 m check: a report with photos becomes a new ticket or merges into another open one; an upvote without photos fails with UPVOTE_TARGET_CLOSED.

## **4.8 External interfaces**

**Table 4.12: Calls to external systems**

| From                            | To                   | Interface                                                                 | Timeout and failure handling                                                                               |
| :------------------------------ | :------------------- | :------------------------------------------------------------------------ | :--------------------------------------------------------------------------------------------------------- |
| Identity (Geocoding Client)     | Mapbox / Google Maps | HTTPS reverse geocoding                                                   | 2 s timeout, 1 retry, circuit breaker → 503 GEOCODING_UNAVAILABLE, manual entry                            |
| Emergency (Call Controller)     | Twilio Voice         | HTTPS REST (create call); Twilio → POST /api/emergency/twilio/call-status | 5 s timeout, no auto retry (could ring twice) → 502 TELEPHONY_UNAVAILABLE; dispatcher can press Call again |
| Worker (notify.outbound)        | Twilio SMS, FCM      | HTTPS REST                                                                | 5 s timeout, 3 back-off retries, circuit breaker, then dead-letter                                         |
| Mobile App, Web Console         | Map tiles            | HTTPS (client SDK)                                                        | Client caches tiles; GPS + SOS work without tiles                                                          |
| Mobile App, Web Console, Worker | Object storage       | HTTPS, presigned URLs (S3 API)                                            | URL expired (403 from storage) → ask the service for a new URL                                             |

## **4.9 OpenAPI excerpt (civic intake)**

- FastAPI generates the full OpenAPI 3.1 [10] document per service at /api/\<service\>/openapi.json.
- This excerpt shows the two-step civic intake (ADR-003) and the shared problem schema.

```yaml
openapi: 3.1.0
info:
  title: CityPulse Civic Workflow API
  version: 1.0.0
servers:
  - url: https://api.citypulse.local/api/civic
tags:
  - name: Intake
    description: Intake Controller (Table 3.4)
security:
  - bearerAuth: []
paths:
  /tickets/nearby:
    get:
      tags: [Intake]
      summary: Closest open ticket of the same category within 30 m (FR-05)
      parameters:
        - {
            name: lat,
            in: query,
            required: true,
            schema: { type: number, minimum: -90, maximum: 90 },
          }
        - {
            name: lng,
            in: query,
            required: true,
            schema: { type: number, minimum: -180, maximum: 180 },
          }
        - {
            name: category_id,
            in: query,
            required: true,
            schema: { type: integer },
          }
      responses:
        "200":
          description: Match or null
          content:
            application/json:
              schema:
                type: object
                required: [match]
                properties:
                  match:
                    oneOf:
                      - type: "null"
                      - $ref: "#/components/schemas/NearbyMatch"
        "401": { $ref: "#/components/responses/Problem" }
        "403": { $ref: "#/components/responses/Problem" }
  /tickets:
    post:
      tags: [Intake]
      summary: Queue a new report or an upvote (FR-03, FR-05, ASR-05)
      parameters:
        - name: Idempotency-Key
          in: header
          required: true
          schema: { type: string, format: uuid }
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: "#/components/schemas/TicketSubmission" }
      responses:
        "202":
          description: Queued on civic.intake
          content:
            application/json:
              schema: { $ref: "#/components/schemas/Receipt" }
        "403": { $ref: "#/components/responses/Problem" }
        "422": { $ref: "#/components/responses/Problem" }
        "503": { $ref: "#/components/responses/Problem" }
  /receipts/{receipt_id}:
    get:
      tags: [Intake]
      summary: Result of a queued submission
      parameters:
        - {
            name: receipt_id,
            in: path,
            required: true,
            schema: { type: string, format: uuid },
          }
      responses:
        "200":
          description: Current receipt state
          content:
            application/json:
              schema: { $ref: "#/components/schemas/Receipt" }
        "404": { $ref: "#/components/responses/Problem" }
components:
  securitySchemes:
    bearerAuth: { type: http, scheme: bearer, bearerFormat: JWT }
  schemas:
    LatLng:
      type: object
      required: [lat, lng]
      properties:
        lat: { type: number, minimum: -90, maximum: 90 }
        lng: { type: number, minimum: -180, maximum: 180 }
    NearbyMatch:
      type: object
      required: [ticket_id, status, distance_m, upvote_count]
      properties:
        ticket_id: { type: string, format: uuid }
        status: { type: string }
        distance_m: { type: number, maximum: 30 }
        upvote_count: { type: integer }
        photo_url: { type: string, format: uri }
    TicketSubmission:
      type: object
      required: [location, media_keys]
      properties:
        category_id: { type: integer, description: Required for a new report }
        upvote_ticket_id:
          { type: string, format: uuid, description: Set for an upvote }
        location: { $ref: "#/components/schemas/LatLng" }
        landmark_text: { type: string, maxLength: 200 }
        media_keys:
          type: array
          maxItems: 3
          items:
            {
              type: string,
              pattern: "^uploads/[0-9a-f-]{36}/[0-9a-f-]{36}\\.jpg$",
            }
      oneOf:
        - required: [category_id]
        - required: [upvote_ticket_id]
    Receipt:
      type: object
      required: [receipt_id, status]
      properties:
        receipt_id: { type: string, format: uuid }
        status: { type: string, enum: [QUEUED, ACCEPTED, MERGED, FAILED] }
        ticket_id: { type: [string, "null"], format: uuid }
        failure_code: { type: [string, "null"] }
    Problem:
      type: object
      required: [type, title, status, code, trace_id, retryable]
      properties:
        type: { type: string, format: uri-reference }
        title: { type: string }
        status: { type: integer }
        code: { type: string }
        detail: { type: string }
        instance: { type: string }
        trace_id: { type: string }
        retryable: { type: boolean }
        errors:
          type: array
          items:
            type: object
            properties:
              field: { type: string }
              code: { type: string }
              message: { type: string }
  responses:
    Problem:
      description: Error (RFC 9457)
      content:
        application/problem+json:
          schema: { $ref: "#/components/schemas/Problem" }
```



---

# **5. Architecture decision records**

- 9 decisions, all Accepted, each in the course template (Appendix A), based on Nygard's ADR format [4], with the alternatives compared and the consequences accepted.
- Some were refined while writing Sections 3 and 4 (e.g., dead-letter streams in ADR-002); refinements are in the text, and the date field shows when.
- Deciders for every record: Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif).

## **ADR-001: Use a service-based architecture with event-driven paths**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| :---------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Date and deciders       | 23 Nov 2026; refined 25 Nov 2026 (single-VM deployment, Section 3.5). Group 7SE2                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Context                 | Two very different halves. Emergency: receipt < 500 ms, dispatchers < 1 s (ASR-01, QA 5.1). Civic: exact 30 m rule (ASR-02), 300 reports/min (ASR-05, QA 5.2). Identity data isolated (ASR-03, Constraint 1). Civic rules change often, but a civic deploy must never stop SOS. 5 people, ~2 weeks for M3                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| Alternatives considered | **A. Layered monolith.** Pros: simplest; 1 deployment; 1 transaction for everything. Cons: SOS shares a process with OCR, face match, PostGIS, so slow KYC delays alerts; every deploy restarts SOS; PII isolation relies on coding discipline. **B. Microservices** (8–10 + broker). Pros: strong isolation, independent scaling. Cons: tickets, dedup, upvotes split, so the 30 m check needs a distributed transaction or saga; 10 services + pipelines + contract tests too much for 5 people in 2 weeks. **C. Service-based + event-driven paths:** 3 coarse services (Identity & e-KYC, Civic Workflow, Emergency Realtime), 1 worker, 1 Nginx gateway; REST for workflow; events only on the emergency path and for spike buffering |
| Decision                | Option C                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Rationale               | Only option Strong on every ASR the style affects (Section 2.2). Emergency alone on the hot path; all civic data in 1 service, so the 30 m check is 1 transaction; PII in 1 service with its own DB. 3 services split well across 5 people                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Consequences            | Positive: civic redeploy never touches SOS; PII reachable only via Identity; each service tested and deployed alone. Negative: ~10 containers instead of 2; cross-service data only eventually consistent (Section 3.6.8); Redis central to several features (R-02); prototype runs on 1 VM + 1 PostgreSQL server (R-01, R-03). Follow-up: import-linter rules keep layers + boundaries (Section 3.3); Docker Compose on 1 VM (Section 3.5)                                                                                                                                                                                                                                                                                                |

## **ADR-002: Use Redis Streams instead of RabbitMQ for asynchronous intake and background jobs**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| :---------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Date and deciders       | 23 Nov 2026; refined 24 Nov 2026 (dead-letter streams, Section 4.6). Group 7SE2                                                                                                                                                                                                                                                                                                                                                                                        |
| Context                 | 4 kinds of off-request work: civic intake in storms (ASR-05, QA 5.2: 300/min, 0 lost); e-KYC checks, 1 to 5 s CPU each (C-08); SMS + push; archiving emergency events (ADR-006). M1 left the queue as "Redis / RabbitMQ". Redis already needed for live GPS, Pub/Sub, caches                                                                                                                                                                                           |
| Alternatives considered | **A. RabbitMQ.** Pros: mature; built-in dead-letter exchanges + routing. Cons: a 2nd messaging system to run, secure and learn beside Redis. **B. PostgreSQL table as queue** (SELECT … FOR UPDATE SKIP LOCKED). Pros: no new tech; shares transactions with data. Cons: puts the whole spike on the DB the queue should protect. **C. Kafka.** Pros: very durable, replayable logs. Cons: heavy; built for far larger volumes. **D. Redis Streams + consumer groups** |
| Decision                | Option D. 4 streams (civic.intake, kyc.verify, notify.outbound, emergency.archive), 1 consumer group each. XACK only after the DB commit. After 5 failed deliveries → \<stream\>.dlq; user-facing result FAILED                                                                                                                                                                                                                                                        |
| Rationale               | 1 technology for queues, live positions, Pub/Sub, caches. Consumer groups give at-least-once delivery and allow more worker copies later. Peak ~5 messages/s is tiny for Redis                                                                                                                                                                                                                                                                                         |
| Consequences            | Positive: 1 system to run; crashed worker loses nothing (unacked messages redelivered); messages inspectable + replayable. Negative: AOF every second, so a Redis crash can lose ~1 s of writes; no built-in DLQ, so we built .dlq streams; every consumer must be idempotent; civic.intake trimmed to ~100,000 entries (~5.5 h at peak), so a longer worker outage could drop reports (R-08). Follow-up: monitor stream length + pending counts in M3                 |

## **ADR-003: Two-step civic intake with a synchronous nearby check, an asynchronous 202 Accepted and a transactional recheck**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| :---------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Date and deciders       | 23 Nov 2026; refined 24 Nov 2026 (upvotes use the same queue, Section 4.3). Group 7SE2                                                                                                                                                                                                                                                                                                                                                                                                         |
| Context                 | FR-05, ASR-02: no 2 open same-category tickets within 30 m. Citizen should get an upvote offer before submitting a duplicate. In a storm (QA 5.2) the API must not wait on PostgreSQL, and 2 reports of one pothole can arrive at once                                                                                                                                                                                                                                                         |
| Alternatives considered | **A. 1 sync insert with the 30 m check.** Pros: simple; ticket id at once. Cons: PostgreSQL on every spike request; 2 simultaneous reports can both pass without a lock. **B. Queue only, no nearby check.** Pros: fastest request. Cons: no upvote offer; duplicates merged silently. **C. Check in the app only.** Cons: unreliable, 2 phones can check at once. **D. 2 steps:** GET /tickets/nearby on the map → POST /tickets returns 202 + receipt → worker rechecks inside a transaction |
| Decision                | Option D. Worker takes an advisory lock on the point's geohash cell before the 30 m query, then creates the ticket (ACCEPTED) or adds an upvote (MERGED). intake_receipt_id unique. Upvotes use the same queued POST /tickets with upvote_ticket_id                                                                                                                                                                                                                                            |
| Rationale               | Early check → upvote prompt; queue → absorbs spikes (ASR-05); locked recheck → exact 30 m rule (ASR-02)                                                                                                                                                                                                                                                                                                                                                                                        |
| Consequences            | Positive: spikes never hit PostgreSQL directly; rule holds under races; retries safe. Negative: ticket appears 1 to 2 s after the 202, so the app shows "Report received, processing" and polls the receipt; receipts add a Redis key + endpoint; upvote target closed before the worker runs → an upvote without photos fails with UPVOTE_TARGET_CLOSED                                                                                                                                       |

## **ADR-004: Isolate e-KYC personal data in a separate database with AES-256-GCM field encryption**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                                                                          |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Date and deciders       | 23 Nov 2026; refined 24 + 25 Nov 2026 (HMAC blind index; KYC images deleted 30 days after account deletion). Group 7SE2                                                                                                                                                                                                                                                                                                          |
| Context                 | Constraint 1: AES-256 at rest + strict isolation of National ID data from maintenance tickets. QA 5.3: zero leaks. 1 National ID must not verify 2 accounts. Other services only need to know if a user is verified                                                                                                                                                                                                              |
| Alternatives considered | **A. users table in the shared ops DB, encrypted columns.** Pros: simple. Cons: same login could join PII to tickets; 1 leaked credential exposes both. **B. External e-KYC vendor.** Pros: less PII stored. Cons: cost + contracts beyond a course project; outside dependency on every sign-up. **C. Separate identity_db** with its own login, AES-256-GCM on ID number + OCR fields, ID images in a private encrypted bucket |
| Decision                | Option C. Keyed hash of the ID (national_id_hmac), unique over VERIFIED rows, enforces 1 ID per account without decrypting. Encryption + HMAC keys only in the worker's Identity module. Other services see only the JWT kyc_status claim. KYC images deleted 30 days after account deletion                                                                                                                                     |
| Rationale               | DB login enforces isolation, not code discipline. A dump shows only ciphertext; HMAC checks uniqueness while the ID stays encrypted                                                                                                                                                                                                                                                                                              |
| Consequences            | Positive: no other service reads PII; dumps unreadable without the key; duplicate identities rejected. Negative: we manage keys (Docker secrets, no auto rotation yet, R-06); HMAC key can't change without re-hashing every record; no cross-DB joins, so Civic keeps its own crew names (display_name)                                                                                                                         |

## **ADR-005: Upload media directly to storage with presigned URLs and client-side compression**

| Field                   | Content                                                                                                                                                                                                                                                                                                                               |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                              |
| Date and deciders       | 23 Nov 2026; refined 24 Nov 2026 (1 civic upload-URL endpoint; worker detects missing uploads). Group 7SE2                                                                                                                                                                                                                            |
| Context                 | Constraint 3: no image uploads through the API. ASR-04: ~400 KB per photo. QA 5.3: private storage, 15 min links. Citizens upload on 3G/4G                                                                                                                                                                                            |
| Alternatives considered | **A. Multipart upload via the API.** Pros: service sees + validates the file. Cons: breaks Constraint 3; ties up API workers in a storm. **B. Gateway proxy to storage.** Pros: 1 public address. Cons: gateway still carries every byte. **C. Presigned URLs**, signed locally by the owning service, + compression in the app       |
| Decision                | Option C. App compresses each photo to max 1920×1080 at 80% quality (~400 KB), gets 15 min PUT URLs from the owning service, uploads straight to storage, then sends only object keys. Each key contains the uploader's user id, checked against the JWT sub                                                                          |
| Rationale               | API never handles image bytes; signing needs no network call; buckets stay private                                                                                                                                                                                                                                                    |
| Consequences            | Positive: tiny requests; storage scales on its own; links expire. Negative: a service can't confirm an upload arrived without calling storage, so the worker detects missing files (MEDIA_MISSING, UPLOAD_MISSING); Flutter app needs compression code; phones must reach storage directly, so MinIO's port 9000 must be open locally |

## **ADR-006: Use WebSockets with Redis GEO and Pub/Sub for live tracking instead of HTTP polling or Server-Sent Events**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| Date and deciders       | 23 Nov 2026; refined 24 Nov 2026 (trail list; archive-only writes with seq + snapshot; first-frame auth). Group 7SE2                                                                                                                                                                                                                                                                                                                                    |
| Context                 | FR-07: GPS point every 3 s from a moving citizen; FR-08: every console shows it at once. QA 5.1: < 1 s to the dispatcher map. Writing every point to PostgreSQL would put a DB write on the hot path                                                                                                                                                                                                                                                    |
| Alternatives considered | **A. HTTP polling.** Pros: simplest. Cons: consoles only as fresh as their polls; polling every second from every console wastes requests. **B. Server-Sent Events to consoles + HTTP POST from phones.** Pros: simple one-way push. Cons: 2 mechanisms; every GPS point a full HTTP request with headers on 3G. **C. WebSockets both ways**, Redis GEO + TTL keys for positions, Pub/Sub fan-out, durable changes written later by an archive consumer |
| Decision                | Option C. 2 channels, /ws/emergency/{id}/track and /ws/emergency/console, both authenticated by the first frame. Positions → emergency:live, emergency:pos:{id} (15 s TTL), emergency:trail:{id}. Emergency never writes to PostgreSQL; it publishes events with a per-alert seq + snapshot on emergency.archive, and the worker upserts them in order                                                                                                  |
| Rationale               | GPS frame ~150 bytes on an open connection; 1 Redis publish reaches every console; PostgreSQL stays off the hot path                                                                                                                                                                                                                                                                                                                                    |
| Consequences            | Positive: updates in < 1 s; SOS keeps working when PostgreSQL is slow or down. Negative: until the archive commit, Redis holds the only copy of a live alert (R-02); Pub/Sub keeps no messages, so a reconnecting console reloads with GET /active; gateway needs WebSocket upgrade, 60 s idle timeouts, pings; app needs reconnect + buffering (gps_batch)                                                                                             |

## **ADR-007: Use Nginx as the API gateway instead of Kong or Traefik**

| Field                   | Content                                                                                                                                                                                                                                                                                                             |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                            |
| Date and deciders       | 23 Nov 2026; refined 24 + 25 Nov 2026 (rate limits, problem+json errors, no path versioning, serving the Web Console). Group 7SE2                                                                                                                                                                                   |
| Context                 | 1 public entry with TLS, routing to 3 services, WebSocket upgrade, rate + body-size limits (QA 5.2, QA 5.3, Constraint 5). Egyptian carriers put many phones behind 1 IP                                                                                                                                            |
| Alternatives considered | **A. Kong.** Pros: plugins for auth, rate limiting, logging. Cons: own DB or declarative config; heavier than needed. **B. Traefik.** Pros: auto-discovers Docker containers. Cons: less familiar; 4 fixed routes need no discovery. **C. Nginx**                                                                   |
| Decision                | Option C, Nginx 1.30: TLS; routes /api/identity, /api/civic, /api/emergency, /ws/emergency; WebSocket upgrade; Table 4.2 limits (no per-IP limit on /sos); problem+json for its own errors; serves Web Console static files. No version segment in paths; breaking change → new /api/v2/… prefix                    |
| Rationale               | 1 small, well-known component, 1 config file, covers everything                                                                                                                                                                                                                                                     |
| Consequences            | Positive: 1 public entry; only ports 80 + 443 open. Negative: Nginx doesn't verify JWTs, so each service does (ADR-008); route changes need a config reload; 1 gateway on 1 VM is a single point of failure (R-03); with no per-IP limit on /sos, abuse protection relies on the Emergency service's per-user limit |

## **ADR-008: Use stateless JWTs (RS256) verified locally by each service**

| Field                   | Content                                                                                                                                                                                                                                                                                                                                                                             |
| :---------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                                                                                            |
| Date and deciders       | 24 Nov 2026; refined 24 + 25 Nov 2026 (phone claim, token lifetimes, first-frame WebSocket auth, refresh after KYC). Group 7SE2                                                                                                                                                                                                                                                     |
| Context                 | Citizens verify once, then stay signed in (security vs. usability, QA 5.4). Emergency must accept SOS when Identity is down (ASR-01). FR-13: Emergency needs the caller's phone without calling Identity                                                                                                                                                                            |
| Alternatives considered | **A. Server-side sessions in Redis.** Pros: instant logout + revocation. Cons: a session lookup on every request, so SOS depends on the session store. **B. HS256 (shared secret).** Pros: simple. Cons: any service that can verify can also forge. **C. RS256**, signed with Identity's private key, verified with the public key from a cached JWKS                              |
| Decision                | Option C. Claims: sub, role, kyc_status, phone. Access token 15 min. Refresh 30 days, rotated on every use; reusing an old refresh token revokes all the user's tokens. WebSockets authenticate in the first frame, never the URL. App refreshes tokens after a VERIFIED KYC result                                                                                                 |
| Rationale               | Verification needs no network call, so Emergency works alone; only Identity can issue tokens                                                                                                                                                                                                                                                                                        |
| Consequences            | Positive: no session store on the hot path; services stay independent. Negative: access token valid up to 15 min after logout or role change; phone travels in the token, so tokens stay on TLS and out of logs, and reporter_phone is cleared 90 days after close (R-06); kyc_status can be stale until the next refresh; key rotation must publish new + previous key in the JWKS |

## **ADR-009: Store civic departments and categories in data-driven configuration tables**

| Field                   | Content                                                                                                                                                                                                                                                                                                  |
| :---------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Status                  | Accepted                                                                                                                                                                                                                                                                                                 |
| Date and deciders       | 23 Nov 2026; refined 24 Nov 2026 (departments table, 60 s cache). Group 7SE2                                                                                                                                                                                                                             |
| Context                 | QA 5.5: new municipal department in < 2 h, zero downtime. M1 listed 4 categories and missed Parks & Public Property (C-02)                                                                                                                                                                               |
| Alternatives considered | **A. Enum in code.** Pros: type safety. Cons: every change = code change + build + restart; breaks QA 5.5. **B. Config file or env variables.** Pros: no code change. Cons: still a restart; no admin screen. **C. departments + categories tables**, edited via manager endpoints, cached in Redis 60 s |
| Decision                | Option C. 5 seeded categories, each linked to a department with an SLA. Rows never deleted, only set is_active = false                                                                                                                                                                                   |
| Rationale               | A new department = a few inserts in the Web Console, no deployment                                                                                                                                                                                                                                       |
| Consequences            | Positive: QA 5.5 met by design; history stays valid (no deletes). Negative: changes take up to 60 s to reach apps; console needs admin screens + validation; reports + analytics must handle inactive categories                                                                                         |



---

# **6. Requirements traceability**

- Table 6.1 is the matrix the rubric asks for: each QA scenario [1] → the elements, tactics and decisions that address it, plus the M3 test that will measure it.
- Tables 6.2 and 6.3 extend the mapping to the ASRs and every FR, so each requirement traces to a component, an interface and its data.
  **Table 6.1: Quality attribute scenarios mapped to elements, tactics and decisions**

| Scenario                                                    | Architectural elements                                                                                                                                                                   | Tactics (Section 2.5)                                                                                                                               | Decisions              | Where it is shown                        | Milestone 3 test                                                                                                                                                                                                                                                                                                                 |
| :---------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------- | :--------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 5.1 Performance: SOS receipt < 500 ms, map alert < 1 s      | Emergency Realtime Service (SOS Intake Handler, Realtime Gateway, Dispatcher Feed Hub, Live Tracking Handler); Realtime Store; gateway /sos route, no per-IP limit; Web Console live map | Separate entities (own process); in-memory hot store; publish-subscribe; manage sampling rate (3 s); prioritize events (P1 panic); idempotency keys | ADR-001, 006, 008      | Figure 8; Tables 3.7, 4.5, 4.6, 4.7      | k6 load test on POST /sos reporting p95 receipt time + a WebSocket client timing alert.new arrival                                                                                                                                                                                                                               |
| 5.2 Availability: 300 reports/min, 0 lost, 99.9% API uptime | Intake Controller; Event Publisher; civic.intake stream + consumer; Operations DB; dead-letter streams                                                                                   | Queue load leveling; idempotency keys; at-least-once redelivery; retry + circuit breaker; ping/echo + restart policy                                | ADR-002, 003, 005      | Figure 9; Tables 3.8, 3.12               | k6 spike at 300 reports/min; worker killed mid-run (fault injection); every receipt must still end ACCEPTED or MERGED                                                                                                                                                                                                            |
| 5.3 Security: zero leaks, unauthorized access refused       | Identity service + identity_db (own login); kyc-private bucket; worker Identity module (encryption + HMAC keys); every Auth Guard; gateway with only 80 + 443 open                       | Encrypt data; limit access; authenticate + authorize actors; separate entities; limit exposure                                                      | ADR-004, 005, 007, 008 | Figures 7, 10, 12; Tables 3.6, 3.9, 3.15 | No/bad token → 401; wrong role → 403; direct bucket access → 403 from storage; DB dump shows only ciphertext. M1 measure "all unauthenticated requests return 403 Forbidden" read as "every unauthorized request is refused"; we keep standard HTTP codes [6]: 401 missing/invalid token, 403 wrong role or direct bucket access |
| 5.4 Usability: ≥ 85% finish sign-up first try in < 3 min    | Mobile App onboarding (guided ID overlay, liveness selfie); Onboarding Controller; kyc.verify background job; Geocoding Client + manual fallback                                         | Maintain task model; background processing; graceful degradation (manual address)                                                                   | ADR-002, 004, 008      | Figure 10                                | Timed sign-up sessions with test users + first-try OCR and face-match success rate from worker logs                                                                                                                                                                                                                              |
| 5.5 Modifiability: new department < 2 h, zero downtime      | departments + categories tables; Admin & Analytics Controller; Event Publisher (60 s cache); Web Console config screens                                                                  | Defer binding (data-driven config)                                                                                                                  | ADR-009                | Tables 3.16, 4.4                         | Timed exercise: add "Park Maintenance" + a category + a crew via the console during a load test; confirm no container restarts                                                                                                                                                                                                   |

**Table 6.2: ASRs mapped to scenarios, elements and decisions**

| ASR                                             | Scenario               | Main elements                                                                                                    | Decisions         | Views                     |
| :---------------------------------------------- | :--------------------- | :--------------------------------------------------------------------------------------------------------------- | :---------------- | :------------------------ |
| ASR-01 Sub-second SOS ingestion + live tracking | 5.1                    | Emergency Realtime Service, Realtime Store, dispatcher WebSocket feed                                            | ADR-001, 006, 008 | Figures 4, 6, 8, 12       |
| ASR-02 Duplicate detection within 30 m          | 5.2 (consistency side) | Geo Rules, civic.intake consumer, tickets (GiST index), advisory lock                                            | ADR-003           | Figures 5, 9; Table 3.16  |
| ASR-03 One-time e-KYC                           | 5.3, 5.4               | Identity service, identity_db, kyc-private bucket, kyc.verify consumer                                           | ADR-004, 008      | Figures 7, 10; Table 3.15 |
| ASR-04 Compression + direct upload              | 5.2                    | Mobile App compression, Media Controller, Onboarding Controller, SOS Intake Handler (audio URL), storage buckets | ADR-005           | Figures 9, 10, 11         |
| ASR-05 Spike-tolerant civic intake              | 5.2                    | Intake Controller, Event Publisher, civic.intake stream, Background Worker                                       | ADR-002, 003      | Figure 9; Table 3.8       |

**Table 6.3: Functional requirements mapped to components, interfaces and data**

| FR    | Requirement                         | Service and components                                                                         | Main endpoints or channels                                                           | Data                                                   | Figure           |
| :---- | :---------------------------------- | :--------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------- | :----------------------------------------------------- | :--------------- |
| FR-01 | Sign-up + home address pin          | Identity: Onboarding, Address, Geocoding Client, Token Issuer                                  | POST /otp/request, POST /signup, GET /address/lookup, PUT /me/address                | users, otp_attempts                                    | 10               |
| FR-02 | One-time e-KYC                      | Identity: Onboarding, Job Publisher; worker kyc.verify                                         | POST /kyc/upload-urls, POST /kyc, GET /kyc/status                                    | kyc_records, kyc-private                               | 10               |
| FR-03 | Civic reporting, 5 categories       | Civic: Intake, Event Publisher; worker civic.intake                                            | GET /categories, POST /tickets                                                       | tickets, categories                                    | 9                |
| FR-04 | Client-side image compression       | Mobile App; Civic Media Controller                                                             | POST /media/upload-urls                                                              | ticket_media, Media Bucket                             | 9                |
| FR-05 | 30 m duplicate detection + upvoting | Civic: Intake, Geo Rules; worker civic.intake                                                  | GET /tickets/nearby, POST /tickets with upvote_ticket_id                             | tickets, ticket_subscribers                            | 9                |
| FR-06 | SOS by category + panic fallback    | Emergency: SOS Intake Handler, Lifecycle Controller, Emergency State Machine, Realtime Gateway | POST /sos, POST /{id}/audio-url, POST /{id}/cancel                                   | emergency:alert:{id}, emergencies                      | 8                |
| FR-07 | Live GPS every 3 s                  | Emergency: Live Tracking Handler, Realtime Gateway                                             | WSS /ws/emergency/{id}/track                                                         | emergency:live, emergency:trail:{id}, emergency_tracks | 8                |
| FR-08 | Dispatcher live map                 | Emergency: Dispatcher Feed Hub, Lifecycle Controller, History Reader; Web Console              | WSS /ws/emergency/console, GET /active, lifecycle actions                            | emergency:dispatch, emergency_status_history           | 8                |
| FR-09 | Work order assignment               | Civic: Workflow Controller, Ticket State Machine                                               | POST /tickets/{id}/assignments, GET /work-orders/mine, POST /work-orders/{id}/status | work_orders, ticket_status_history                     | 11               |
| FR-10 | Proof-of-fix photo within 50 m      | Civic: Workflow Controller, Media Controller, Geo Rules                                        | POST /work-orders/{id}/completion                                                    | ticket_media (COMPLETION)                              | 11               |
| FR-11 | Confirmation + 2-axis rating        | Civic: Feedback Controller; worker notify.outbound                                             | POST /tickets/{id}/confirmation                                                      | ratings                                                | 11               |
| FR-12 | Dispute escalation with photo       | Civic: Feedback Controller, Media Controller                                                   | POST /tickets/{id}/disputes, POST /disputes/{id}/decision                            | disputes, ticket_media (DISPUTE)                       | 11               |
| FR-13 | Direct call trigger                 | Emergency: Call Controller; Twilio Voice                                                       | POST /{id}/call, POST /twilio/call-status                                            | emergency_calls                                        | 8                |
| FR-14 | Manager analytics + heatmaps        | Civic: Admin & Analytics Controller; worker refresh timer                                      | GET /analytics/heatmap, GET /analytics/response-times, GET /analytics/crew-ratings   | mv_defect_heatmap, mv_response_times, ratings          | None (Table 4.4) |

# **7. Risks and open issues**

- Likelihood and impact rated High, Medium or Low.
- Each risk has a mitigation; several name the M3 checkpoint where we verify it.
  **Table 7.1: Risks**

| ID   | Risk                                                                                         | Likelihood | Impact | Affects                   | Mitigation                                                                                                                                                                                                                       |
| :--- | :------------------------------------------------------------------------------------------- | :--------- | :----- | :------------------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R-01 | 1 PostgreSQL server holds both DBs; if it fails, civic work, alert history and sign-up stop  | Low        | High   | QA 5.2, ADR-001           | Data on a volume; health check + auto-restart; nightly pg_dump kept 7 days. SOS keeps working (Emergency writes only to Redis). Managed DB or replica: option for M4 evolution scenario                                          |
| R-02 | Redis holds the only copy of a live alert until the archive commit, plus every queue         | Low        | High   | QA 5.1, 5.2; ADR-002, 006 | AOF every second on a volume; auto-restart; unacked messages redelivered. Redis down → POST /sos returns 503 and the app shows direct-dial at once (122 Police, 123 Ambulance, 180 Fire). Replication or Sentinel: option for M4 |
| R-03 | 1 VM + 1 gateway = single point of failure for the demo                                      | Low        | High   | All scenarios             | Restart policies; tested one-command redeploy from the repo; local environment as demo fallback                                                                                                                                  |
| R-04 | dlib, face_recognition or OpenCV may not ship Python 3.15 builds yet                         | Medium     | Medium | FR-02                     | Pin identity + worker images to python:3.14-slim if the build fails; record a superseding ADR                                                                                                                                    |
| R-05 | Flutter 3.50 deprecates its built-in Material library                                        | Medium     | Low    | Mobile App                | Use the separate Material package from the start (per Flutter migration guide)                                                                                                                                                   |
| R-06 | Phone number travels in the JWT; encryption keys in Docker secrets with no auto rotation     | Medium     | Medium | QA 5.3; ADR-004, 008      | TLS everywhere; 15 min access tokens; tokens + phones never logged; reporter_phone cleared after 90 days; keys root-only, only in containers that need them; manual key-rotation procedure written in M3                         |
| R-07 | Arabic OCR on Egyptian National IDs may fail more often than the 85% first-try target allows | Medium     | High   | QA 5.4, FR-02             | Tesseract + Arabic data; guided overlay rejects glare + tilt before upload; manager reviews rejected attempts via 15 min link; first-try success measured in M3, thresholds tuned                                                |
| R-08 | Worker outage > ~5.5 h at peak could let civic.intake trimming drop unprocessed reports      | Low        | High   | QA 5.2, ADR-002           | Health checks + restart; alert on stream length + pending count; larger MAXLEN if needed (memory cheap at our volume)                                                                                                            |
| R-09 | Mobile networks share 1 IP across many users, so per-IP limits could block real users        | Medium     | Medium | QA 5.1, ADR-007           | No per-IP limit on /sos; per-user limits in services; generous limits elsewhere; watch 429 counts during the demo                                                                                                                |
| R-10 | Twilio trial reaches only verified numbers; SMS + voice cost money                           | High       | Low    | FR-01, FR-13              | All team phones verified in Twilio; OTP also logged locally; short demo calls                                                                                                                                                    |
| R-11 | Field worker could fake the completion photo GPS with a mock-location app                    | Medium     | Medium | FR-10                     | In-app camera only; photo < 10 min old; Android app rejects mock locations when the system reports them; citizen dispute catches fake fixes                                                                                      |
| R-12 | Building all 14 FRs with 5 people in ~2 weeks                                                | High       | High   | M3 delivery               | 1 service per member (Section 2.3); Section 4 endpoint tables as contracts for parallel work; Claude Code works from CLAUDE.md + import-linter rules; QA tests prepared early                                                    |

**Table 7.2: Assumptions**

| ID   | Assumption                                                                                        | If it turns out to be false                                                            |
| :--- | :------------------------------------------------------------------------------------------------ | :------------------------------------------------------------------------------------- |
| A-01 | No official National ID API is open to a student project, so OCR + face match is our verification | If one appears, the kyc.verify consumer can call it with no change to other components |
| A-02 | Citizens + crews use smartphones with GPS, camera, ≥ 3G                                           | Direct-dial screen still works without data; civic reporting needs data                |
| A-03 | Dispatchers + managers use a desktop browser                                                      | Console would need a responsive tablet layout                                          |
| A-04 | Supabase Storage free tier is enough for the demo                                                 | Switch to MinIO on the VM (config change only)                                         |
| A-05 | M1 numbers (300 reports/min, < 500 ms, < 1 s) are the prototype targets                           | Re-run M3 tests with the new numbers; scale by adding worker copies                    |

**Table 7.3: Open issues**

| ID   | Question                                                                         | Plan                                                                               |
| :--- | :------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------- |
| O-01 | Which cloud provider hosts the demo VM? (current candidate: Azure for Students)  | Decide before the M3 deployment; any provider with a 4 vCPU, 8 GB Linux VM works   |
| O-02 | How many concurrent alerts + consoles for the QA 5.1 load test? (M1 doesn't say) | Fix in the M3 test plan (e.g., 50 active alerts, 10 consoles); report with results |
| O-03 | Can Twilio Voice reliably call Egyptian mobiles from a trial account?            | Test in M3 week 1; if not, the FR-13 demo uses only the team's verified numbers    |



---

