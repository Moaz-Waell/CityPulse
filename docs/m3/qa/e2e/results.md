# End-to-end results (`make e2e`, P6-05)

Written by `backend/tests/e2e/conftest.py` at the end of each run: the table is the last run, one raw JSON file per run is kept beside it.

Run `20261213T025310Z` (UTC), raw data: [`e2e-20261213T025310Z.json`](e2e-20261213T025310Z.json).

| Flow | Result | Measured |
|---|---|---|
| E1 repair loop | PASSED | intake_202_ms=10.0, receipt_accepted_s=0.27, distance_at_80_m=80.0, crew_1_ratings=0 -> 1, total_s=1.8 |
| E2 dispute | PASSED | receipt_accepted_s=0.26, photos_loaded=3/3 (200), total_s=1.2 |
| E3 SOS | PASSED | sos_201_ms=22.3, alert_new_ms=22.6, tracker_close=4000, archive_after_close_s=0.33 |
| E4 live config | PASSED | category_visible_s=56.3, receipt=ACCEPTED, receipt_accepted_s=0.26 |
