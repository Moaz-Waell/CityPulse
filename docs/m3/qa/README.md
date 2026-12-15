# M3 quality-attribute evidence: index

Every scenario has its own folder with a `results.md`, one raw JSON file per run and the graphs, made by a committed script from committed data. The six-part scenarios (source, stimulus, artifact, environment, response, response measure) are SAD Table 6.1, with the details in Tables 3.7 and 3.8 ([`../../project/SAD.md`](../../project/SAD.md)).

**Evidence rules (architecture §22.2):** each `results.md` records the commit, laptop, Docker limits and exact command, reports every run (failed ones included) and ends with "For the M3 PDF" and "For M4 (ATAM)". No token, phone number, presigned URL, stream payload, National ID number, face photo or real tester name appears in any file.

| Scenario / suite | Target | Headline result | Results file | Graphs | Task |
|---|---|---|---|---|---|
| QA 5.1 Performance: SOS receipt and console alert | `201` p95 < 500 ms; `alert.new` p95 < 1 s; 0 missing | PASS: `201` p95 15.8 ms, console 16.5 ms (normal); 9.9 / 11.2 ms under civic load; 2,165 of 2,165 SOS seen | [`qa51/results.md`](qa51/results.md) | [`qa51/graphs/`](qa51/graphs/) | P7-01 |
| QA 5.2 Availability: 300 reports/min with faults | 0 lost; ≥ 99.9 % available | PASS: 3 of 3 runs + baseline; 6,004 accepted, 0 lost, 100 % | [`qa52/results.md`](qa52/results.md) | [`qa52/graphs/`](qa52/graphs/) | P7-02 (+ P7-07 regression run) |
| QA 5.3 Security: live checks | every unauthorised access refused; no leak | PASS: 15 of 15 checks (storage, logs, database dump, gateway) | [`qa53/results.md`](qa53/results.md) | — | P6-04 (re-run P7-08) |
| QA 5.4 Usability: sign-up and e-KYC | ≥ 85 % first try; < 3 min | **NOT MEASURED WITH USERS.** Automated API walkthrough, n = 8 (not a usability study) | [`qa54/results.md`](qa54/results.md) | [`qa54/graphs/`](qa54/graphs/) | P7-03 |
| QA 5.5 Modifiability: new department, category, crew, member during load | visible ≤ 60 s; 0 restarts; < 2 h human time | System measures PASS in two automated console runs (Playwright): 48 s and 23 s, 0 restarts, 100 % availability. **Human operator time NOT MEASURED** | [`qa55/results.md`](qa55/results.md) | [`qa55/graphs/`](qa55/graphs/) | P7-03 |
| Fault injection F1–F4 | no lost work; fast failure; recovery | PASS: F1 worker crash, F2 PostgreSQL paused, F3 Redis outage (after the P7-07 fix), F4 dead letter + replay | [`resilience/analysis.md`](resilience/analysis.md), [`resilience/results.md`](resilience/results.md) | [`resilience/graphs/`](resilience/graphs/) | P6-05, P7-02, P7-07 |
| End-to-end through the gateway (API) | E1–E4 pass | 4 of 4 | [`e2e/results.md`](e2e/results.md) | — | P6-05 |
| Web console end-to-end (Playwright) | 3 runs in a row | 3 in a row, 16 of 16 tests; SOS on the console 25 ms after its `201` (median) | [`web-e2e/results.md`](web-e2e/results.md) | [`web-e2e/graphs/`](web-e2e/graphs/) | P7-04 |
| Mobile app end-to-end (Flutter `integration_test`) | 3 runs in a row per flow | civic report 3/3 (submit → `ACCEPTED` median 1.30 s), SOS 3/3 (`201` median 311 ms), onboarding 3/3 after a test-timing fix (1 earlier run failed, reported) | [`mobile-e2e/results.md`](mobile-e2e/results.md) | [`mobile-e2e/graphs/`](mobile-e2e/graphs/) | P7-05 |
| Clean clone: fresh clone to a healthy stack | works from the docs alone | demo laptop (cached build) and backup laptop (README only) | [`clean-clone/results.md`](clean-clone/results.md) | — | P7-01, P7-05 |
