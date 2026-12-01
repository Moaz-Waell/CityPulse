# ADR-012 — Zero-card providers for OTP SMS, map tiles and reverse geocoding

> **Repo path:** `docs/adr/ADR-012-zero-card-sms-maps-geocoding.md` · Template: SAD Appendix A (Nygard format)
> Working text. It will be humanized when it is copied into the M3 PDF "Design changes" section.

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 1 Dec 2026 |
| **Deciders** | Group 7SE2 (Moaz Wael, Shahd Osama, Youstina Mamdouh, Zeyad Mohamed, David Atif) |
| **Refines** | SAD Table 4.12 (external services), D8-x externals, D-M3-5 (Mapbox) · FR-01 (OTP), FR-02 (address pin), FR-05/FR-14 (maps, heatmap) |

## Context
The SAD names Twilio SMS for OTP codes and Mapbox for map tiles and reverse geocoding. In H-02 both asked for a payment card, and Twilio's trial does not deliver reliably to Egyptian numbers. Firebase Phone Auth is not an option either: SMS verification is billed per message and needs the paid Blaze plan. Team rule for M3: **every external service must be free with no payment card**. All three integrations already sit behind adapter ports and provider switches (`SMS_PROVIDER`, `GEOCODER_PROVIDER`), so swapping vendors must not change any service boundary.

## Alternatives considered
**OTP SMS**
| Option | Pros | Cons |
|---|---|---|
| Twilio / Vonage / Infobip trials | Real SMS API | Card or company verification; Egyptian sender-ID filtering |
| Firebase Phone Auth | Google-run | Paid Blaze plan only; would move OTP ownership out of Identity (architecture change) |
| **Android SMS gateway app on one team phone — open-source "SMS Gateway for Android" (capcom6), REST API (chosen)** | Free, open source, no card; sends from a real Egyptian SIM, so no sender-ID filtering; same adapter port | Uses that SIM's SMS allowance (normally inside a mobile bundle); the phone must be on and reachable |
| Console only (`SMS_PROVIDER=console`) | Zero setup | No real SMS in the demo |

**Map tiles**
| Option | Pros | Cons |
|---|---|---|
| Mapbox / Google Maps | Polished | Card required |
| OSM's own tile server | Free | Its usage policy discourages app use; raster only |
| **OpenFreeMap vector tiles + MapLibre renderers (chosen)** | No key, no registration, no request limits; OpenStreetMap data; MapLibre is the open-source fork of Mapbox GL, so the planned web code barely changes | Donation-funded public service, no SLA |

**Reverse geocoding**
| Option | Pros | Cons |
|---|---|---|
| Mapbox Geocoding | Good Arabic output | Card required |
| Self-hosted Nominatim | No limits | Heavy import, too slow to set up for M3 |
| **Public Nominatim (OSM Foundation) with our own cache + 1 req/s throttle (chosen)** | Free, no key, OSM data | Max 1 request/second for the whole app; needs an identifying User-Agent and attribution |

## Decision
1. **SMS:** new adapter `worker/identity/sms/android_gateway.py` implementing the existing `SmsSender` port. It calls the SMS Gateway for Android REST API (cloud mode through the project's public relay, or local mode on the same Wi-Fi) with Basic auth. `SMS_PROVIDER = console | android_gateway` (default `console`). Retry + circuit breaker as before. The `twilio` SMS adapter is removed.
2. **Tiles:** style URL `MAP_STYLE_URL` (default `https://tiles.openfreemap.org/styles/liberty`). Web: `maplibre-gl` through `react-map-gl/maplibre` (heatmap layer supported). Mobile: a MapLibre Flutter package (`maplibre_gl`, or `maplibre` if P0-05 finds better Flutter 3.50 support). No token anywhere.
3. **Reverse geocoding:** identity adapter `nominatim_geocoder.py` → `https://nominatim.openstreetmap.org/reverse` with `User-Agent: CityPulse-7SE2/<version> (<team contact email>)`, `accept-language=ar,en`; results cached in Redis for 7 days keyed by coordinates rounded to 4 decimals (~11 m); a global token bucket of 1 request/second; 2 s timeout, 1 retry, circuit breaker; on failure the user types the address manually (already in the FR-02 flow). `GEOCODER_PROVIDER = fake | nominatim` (CI and tests use `fake`).
4. Both clients show "© OpenStreetMap contributors" (OpenFreeMap styles include it).

## Rationale
All three choices are free and card-less, keep the same ports and boundaries, and remove the two blockers that stopped H-02. They improve real OTP delivery in Egypt (local SIM) compared with the trial plan in ADR-010.

## Consequences
- **Positive:** no secrets for maps at all; real SMS in the demo; same code in dev, CI and demo with provider switches.
- **Negative:** live SMS depends on one physical phone; Nominatim's 1 req/s limit is lower than Mapbox — fine for a prototype because of the cache, and QA load tests use `GEOCODER_PROVIDER=fake`.
- **Risks:** public services can be slow or down → breakers, `fake`/`console` fallbacks, and manual address entry. Recorded as R-M3-6.
- **Follow-up / ripple:** CLAUDE.md §0, §2, §6, §7, §9; `architecture.md` §5 externals + §3.B FR-01/FR-02 notes + §6 ADR register; C4 L1 "Maps & Geocoding" and "Notification Gateway" stay as roles (vendors change only), C4 L2/Deployment external labels updated in P7-05; secrets inventory (Mapbox and Twilio entries removed).
