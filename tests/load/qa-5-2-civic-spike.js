// QA 5.2 civic spike (P3-05): 300 reports/min against the real stack (SAD Table 3.8, Figure 9).
//
// One iteration = one citizen report, 2 gateway requests + 1 direct storage PUT:
//   (1) POST /api/civic/media/upload-urls {INITIAL, 1}   gateway
//   (2) PUT  <presigned URL> fixture bytes                straight to MinIO (not the gateway)
//   (3) POST /api/civic/tickets + Idempotency-Key         gateway  -> 202 {receipt_id}
// Every 50th iteration also replays (3) with the same key and body: it must return the same
// receipt_id. Replays are counted only in `idem_replay_ok` / `idem_replay_latency`, never in
// `intake_202`, so `intake_202` = the number of receipts the run created (the verifier's input).
//
// Env: BASE_URL (http://localhost:8080), SPIKE_RATE (reports/min, 300), DURATION (5m),
//      SEED_USER_PASSWORD (CityPulse-dev-2026), SEED_PHONE (+201000000009, Sara),
//      SUMMARY_PATH (tests/load/out/qa52-summary.json), POST_TIMEOUT (30s).
// Output never contains a token, a presigned URL or a phone number (P3-05 AC5).

import http from 'k6/http';
import exec from 'k6/execution';
import { check, fail } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8080').replace(/\/$/, '');
const RATE = parseInt(__ENV.SPIKE_RATE || '300', 10);
const DURATION = __ENV.DURATION || '5m';
const PASSWORD = __ENV.SEED_USER_PASSWORD || 'CityPulse-dev-2026';
const PHONE = __ENV.SEED_PHONE || '+201000000009';
const SUMMARY_PATH = __ENV.SUMMARY_PATH || 'tests/load/out/qa52-summary.json';
const POST_TIMEOUT = __ENV.POST_TIMEOUT || '30s';
const REPLAY_EVERY = 50;
const REFRESH_MARGIN_MS = 2 * 60 * 1000; // R1: refresh when ≤ 2 min from expiry

// Init context: read once per VU, binary (ArrayBuffer body for the PUT).
const PHOTO = open('./fixtures/report.jpg', 'b');

export const options = {
  scenarios: {
    civic_spike: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1m',
      duration: DURATION,
      preAllocatedVUs: 50,
      maxVUs: 150,
    },
  },
  thresholds: {
    'http_req_failed{name:post_tickets}': ['rate<0.001'], // 99.9 % availability of intake
    'http_req_failed{name:upload_urls}': ['rate<0.001'], // the steps before it: a failure here
    'http_req_failed{name:put_media}': ['rate<0.001'], //   means a report that was never sent
    intake_latency: ['p(95)<500'],
    idem_replay_ok: ['rate>0.999'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  setupTimeout: '60s',
};

const intake202 = new Counter('intake_202');
const intakeNon202 = new Counter('intake_non_202');
const intakeLatency = new Trend('intake_latency', true);
const idemReplayOk = new Rate('idem_replay_ok');
const idemReplayLatency = new Trend('idem_replay_latency', true);
const stepFailed = new Counter('step_failed'); // upload-urls / PUT failures (no POST was sent)
const refreshAttempts = new Counter('token_refresh_attempts');

// The 4 seeded Cairo zones (infra/seed/seed_manifest.json), inset by ~100 m from each edge.
const ZONES = [
  { name: 'Downtown', minLat: 30.041, maxLat: 30.059, minLng: 31.236, maxLng: 31.254 },
  { name: 'Zamalek', minLat: 30.051, maxLat: 30.074, minLng: 31.213, maxLng: 31.229 },
  { name: 'Garden City', minLat: 30.026, maxLat: 30.039, minLng: 31.226, maxLng: 31.239 },
  { name: 'Dokki', minLat: 30.031, maxLat: 30.049, minLng: 31.196, maxLng: 31.211 },
];

// 10 fixed hot spots (inside the zones): 20 % of reports land within 15 m of one, so merges happen.
const HOT_SPOTS = [
  [30.0444, 31.2357], [30.0480, 31.2440], [30.0530, 31.2490], [30.0600, 31.2200],
  [30.0680, 31.2250], [30.0330, 31.2300], [30.0360, 31.2350], [30.0400, 31.2050],
  [30.0450, 31.2100], [30.0350, 31.2000],
];

function uuidv4() {
  // RFC 4122 v4 from Math.random: enough for unique idempotency keys in one run.
  const h = '0123456789abcdef';
  let s = '';
  for (let i = 0; i < 36; i++) {
    if (i === 8 || i === 13 || i === 18 || i === 23) s += '-';
    else if (i === 14) s += '4';
    else if (i === 19) s += h[(Math.random() * 4) | 8];
    else s += h[(Math.random() * 16) | 0];
  }
  return s;
}

function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

function randomPoint() {
  if (Math.random() < 0.2) {
    // Load-generator jitter only (≤ 15 m, uniform in a disc). Spatial *tests* use ST_Project.
    const [lat, lng] = pick(HOT_SPOTS);
    const r = 15 * Math.sqrt(Math.random());
    const theta = 2 * Math.PI * Math.random();
    const dLat = (r * Math.cos(theta)) / 111320;
    const dLng = (r * Math.sin(theta)) / (111320 * Math.cos((lat * Math.PI) / 180));
    return { lat: +(lat + dLat).toFixed(7), lng: +(lng + dLng).toFixed(7), hot: true };
  }
  const z = pick(ZONES);
  return {
    lat: +(z.minLat + Math.random() * (z.maxLat - z.minLat)).toFixed(7),
    lng: +(z.minLng + Math.random() * (z.maxLng - z.minLng)).toFixed(7),
    hot: false,
  };
}

function problemCode(res) {
  try {
    const body = res.json();
    return body && body.code ? String(body.code) : 'none';
  } catch (_) {
    return 'none';
  }
}

function jsonHeaders(token, extra) {
  return Object.assign(
    { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    extra || {}
  );
}

export function setup() {
  const startedAt = new Date().toISOString();
  const login = http.post(
    `${BASE_URL}/api/identity/auth/login`,
    JSON.stringify({ phone_number: PHONE, password: PASSWORD }),
    { headers: { 'Content-Type': 'application/json' }, tags: { name: 'login' } }
  );
  if (login.status !== 200) fail(`login failed: HTTP ${login.status} ${problemCode(login)}`);
  const auth = login.json();
  if (auth.user && auth.user.kyc_status && auth.user.kyc_status !== 'VERIFIED') {
    fail(`seed user is not VERIFIED (${auth.user.kyc_status})`);
  }
  // Refresh tokens are single-use and rotated; reuse revokes every session (D6-2). k6 VUs share
  // no mutable state, so one token pair cannot be refreshed by many VUs, and per-VU logins hit
  // the gateway's login limit (10/min per IP). The run must therefore fit in one access token.
  const durationMs = parseDurationMs(DURATION);
  const lifetimeMs = auth.expires_in * 1000;
  if (durationMs + 60 * 1000 > lifetimeMs - REFRESH_MARGIN_MS) {
    fail(`DURATION ${DURATION} does not fit in one ${auth.expires_in} s access token`);
  }
  const cats = http.get(`${BASE_URL}/api/civic/categories`, {
    headers: jsonHeaders(auth.access_token),
    tags: { name: 'categories' },
  });
  if (cats.status !== 200) fail(`categories failed: HTTP ${cats.status}`);
  const categoryIds = cats.json().map((c) => c.id);
  if (categoryIds.length === 0) fail('no active categories');
  return {
    token: auth.access_token,
    refreshToken: auth.refresh_token,
    expiresAtMs: Date.now() + lifetimeMs,
    reporterId: auth.user ? auth.user.id : null,
    categoryIds,
    startedAt,
  };
}

function parseDurationMs(text) {
  let total = 0;
  const re = /(\d+(?:\.\d+)?)(ms|s|m|h)/g;
  let m;
  while ((m = re.exec(text)) !== null) {
    const n = parseFloat(m[1]);
    total += m[2] === 'ms' ? n : m[2] === 's' ? n * 1e3 : m[2] === 'm' ? n * 6e4 : n * 3.6e6;
  }
  return total;
}

// Per-VU token state. R1's single refresh attempt per VU stays as a guard: setup() refuses a run
// that would need it (see above), so in a valid run this branch never fires.
let vuToken = null;
let vuExpiresAtMs = 0;
let vuRefreshTried = false;

function token(data) {
  if (vuToken === null) {
    vuToken = data.token;
    vuExpiresAtMs = data.expiresAtMs;
  }
  if (!vuRefreshTried && Date.now() >= vuExpiresAtMs - REFRESH_MARGIN_MS) {
    vuRefreshTried = true;
    refreshAttempts.add(1);
    const res = http.post(
      `${BASE_URL}/api/identity/auth/refresh`,
      JSON.stringify({ refresh_token: data.refreshToken }),
      { headers: { 'Content-Type': 'application/json' }, tags: { name: 'refresh' } }
    );
    if (res.status === 200) {
      vuToken = res.json().access_token;
      vuExpiresAtMs = Date.now() + 15 * 60 * 1000;
    }
  }
  return vuToken;
}

export default function (data) {
  const bearer = token(data);

  // (1) one presigned upload URL
  const urls = http.post(
    `${BASE_URL}/api/civic/media/upload-urls`,
    JSON.stringify({ media_type: 'INITIAL', count: 1 }),
    { headers: jsonHeaders(bearer), tags: { name: 'upload_urls' } }
  );
  if (urls.status !== 200) {
    stepFailed.add(1, { step: 'upload_urls', status: String(urls.status), code: problemCode(urls) });
    return;
  }
  const item = urls.json().items[0];

  // (2) PUT straight to storage with exactly the returned headers, no Authorization.
  const put = http.put(item.url, PHOTO, {
    headers: item.headers,
    tags: { name: 'put_media' }, // constant name: the presigned URL never becomes a tag value
  });
  if (put.status < 200 || put.status >= 300) {
    stepFailed.add(1, { step: 'put_media', status: String(put.status), code: 'none' });
    return;
  }

  // (3) the report
  const at = randomPoint();
  const body = JSON.stringify({
    category_id: pick(data.categoryIds),
    location: { lat: at.lat, lng: at.lng },
    media_keys: [item.key],
  });
  const params = {
    headers: jsonHeaders(bearer, { 'Idempotency-Key': uuidv4() }),
    tags: { name: 'post_tickets' },
    timeout: POST_TIMEOUT,
  };
  const res = http.post(`${BASE_URL}/api/civic/tickets`, body, params);
  intakeLatency.add(res.timings.duration);
  const ok = check(res, { 'POST /tickets is 202': (r) => r.status === 202 });
  if (!ok) {
    // status 0 = no response (timeout/reset): the outcome is unknown, the API may have queued it.
    intakeNon202.add(1, { status: String(res.status), code: problemCode(res) });
    return;
  }
  intake202.add(1);

  // Every 50th iteration: same key + same body → 202 with the same receipt_id (D6-10).
  if (exec.scenario.iterationInTest % REPLAY_EVERY === 0) {
    const first = res.json().receipt_id;
    const replay = http.post(`${BASE_URL}/api/civic/tickets`, body, {
      headers: params.headers,
      tags: { name: 'post_tickets_replay' },
      timeout: POST_TIMEOUT,
    });
    idemReplayLatency.add(replay.timings.duration);
    let same = false;
    if (replay.status === 202) {
      try {
        same = replay.json().receipt_id === first;
      } catch (_) {
        same = false;
      }
    }
    idemReplayOk.add(same);
  }
}

// ------------------------------------------------------------------ summary
function metricValue(data, name, field) {
  const m = data.metrics[name];
  return m && m.values && m.values[field] !== undefined ? m.values[field] : null;
}

function thresholdResults(data) {
  const out = {};
  for (const [name, metric] of Object.entries(data.metrics)) {
    if (!metric.thresholds) continue;
    out[name] = {};
    for (const [expr, res] of Object.entries(metric.thresholds)) out[name][expr] = res.ok;
  }
  return out;
}

function count(data, name) {
  return metricValue(data, name, 'count') || 0; // a counter never incremented is absent
}

export function handleSummary(data) {
  const setupData = data.setup_data || {};
  const failed = metricValue(data, 'http_req_failed{name:post_tickets}', 'rate');
  const summary = {
    run_start: setupData.startedAt || null,
    run_end: new Date().toISOString(),
    reporter_id: setupData.reporterId || null,
    spike_rate_per_min: RATE,
    duration: DURATION,
    intake_202: count(data, 'intake_202'),
    intake_non_202: count(data, 'intake_non_202'),
    step_failed: count(data, 'step_failed'),
    post_tickets_failed_rate: failed,
    availability_pct: failed === null ? null : +(100 * (1 - failed)).toFixed(3),
    intake_latency_ms: {
      med: metricValue(data, 'intake_latency', 'med'),
      p95: metricValue(data, 'intake_latency', 'p(95)'),
      p99: metricValue(data, 'intake_latency', 'p(99)'),
      max: metricValue(data, 'intake_latency', 'max'),
    },
    idem_replay_ok_rate: metricValue(data, 'idem_replay_ok', 'rate'),
    idem_replays:
      (metricValue(data, 'idem_replay_ok', 'passes') || 0) +
      (metricValue(data, 'idem_replay_ok', 'fails') || 0),
    iterations: metricValue(data, 'iterations', 'count'),
    dropped_iterations: count(data, 'dropped_iterations'),
    token_refresh_attempts: count(data, 'token_refresh_attempts'),
    thresholds: thresholdResults(data),
  };
  const allOk = Object.values(summary.thresholds).every((t) => Object.values(t).every(Boolean));
  const lines = [
    '',
    `QA 5.2 k6 summary (${RATE}/min for ${DURATION})`,
    `  run window        ${summary.run_start} → ${summary.run_end}`,
    `  intake_202        ${summary.intake_202}`,
    `  intake_non_202    ${summary.intake_non_202}`,
    `  step_failed       ${summary.step_failed}  (upload-urls / PUT, no POST sent)`,
    `  availability      ${summary.availability_pct} %  (POST /tickets, http_req_failed)`,
    `  intake_latency    med ${fmt(summary.intake_latency_ms.med)}  p95 ${fmt(summary.intake_latency_ms.p95)}  p99 ${fmt(summary.intake_latency_ms.p99)}  max ${fmt(summary.intake_latency_ms.max)} ms`,
    `  idem replays      ${summary.idem_replays}, ok rate ${summary.idem_replay_ok_rate}`,
    `  dropped iters     ${summary.dropped_iterations}`,
    '  thresholds:',
  ];
  for (const [metric, exprs] of Object.entries(summary.thresholds)) {
    for (const [expr, ok] of Object.entries(exprs)) {
      lines.push(`    ${ok ? 'PASS' : 'FAIL'}  ${metric}  ${expr}`);
    }
  }
  lines.push(`  k6 thresholds: ${allOk ? 'PASS' : 'FAIL'}`, '');
  return {
    stdout: lines.join('\n'),
    [SUMMARY_PATH]: JSON.stringify(summary, null, 2) + '\n',
  };
}

function fmt(v) {
  return v === null || v === undefined ? 'n/a' : v.toFixed(1);
}
