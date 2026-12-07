# ADR-014 — National ID number read by a dedicated digit recognizer, not Tesseract

> **Repo path:** `docs/adr/ADR-014-national-id-digit-recognizer.md` · Template: SAD Appendix A (Nygard format)
> Working text. It will be humanized when it is copied into the M3 PDF "Design changes" section.

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 4 Dec 2026 |
| **Deciders** | Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif) |
| **Refines** | SAD §3.4.3 (e-KYC sequence, step "runs OCR"), §3.2 Table 3.2 (worker CV stack), Risk R-07, ADR-004 (the HMAC input) · **Evidence:** P0-03 spike (`backend/packages/worker/spike/RESULTS.md`, `docs/m3/reports/P0-03_REPORT.md`) |

## Context
FR-02 needs the 14-digit National ID number from the ID card. The `kyc.verify` consumer uses it twice: it builds `national_id_hmac` (one National ID → one VERIFIED account, ADR-004 / D4-5) and it stores the number encrypted (AES-256-GCM). The SAD planned Tesseract with Arabic data for all OCR (R-07 already rated Arabic OCR a Medium/High risk for QA 5.4: ≥ 85 % finish sign-up first try in < 3 min).

The P0-03 spike tested this on 6 synthetic cards (3 front + 3 back; clean, rotated + blur, rotated + noise) on Python 3.15 and 3.14:
- Card detection, deskew and cutting the number into 14 single-digit glyphs worked on **6/6** cards.
- Tesseract `ara` (fast, standard and best models; every preprocessing, scale, binarisation and per-glyph page mode tried) read **0/6** numbers. Egyptian IDs print the number in **Arabic-Indic digits** (٠١٢٣٤٥٦٧٨٩), which the public `ara` models do not recognise reliably.
- Name OCR with Tesseract worked partly (mean 0.43 similarity); face match worked (same person ≤ 0.538, different ≥ 0.762, threshold 0.6).

The number is the only OCR field the verification decision depends on, so it needs a reader that works. The constraints still hold: no paid service, no payment card, no PII leaving our containers, CPU only, Python 3.15 worker image.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| A. Keep Tesseract `ara` for the number | Already in the image | Read 0/6 in the spike; FR-02 and QA 5.4 fail |
| B. Fine-tune a custom Tesseract model (tesstrain) | Same engine for all fields | Hours of training setup and fonts; LSTM training is heavy; no time in a 9-day schedule |
| C. EasyOCR / PaddleOCR (deep-learning OCR with Arabic models) | Reads Arabic-Indic digits out of the box | Pulls PyTorch / PaddlePaddle (hundreds of MB to GB); no confirmed wheels for Python 3.15; slower on CPU; much bigger worker image |
| D. Cloud OCR (Google Vision, Azure AI Vision) | High accuracy | Needs a card; National ID images would leave our system (breaks ADR-004 / Constraint 1) |
| E. On-device ML Kit text recognition in the app | No server work | ML Kit has no Arabic script model; a client-side result can be faked, so the server must re-check anyway |
| F. Citizen types the number; OCR only confirms it | Simple input | Adds a new PII field to `POST /kyc` and the `kyc.verify` stream; changes the SAD contract; weaker against stolen cards |
| **G. Keep the working OpenCV pipeline, and classify each of the 14 cut-out glyphs with a small 10-class Arabic-Indic digit classifier (chosen)** | Reuses the part that already works (6/6 segmentation); tiny, fast, CPU-only, no new heavy dependency (OpenCV `cv2.ml` is already in the image); fully local | We must build and test the classifier ourselves; accuracy on real, worn cards is unproven until tested |

## Decision
1. **Number pipeline (worker `kyc.verify`, Identity module):** card detection → deskew → crop the number box (front and back) → cut into 14 glyphs (all from the P0-03 spike) → classify each glyph with a **10-class Arabic-Indic digit classifier** built on OpenCV `cv2.ml` (k-NN or SVM on normalised glyph images / HOG features).
2. **Training data:** glyphs rendered from several Arabic fonts **other than** the font used for the spike's test cards, with augmentation (rotation ±5°, blur, noise, stroke thickness, contrast). Training is deterministic (fixed seed) and runs inside the worker image build, so no model file is committed and the image stays reproducible. Consented real samples may be added later; none are needed for M3.
3. **Acceptance rules for one number:** every glyph's confidence ≥ a tuned threshold; exactly 14 digits; structure check (century digit `2` or `3`; digits 2–7 form a real date of birth; governorate code in the known list); when both sides are read they must match. Any failure → `kyc_status = REJECTED` with the existing code **`ID_UNREADABLE`**, and the app offers a new attempt (SAD Table 4.11). No new status or error code.
4. **Normalisation:** the number is converted to ASCII digits `0–9` before the HMAC and the encryption, so the same person always gives the same `national_id_hmac`.
5. **Tesseract stays only for the text fields** (name, address) on a best-effort basis. These fields are stored encrypted as `ocr_fields_encrypted`. A weak text read **does not** reject the attempt; the manager can still review a rejected attempt through the 15-minute link (R-07 mitigation, unchanged).
6. **Face match unchanged:** `face_recognition`, distance threshold 0.6 (score ≥ 0.400) for M3; distances (never images) logged on test sign-ups to re-tune in P2-02.
7. **Packaging:** the classifier lives in `worker.identity` (e.g., `worker/identity/kyc/digits.py`), uses only packages from the `cv` extra, and imports `cv2` lazily so CI without the `cv` extra still imports the module. The spike's synthetic cards (`infra/seed/sample-images/`) become the regression test: **6/6 numbers exact** is the P2-02 acceptance bar.

## Rationale
The spike showed the hard parts (finding the card and splitting the number) already work; only the per-digit reading fails. Ten printed digit shapes in a fixed card layout is a small, closed problem that a classic classifier solves well, without adding a deep-learning runtime to a Python 3.15 image. It keeps all PII inside our worker and changes no interface, table, status or code from the SAD.

## Consequences
- **Positive:** FR-02 can extract the number; QA 5.4 first-try rate is no longer blocked by the OCR engine; no new container, service or dependency; worker image size roughly unchanged.
- **Negative:** one more component to build and test in P2-02; accuracy on real worn or reflective cards is unknown until measured.
- **Risks:** R-07 stays open but changes shape: from "engine cannot read the digits" to "classifier accuracy on real cards". Mitigations: guided capture overlay (glare/tilt check before upload), strict structure check so a wrong read is rejected rather than stored, retake flow, manager review of rejected attempts, and measuring the first-try rate in P7-03 (QA 5.4).
- **Follow-up / ripple:** `architecture.md` §2.2 rows 4 + 7, §3.D, §6 (register), §9 (R-07); `CLAUDE.md` §2 (CV note) and §4.2/§8 (lazy `cv2` import rule); tracker P2-02 scope, blocker #2, design-change log; M3 report "Design changes" (this ADR). No change to SAD tables, endpoints, data model or diagrams (the classifier is inside the existing `kyc.verify` consumer).

## Amendment 1 — 2026-12-07 (P2-02 as built, Gate G3)
- **What changed:** Decision 1 named OpenCV `cv2.ml` (k-NN or SVM). The pinned OpenCV 5.1 main wheel ships neither `cv2.ml` nor `HOGDescriptor`, so the classifier is a **k-NN written on OpenCV core + numpy**. Each glyph's feature vector = HOG features + the normalised glyph pixels + three size ratios, projected with PCA (HOG alone misread ٣ / ٢ on a held-out font).
- **Training (Decision 2, unchanged in spirit):** 18 fonts (Amiri, Lateef, Scheherazade, DejaVu Sans, FreeSerif, Noto Sans/Kufi Arabic regular + bold, `ae_AlArabiya`, `ae_Arab`, `ae_Furat`, `ae_Salem`); Noto Naskh held out. 822 numbers / 11,508 glyphs, seed `20261206`, about 15 s in the image build; model at `/opt/citypulse/models/digits.yml` (override `KYC_DIGIT_MODEL`, `KYC_DIGIT_THRESHOLD`, default 0.85).
- **Measured:** held-out Noto Naskh glyph error 0.0000 at threshold 0.85 (99.5 % of glyphs kept); the 6 synthetic cards read 6/6 (P2-02 acceptance bar met).
- **Also added in P2-02:** selfie-copy guard — face distance ID photo ↔ selfie < `KYC_SELFIE_COPY_DISTANCE` (0.2) → `LIVENESS_FAILED` (architecture §16).
- **Unchanged:** no new dependency, container, status or error code; R-07 (accuracy on real worn cards) stays open and is measured in P7-03.
