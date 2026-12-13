# CityPulse Design System (v1.5 — 2026-12-13: Phase 6 as-built notes; v1.4 — 2026-12-10: Phase 5 as-built rows, Phase 6 analytics/admin components; v1.3 — 2026-12-08: Phase 4 as-built rows, Phase 5 crew/feedback components; v1.2 — 2026-12-07: Phase 4 SOS/call components, overlay layers)

> **Repo path:** `docs/design/DESIGN_SYSTEM.md` · **Tokens (source of truth):** `frontend/design-tokens/design-tokens.json`
> Shared by the **Flutter mobile app** (Citizen + Field Crew) and the **React web console** (Dispatcher + Manager).
> Every colour pair below was checked against WCAG 2.2 AA (≥ 4.5:1 for text) in light **and** dark mode.

---

## 1. Principles (read before building any screen)

1. **Red means emergency. Blue means civic.** Emergency red appears only in the SOS entry points, live emergency alerts, P1 priority, and destructive confirmations. Civic work (reporting, tickets, crews, analytics) is blue. A user should be able to tell "this is an emergency" from colour alone, before reading.
2. **Calm under pressure.** Dispatchers watch the console for hours. No decorative motion, no gradients, no glow. The only animation that loops is the pulse on a *new* (RECEIVED) emergency.
3. **State is never colour-only.** Every status badge = icon + text label + colour. (Colour-blind users and printed screenshots in the PDF both need this.)
4. **Data over decoration.** Real numbers, real addresses, real timestamps. Dense tables on the web console; large touch targets on mobile.
5. **One primary action per screen.** If a screen has two blue filled buttons, one of them is wrong.
6. **Arabic-ready.** Layout must work right-to-left. Use start/end, never left/right, in both Flutter (`EdgeInsetsDirectional`) and CSS (`margin-inline-start`).

### Anti-"AI-generated" rules (enforced in review)
- ❌ No purple/indigo gradients, glassmorphism, neon glows, blurred blobs, or "aurora" backgrounds.
- ❌ No emoji as icons. Use **Phosphor Icons** only (`phosphoricons_flutter` / `@phosphor-icons/react`), *regular* weight, *fill* weight only for the active nav item and status badges.
- ❌ No centred "hero card" layouts, no oversized rounded cards with drop shadows everywhere, no `rounded-3xl`.
- ❌ No generic copy ("Welcome back! 👋", "Unlock the power of…"). Copy is short, specific, and action-first.
- ❌ No default component-library look (unstyled shadcn/Material 3 purple). Every component reads tokens from this file.
- ❌ No Lorem Ipsum or fake round numbers in demos; use the seed data.
- ✅ Hairline borders (1 px `border`) instead of heavy shadows. Shadows only for floating layers (menus, sheets, dialogs).
- ✅ Tabular numerals for every number that updates (timers, counts, KPIs, coordinates).

---

## 2. Colour

### 2.1 Brand scales
| Scale | 50 | 100 | 200 | 300 | 400 | 500 | 600 | 700 | 800 | 900 |
|---|---|---|---|---|---|---|---|---|---|---|
| **Civic Blue** | `#EEF4FB` | `#D5E3F5` | `#A9C6EA` | `#74A2DB` | `#4380C9` | `#2563B0` | **`#1D4F94`** | `#183F76` | `#132F58` | `#0D1F3B` |
| **Emergency Red** | `#FDF0EF` | `#FAD7D4` | — | `#F08C82` | — | `#D92D20` | **`#B42318`** | `#912018` | — | `#55160C` |
| **Ink (neutrals)** | `#F1F3F6` | `#E3E7ED` | `#C9D0DA` | `#A6B0BE` | `#7D8899` | `#5B6677` | `#444E5E` | `#313946` | `#1F2530` | `#12161D` |

Ink also has `0 #FFFFFF`, `25 #F8F9FB`, `950 #0A0D12`. Supporting hues (success green, warning amber, orange, indigo, teal, violet) are in the token file and used **only** through semantic or status tokens.

### 2.2 Semantic tokens (use these in code — never raw hex)
| Token | Light | Dark | Use |
|---|---|---|---|
| `bg` | `#F8F9FB` | `#0B0F15` | App/page background |
| `surface` | `#FFFFFF` | `#121822` | Cards, panels, table rows |
| `surfaceRaised` | `#FFFFFF` | `#18202C` | Menus, sheets, dialogs |
| `surfaceSunken` | `#F1F3F6` | `#0A0D12` | Inputs, map side rails |
| `border` / `borderStrong` | `#E3E7ED` / `#C9D0DA` | `#263041` / `#3A4658` | Dividers / input outlines |
| `text` / `textMuted` | `#12161D` / `#5B6677` | `#E6EAF0` / `#9AA5B5` | Body / secondary text |
| `primary` / `onPrimary` | `#1D4F94` / `#FFFFFF` | `#74A2DB` / `#0A0D12` | Civic primary actions, links, selected state |
| `primarySubtle` | `#EEF4FB` | `#132F58` | Selected rows, info banners |
| `emergency` / `onEmergency` | `#B42318` / `#FFFFFF` | `#D92D20` / `#FFFFFF` | SOS buttons, new alerts, P1 |
| `emergencySubtle` | `#FDF0EF` | `#55160C` | Emergency banners, alert rows |
| `danger` | `#B42318` | `#F08C82` | Inline form errors (**text only**, never filled surfaces outside emergency context) |
| `success` / `warning` / `info` | `#1E7F4F` / `#B54708` / `#1D4F94` | `#75D6A3` / `#FDB022` / `#74A2DB` | Feedback text and icons |
| `focusRing` | `#4380C9` | `#74A2DB` | 2 px focus outline, offset 2 px |

**Contrast (measured):** primary button 8.1:1 · SOS red-600 on white 6.6:1 · muted text 5.8:1 · dark primary button 7.4:1 · dark muted text 7.1:1. All status badges ≥ 4.9:1.

### 2.3 Default modes
| Surface | Default mode | Why |
|---|---|---|
| Mobile — Citizen | Follows system (light/dark) | Personal device |
| Mobile — Field Crew | Light, toggle available | Outdoor readability in sunlight |
| Web — Dispatcher live console | **Dark** | Control-room use, long shifts, red alerts stand out |
| Web — Manager (triage, disputes, analytics, admin) | Light, toggle available | Reading-heavy work |

---

## 3. Status vocabulary (identical on mobile and web)

Badge = pill, radius `xs` (4), padding 2×8, `label` text style, Phosphor icon 14 px + label. Colours = `[text, background]`.

### 3.1 Civic ticket (SAD Table 1.3)
| State | Label shown | Icon | Light | Dark |
|---|---|---|---|---|
| SUBMITTED | Submitted | paper-plane-tilt | `#313946` on `#E3E7ED` | `#C9D0DA` on `#263041` |
| TRIAGED | Triaged | funnel | `#183F76` on `#EEF4FB` | `#A9C6EA` on `#132F58` |
| ASSIGNED | Assigned | user-check | `#3437A0` on `#EEF0FB` | `#C3C8F5` on `#1E2150` |
| EN_ROUTE | Crew en route | truck | `#0B6474` on `#E6F6F8` | `#8EE0E8` on `#0A2E33` |
| IN_PROGRESS | In progress | wrench | `#93370D` on `#FEF4E6` | `#FDB022` on `#3A2108` |
| RESOLVED | Fixed – confirm? | check-circle | `#186A42` on `#E8F5EE` | `#75D6A3` on `#0F2E20` |
| CLOSED_VERIFIED | Closed · verified | seal-check | `#FFFFFF` on `#1E7F4F` | `#0A0D12` on `#75D6A3` |
| CLOSED_AUTO | Closed · auto | clock | `#444E5E` on `#E3E7ED` | `#9AA5B5` on `#1F2530` |
| CLOSED_BY_MANAGER | Closed by manager | gavel | `#1F2530` on `#C9D0DA` | `#E6EAF0` on `#3A4658` |
| DISPUTED_ESCALATED | Disputed | warning-diamond | `#B93815` on `#FFF1E8` | `#FDA27A` on `#3D1608` |
| REOPENED | Reopened | arrow-counter-clockwise | `#6927DA` on `#F4EBFF` | `#D6BBFB` on `#2A1550` |
| REJECTED | Rejected | x-circle | `#5B6677` on `#F1F3F6` | `#9AA5B5` on `#1F2530` |

Note: **Disputed is orange, not red.** A dispute is a civic workflow problem, not an emergency.

#### Intake receipt (Redis only, before a ticket exists) — v1.1 adds icons + dark pairs
| State | Label shown | Icon | Light | Dark |
|---|---|---|---|---|
| QUEUED | Sending… | hourglass-medium | `#5B6677` on `#F1F3F6` | `#9AA5B5` on `#1F2530` |
| ACCEPTED | Received | check-circle | `#186A42` on `#E8F5EE` | `#75D6A3` on `#0F2E20` |
| MERGED | Added as upvote | arrow-fat-up | `#183F76` on `#EEF4FB` | `#A9C6EA` on `#132F58` |
| FAILED | Not sent | warning-circle | `#B42318` on `#FDF0EF` | `#F08C82` on `#55160C` |

### 3.2 Emergency (SAD Table 1.4)
| State | Label | Icon | Colours (both modes) | Motion |
|---|---|---|---|---|
| RECEIVED | New alert | siren | `#FFFFFF` on `#B42318` | 1.2 s pulse ring (the **only** looping animation in the product; stops on ACKNOWLEDGED; disabled under reduced motion → static thick ring) |
| ACKNOWLEDGED | Acknowledged | eye | L `#912018`/`#FAD7D4` · D `#F08C82`/`#55160C` | — |
| DISPATCHED | Unit dispatched | navigation-arrow | L `#3437A0`/`#EEF0FB` · D `#C3C8F5`/`#1E2150` | — |
| ON_SCENE | On scene | map-pin | L `#0B6474`/`#E6F6F8` · D `#8EE0E8`/`#0A2E33` | — |
| CLOSED · CANCELLED · FALSE_ALARM | Closed · Cancelled · False alarm | check · prohibit · bell-slash | neutral ink | — |
| *Signal lost* (overlay, not a state) | Signal lost · 12 s | wifi-slash | grey marker `#7D8899` + **dashed amber ring** `#F79009` | none |

Priority chips: **P1** white on `#B42318` · **P2** amber `#93370D` on `#FEF4E6` · **P3** neutral.

Branch tags (solid, white text): **Police** `#3949AB` shield-star · **Ambulance** `#0E7C86` first-aid · **Firefighters** `#C2410C` fire · **Unclassified** `#B42318` siren.

---

## 4. Typography

| Family | Use | Notes |
|---|---|---|
| **IBM Plex Sans** | All UI text | Neutral, technical, civic; not the default "AI look" Inter |
| **IBM Plex Sans Arabic** | Arabic text (auto fallback) | Designed as Plex's Arabic pair; same metrics feel |
| **IBM Plex Mono** | Ticket IDs, coordinates, timestamps, receipt IDs | Tabular by design |

Fonts are **bundled** (Flutter `assets/fonts/`; web via `@fontsource/ibm-plex-*` packages, which ship `font-display: swap`). No runtime Google Fonts calls (works offline, no tracking).

| Style | Size / line (px = dp) | Weight | Typical use |
|---|---|---|---|
| `display` | 32 / 40 | 600 | KPI numbers, SOS confirmation headline |
| `h1` | 24 / 32 | 600 | Screen titles (mobile), page titles (web) |
| `h2` | 20 / 28 | 600 | Section titles |
| `h3` | 17 / 24 | 600 | Card titles, sheet titles |
| `bodyLg` | 16 / 24 | 400 | **Default mobile body** |
| `body` | 14 / 20 | 400 | **Default web body**, table cells |
| `label` | 13 / 16 | 500 | Buttons (web), badges, form labels |
| `caption` | 12 / 16 | 400 | Helper text, timestamps |
| `mono` | 13 / 20 | 400 | IDs, coordinates |

Rules: sentence case everywhere (no ALL CAPS except "SOS" and "P1–P3"). Arabic adds +4 to line height. Numbers that change use `font-feature-settings: "tnum"` / `FontFeature.tabularFigures()`.

---

## 5. Layout, spacing, shape

- **Spacing scale (4-pt):** 0, 2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80. Nothing else. Only the token spacing steps exist in the web build: Tailwind sizes outside them (`h-96`, `w-32`, `w-48`) produce nothing, and arbitrary values (`w-[…]`) are rejected by the guard test. Use token steps, fractions, `w-full`, `max-w-dialog` or `aspect-*`. The guard test does not catch unknown sizes such as `h-96`, so check the layout in the browser (P6-02).
- **Mobile:** screen padding 16; gap between cards 12; section gap 24; bottom safe-area respected.
- **Web console:** 8-column header grid; side rail 320; dense table row 40 (32 for live alert queue); min width 1280 for dispatcher console, analytics responsive from 1024.
- **Radius:** `xs 4` badges/chips · `sm 6` inputs, table cells · `md 10` buttons, cards · `lg 16` bottom sheets, dialogs · `full` avatars, SOS panic button.
- **Elevation:** `e0` flat (default) · `e1` cards on light bg · `e2` menus/popovers · `e3` dialogs/sheets. Dark mode uses surface steps + 1 px outline instead of shadows.
- **Touch targets:** ≥ 48 dp mobile. Web controls: 32 px dense (console), 40 px default.
- **Motion:** fast 120 ms (hover, press) · base 200 ms (expand, sheet) · slow 320 ms (page). Easing `cubic-bezier(0.2,0,0,1)`. Respect reduced-motion settings on both platforms.

---

## 6. Components (same names on both platforms; prefix `Cp`)

| Component | Rules |
|---|---|
| **CpButton** | Variants: `primary` (blue, filled) · `secondary` (outline `borderStrong`) · `ghost` · `danger` (red outline; filled only inside a confirm dialog) · `emergency` (**SOS contexts only**). Loading state keeps width; label never changes to "Loading…", a spinner replaces the icon. |
| **CpSosBar** (mobile, citizen home) | Full-width red bar, 64 dp, pinned above the bottom nav on every citizen tab. Label "Emergency SOS" + siren icon. Always reachable, **including for users whose KYC is not VERIFIED (D6-3)**. |
| **CpPanicButton** (SOS screen) | 168 dp red circle, "Immediate SOS / Unsure". **Press-and-hold 1 s** with a progress ring to send (prevents pocket triggers); haptic tick at start and on send. Branch tiles below it send after picking a sub-option (2 taps). |
| **CpBranchTile** | 3 tiles (Police / Ambulance / Firefighters), branch colour icon chip + name; tapping opens the 4 sub-options as large list rows. |
| **CpStatusBadge / CpPriorityChip / CpBranchTag** | Exactly the tables in §3. Read from tokens — never hard-coded. `CpBranchTag`'s label shortens with an ellipsis when its container is too narrow (icon and colour stay). |
| **CpPhotoCaptureTile** | 1–3 slots for civic report; empty slot = dashed `borderStrong` + camera icon; filled = thumbnail + remove. Completion photo variant shows "In-app camera only" and capture GPS accuracy. |
| **CpMapPin** | Civic pin colour by status group: open = blue-600, in work = amber-500, fixed = green-600, disputed = orange-600, closed = ink-400. Emergency marker = red circle + branch glyph; RECEIVED pulses; signal-lost = grey + dashed amber ring. Selected pin scales 1.2× with a 2 px `surface` outline. |
| **CpAddressPinPicker** | Uber-style: fixed centre pin, map moves underneath; reverse-geocoded address chip updates on idle (debounce 600 ms); manual fields (building, floor, apartment) below; "Couldn't find the address — type it in" fallback after geocoder failure. |
| **CpGuidedCameraOverlay** | ID card frame with corner guides; live hints chip ("Move closer", "Too much glare", "Hold steady"); frame turns green when aligned; auto-capture after 600 ms steady. Selfie variant = oval + "Blink slowly". |
| **CpRatingStars** | Two rows: "Response speed" and "Repair quality", 1–5, 40 dp stars, amber `#F79009`, labels under 1 and 5: speed "Very slow" / "Very fast", quality "Very poor" / "Excellent" (as built, P5-04). a11y label "N of 5 stars". |
| **CpBeforeAfter** | Side-by-side (mobile: swipe) before/after photos with capture time (no distance from pin in M3: photo items carry no capture position — architecture §20.10 #4). Web disputes review (Phase 5) adds a third pane, **"Citizen's photo"** (the dispute photo), with an orange `DISPUTED_ESCALATED` frame. A missing photo shows "Photo not available" (no broken image). Photos open full size on click/tap. A list of cards refetches **once** on an image error; after that a failing photo shows "Photo not available" at once (P5-05). |
| **CpWorkOrderCard** (mobile, crew, Phase 5) | Category icon + name, ticket status badge (§3.1), distance ("350 m", tnum) or "—" without a fix, landmark (2 lines, ellipsis), `CP-XXXXXXXX` in mono. Sorted nearest first. One tap opens the work order. |
| **CpGeofenceHint** (mobile, crew, Phase 5) | On the completion camera: live distance to the pin (tnum), green ≤ 50 m, amber > 50 m ("Move closer to the reported spot"), GPS accuracy, and a blocking error state for a mock location ("Turn off mock location to continue"). |
| **CpReceiptTracker** | Civic submit result: Sending… → Received / Added as upvote / Not sent, with receipt ID in mono. |
| **CpAlertQueueRow** (web) | As built (P4-04): two lines, **48 px** high, in the 320 px rail. Line 1: priority chip, branch tag, elapsed time (tnum, amber > 60 s while RECEIVED), status badge (never clipped). Line 2: sub-type label (ellipsis), "ID not verified" hint, signal-lost and call icons. No distance column on the console (no reference point). New rows slide in (120 ms) and pulse until acknowledged. |
| **CpKpiTile** (web) | Label (caption, muted), value (display, tnum), delta vs previous period (success/warning text, never red). Phase 6: value "—" while loading or when the API returns `overall: null`; unit after the value in `caption` ("min", "★"). |
| **CpBarChart** (web, Phase 6) | Horizontal bars in plain SVG/CSS (no chart library): one row per crew or category, label start-aligned (RTL-safe), bar = p50 in `primary`, a thin tick = p90 in `text-muted`, value + unit at the bar end in tnum ("42.5 min"). Category bars use the category colours of §7. Max 20 rows, then "Show all". Empty → `CpEmptyState` "No resolved repairs in this period". |
| **CpPolygonEditor** (web, Phase 6) | Map editor for zone boundaries on `CpMapContainer`: click adds a vertex, drag moves one, "Undo", "Close shape", "Clear", plus "Paste GeoJSON". Vertex handles 12 px `primary` circles; outline 2 px `primary`; fill `primary` at 12 % opacity; a self-crossing shape shows the outline in `warning` with "The edges cross. Move a point." Keyboard: Backspace = undo, Esc = cancel the dialog. |
| **CpDataTable** (web) | Sticky header, 40 px rows, zebra off, hover `surfaceSunken`, selected `primarySubtle`, sortable columns with icon. In drawers, long names wrap (`flex-wrap`, `break-words`) next to badges; never `truncate` a person's name (P6-06). |
| **CpEmptyState / CpErrorState** | Icon (48), one-line title, one-line help, one action. Error state shows the problem+json `title` and a "Try again" if `retryable: true`. |
| **CpToast / Snackbar** | Bottom (mobile) / bottom-end (web), 4 s, max one at a time; emergency toasts never auto-dismiss. |
| **CpSosStatus** (mobile, Phase 4) | Full-screen after sending: status badge (§3.2), short timeline (Received → Acknowledged → Unit dispatched → On scene), "Help is on the way. Keep this screen open.", tracking indicator (GPS on / reconnecting), **Cancel** (secondary, only RECEIVED/ACKNOWLEDGED, confirm dialog), **Record 10 s voice note** (once). Never hides the call sheet. |
| **CpDirectDialPanel** (mobile) | Shown at once on `503`/`504` or no answer within 3 s: three 64 dp `emergency` buttons "Police 122", "Ambulance 123", "Fire 180" (`tel:` links), caption "We keep trying to send your SOS". Stays until the SOS is received. |
| **CpIncomingCallSheet** (mobile) | Shown over the SOS status screen; an incoming call opens that screen from any tab. Modal bottom sheet over the SOS status: "Dispatcher calling", Answer (success-filled, 64 dp) / Decline (danger outline); in call: elapsed timer (tnum), Mute, Speaker, Hang up. Vibrates while ringing; no ringtone asset needed. |
| **CpCallPanel** (web) | In the alert drawer: Call button (disabled with a reason while a call is active or the alert is final), status line from `call.updated` (Calling… / Ringing / In call 01:23 / No answer / Failed), Mute, Hang up. Microphone-permission error shows a one-line help. |
| **Overlay layers (web)** | Sticky table headers `z-10`, map controls `z-20`, drawers and dialogs `z-40`, toasts `z-50`. Never use other z-index values (P3-04). |
| **Icons in RTL** | Use direction-matched Phosphor icons once (`caretRight`, `arrowLeft`); never choose left/right by text direction in code — the platform mirrors them (P4-05). |

---

## 7. Maps & data viz
- **Basemaps (ADR-012):** OpenFreeMap `liberty` style rendered with MapLibre (web `maplibre-gl` via `react-map-gl/maplibre`; mobile `maplibre_gl`). No token. The dark console uses the same style until an OpenFreeMap dark style is chosen (one-line change in `shared/map/maplibre.ts`). Keep the "© OpenStreetMap contributors" attribution visible. No satellite.
- **Heatmap (FR-14):** ramp `#FEF4E6 → #FDB022 → #F79009 → #B54708 → #7A2E0E` (amber/brown, deliberately **not red**).
- **Category colours (charts):** Roads `#2563B0` · Street lighting `#F79009` · Water & sewage `#0E7C86` · Waste `#6927DA` · Parks `#1E7F4F`.
- Charts: no 3-D, no pie charts (use bars), axis labels in `caption`, gridlines `border`, always show units (minutes, count, stars). As built P6-02: KPI tiles and bars in plain SVG/CSS, amber heatmap ramp, units shown.
- **Analytics page (Phase 6):** KPI row (4 × `CpKpiTile`) → heatmap (left, 2/3 width) with a category filter and a legend of the ramp ("fewer → more open defects") → response-time `CpBarChart` with a Crew / Category switch → crew-ratings `CpDataTable` (crew, speed ★, quality ★, ratings). Period chips 7 / 30 / 90 days. A caption under the page title: "Figures update every 5 minutes."

## 8. Copy & voice
Short, calm, specific. "Help is on the way. Keep this screen open." not "Your request has been submitted successfully!". Errors explain what to do next: "Photo was taken 63 m from the site. Move closer to the pin and retake." (from problem+json `OUTSIDE_GEOFENCE` + `distance_m`).

## 9. Implementation mapping
| Token group | Flutter | React |
|---|---|---|
| Source | `frontend/design-tokens/design-tokens.json` | same file |
| Generated | `lib/core/design_system/tokens.g.dart` (`CpColors`, `CpSpace`, `CpRadius`, `CpType`) → `ThemeData` + `ThemeExtension<CpStatusColors>` | `src/shared/design-system/tokens.css` (CSS variables on `:root, [data-theme="light"]`, `[data-theme="dark"]` override) → Tailwind v4 `@theme` mapping |
| Generator | `frontend/design-tokens/build_tokens.py` (one script writes both outputs; CI fails if outputs are stale) | same |
| Icons | `phosphoricons_flutter` (fill weight for badges) | `@phosphor-icons/react` |
| Lint | Grep check: no `Color(0x` outside `tokens.g.dart` | ESLint/Stylelint: no hex literals outside `tokens.css` |
