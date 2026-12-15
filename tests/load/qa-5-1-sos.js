// QA 5.1 SOS load (P7-01): a constant rate of panic SOS through the gateway (architecture §22.3).
//
// One iteration = one citizen: POST /api/emergency/sos (fresh Idempotency-Key) -> wait CYCLE_S ->
// POST /{id}/cancel. A citizen has one active alert at a time, so every VU owns one load citizen:
// the citizen is free exactly when its VU is. maxVUs = citizens; a busy pool shows as
// dropped_iterations, never as a second SOS of the same citizen.
//
// Env: BASE_URL, RATE (SOS per second, 2), DURATION (3m), CITIZENS (20), CYCLE_S (2),
//      START_DELAY (0s; time between the end of setup and the first SOS, used by the busy run),
//      SEED_USER_PASSWORD, SUMMARY_PATH.
// Rows go to --console-output (with --log-format raw): one JSON object per line, for verify_qa51.py.
// Never a token or a phone number: the summary is curated because setup_data holds the tokens.

import http from 'k6/http';
import exec from 'k6/execution';
import { fail, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8080').replace(/\/$/, '');
const RATE = parseInt(__ENV.RATE || '2', 10);
const DURATION = __ENV.DURATION || '3m';
const CITIZENS = parseInt(__ENV.CITIZENS || '20', 10);
const CYCLE_S = parseFloat(__ENV.CYCLE_S || '2');
const START_DELAY = __ENV.START_DELAY || '0s';
const PASSWORD = __ENV.SEED_USER_PASSWORD || 'CityPulse-dev-2026';
const SUMMARY_PATH = __ENV.SUMMARY_PATH || 'out/qa51-summary.json';
const SOS = `${BASE_URL}/api/emergency/sos`;
const LOGIN_GAP_S = 6.5; // the gateway refills one login every 6 s (10/min per IP)

export const options = {
  scenarios: {
    sos: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: DURATION,
      startTime: START_DELAY,
      preAllocatedVUs: CITIZENS,
      maxVUs: CITIZENS,
    },
  },
  thresholds: {
    sos_receipt: ['p(95)<500'],
    sos_non_201: ['count==0'],
  },
  summaryTrendStats: ['min', 'med', 'p(95)', 'p(99)', 'max'],
  setupTimeout: `${Math.ceil(CITIZENS * (LOGIN_GAP_S + 8) + 60)}s`,
};

const receipt = new Trend('sos_receipt', true);
const created = new Counter('sos_201');
const reattached = new Counter('sos_200_reattach'); // documented answer, counted on its own
const refused = new Counter('sos_non_201');
const cancelFailed = new Counter('cancel_failed');

// Downtown (infra/seed/seed_manifest.json), inset by about 100 m.
const ZONE = { minLat: 30.041, maxLat: 30.059, minLng: 31.236, maxLng: 31.254 };

function uuidv4() {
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

function problemCode(res) {
  try {
    return String(res.json().code || 'none');
  } catch (_) {
    return 'none';
  }
}

function params(token, name, extra) {
  return {
    headers: Object.assign(
      { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      extra || {}
    ),
    tags: { name }, // constant names: an alert id never becomes a tag value
    timeout: '10s',
  };
}

function row(event, fields) {
  console.log(JSON.stringify(Object.assign({ event }, fields)));
}

function parseDurationMs(text) {
  const unit = { ms: 1, s: 1e3, m: 6e4, h: 3.6e6 };
  let total = 0;
  for (const m of text.matchAll(/(\d+(?:\.\d+)?)(ms|s|m|h)/g)) total += parseFloat(m[1]) * unit[m[2]];
  return total;
}

function login(index) {
  const body = JSON.stringify({
    phone_number: `+2010900${String(index).padStart(5, '0')}`,
    password: PASSWORD,
  });
  for (let attempt = 0; attempt < 4; attempt++) {
    const res = http.post(`${BASE_URL}/api/identity/auth/login`, body, {
      headers: { 'Content-Type': 'application/json' },
      tags: { name: 'login' },
    });
    if (res.status === 200) return res.json();
    if (res.status !== 429) {
      fail(`login of load citizen ${index} refused: HTTP ${res.status} ${problemCode(res)}`);
    }
    sleep(parseInt(res.headers['Retry-After'] || '7', 10) + 1);
  }
  return fail(`login of load citizen ${index}: still 429 after 4 tries`);
}

/** A leftover alert would turn the first 201 of this citizen into a 200 re-attach. */
function clearActiveAlert(token, index) {
  const active = http.get(`${BASE_URL}/api/emergency/mine/active`, params(token, 'mine_active'));
  if (active.status === 204) return 0;
  if (active.status !== 200) fail(`mine/active of load citizen ${index}: HTTP ${active.status}`);
  const id = active.json().alert.id;
  const res = http.post(`${BASE_URL}/api/emergency/${id}/cancel`, '{}', params(token, 'cancel'));
  if (res.status !== 200) {
    fail(`load citizen ${index} keeps an active alert: HTTP ${res.status} ${problemCode(res)}`);
  }
  return 1;
}

export function setup() {
  const tokens = [];
  const firstLoginMs = Date.now();
  let lifetimeMs = 0;
  let cleared = 0;
  for (let index = 1; index <= CITIZENS; index++) {
    const started = Date.now();
    const auth = login(index);
    lifetimeMs = auth.expires_in * 1000;
    cleared += clearActiveAlert(auth.access_token, index);
    tokens.push(auth.access_token);
    if (index < CITIZENS) sleep(Math.max(0, LOGIN_GAP_S - (Date.now() - started) / 1000));
  }
  // No token is refreshed during the run (refresh tokens are single-use, D6-2): it must fit.
  const endsMs = Date.now() + parseDurationMs(START_DELAY) + parseDurationMs(DURATION) + 30e3;
  if (endsMs > firstLoginMs + lifetimeMs - 60e3) {
    fail(`DURATION ${DURATION} does not fit in the first citizen's access token`);
  }
  row('setup_done', { at_ms: Date.now(), citizens: CITIZENS, cleared_alerts: cleared });
  return { tokens };
}

export default function (data) {
  const token = data.tokens[(exec.vu.idInTest - 1) % data.tokens.length];
  const body = JSON.stringify({
    branch: 'UNCLASSIFIED',
    sub_type: null,
    location: {
      lat: +(ZONE.minLat + Math.random() * (ZONE.maxLat - ZONE.minLat)).toFixed(7),
      lng: +(ZONE.minLng + Math.random() * (ZONE.maxLng - ZONE.minLng)).toFixed(7),
      accuracy_m: 8,
    },
    client_time: new Date().toISOString(),
  });
  const options = params(token, 'sos', { 'Idempotency-Key': uuidv4() });
  const sentMs = Date.now();
  const res = http.post(SOS, body, options);
  const wallMs = Date.now() - sentMs;

  const ok = res.status === 201 || res.status === 200;
  const id = ok ? res.json().emergency_id : null;
  row('sos', {
    emergency_id: id,
    sent_ms: sentMs,
    receipt_ms: +res.timings.duration.toFixed(2),
    wall_ms: wallMs,
    status: res.status,
    code: ok ? null : problemCode(res),
  });
  receipt.add(res.timings.duration);
  if (res.status === 201) created.add(1);
  else if (res.status === 200) reattached.add(1);
  else {
    refused.add(1);
    return;
  }

  sleep(CYCLE_S);
  const cancel = http.post(`${BASE_URL}/api/emergency/${id}/cancel`, '{}', params(token, 'cancel'));
  if (cancel.status !== 200) {
    cancelFailed.add(1);
    row('cancel_failed', { emergency_id: id, status: cancel.status, code: problemCode(cancel) });
  }
}

// ------------------------------------------------------------------ summary
export function handleSummary(data) {
  const value = (name, field) => {
    const m = data.metrics[name];
    return m && m.values[field] !== undefined ? m.values[field] : null;
  };
  const count = (name) => value(name, 'count') || 0;
  const thresholds = {};
  for (const [name, metric] of Object.entries(data.metrics)) {
    for (const [expr, res] of Object.entries(metric.thresholds || {})) {
      thresholds[`${name} ${expr}`] = res.ok;
    }
  }
  const summary = {
    sos_201: count('sos_201'),
    sos_200_reattach: count('sos_200_reattach'),
    sos_non_201: count('sos_non_201'),
    cancel_failed: count('cancel_failed'),
    dropped_iterations: count('dropped_iterations'),
    receipt_p95_ms: value('sos_receipt', 'p(95)'),
    thresholds,
  };
  const lines = [`QA 5.1 k6 summary (${RATE}/s for ${DURATION}, ${CITIZENS} citizens)`];
  for (const [name, v] of Object.entries(summary)) {
    if (name !== 'thresholds') lines.push(`  ${name.padEnd(20)} ${v}`);
  }
  for (const [name, ok] of Object.entries(thresholds)) lines.push(`  ${ok ? 'PASS' : 'FAIL'}  ${name}`);
  return {
    stdout: `${lines.join('\n')}\n`,
    [SUMMARY_PATH]: `${JSON.stringify(summary, null, 2)}\n`,
  };
}
