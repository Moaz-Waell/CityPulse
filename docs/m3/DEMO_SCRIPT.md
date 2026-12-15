# CityPulse demo script

The storyline of the live demo: who clicks what, what the audience sees and what to say. Devices, accounts, passwords, checklists and fixes are in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md); read its sections 1 to 4 first. **Total: 12 minutes at most** (the times below add up to 11:30).

| Presenter | Name | Device |
|---|---|---|
| **A** (host) | ________ | Demo laptop, terminal and slides. Opens and closes the demo |
| **B** (citizen) | ________ | Demo phone: the new user, then Sara, then Ali |
| **C** (dispatcher and manager) | ________ | Demo laptop, `http://localhost:8080`: window 1 Dina, window 2 (private window) Mona |
| **D** (second citizen and crew) | ________ | Emulator on the demo laptop: Nour, then Omar |

Fallbacks name a row of the runbook's [failure playbook](DEMO_RUNBOOK.md#6-failure-playbook). **General rule:** if a step does not work within 20 seconds, say the sentence, show the matching picture and go on. Pictures of every console step are in [`qa/web-e2e/screenshots/`](qa/web-e2e/screenshots/); keep them open in a folder window.

## Before the audience comes in

Do the runbook's T-1 h and T-10 min lists, then:

1. **Spot P.** Choose one point in Downtown and note its coordinates. Every report of the demo goes there. The crew runs on the **emulator** because its position can be set; on a real phone the 50 m check only passes when the crew really stands at the pin. Find the emulator's name with `adb devices` and write down three commands (a step of 0.001 in latitude is about 111 m):

   ```bash
   adb -s emulator-5554 emu geo fix <lng> <lat>            # at spot P (longitude first)
   adb -s emulator-5554 emu geo fix <lng> <lat + 0.001>    # about 110 m north: outside 50 m
   adb -s emulator-5554 emu geo fix <lng> <lat>            # back at spot P: inside
   ```
2. **Ticket 2 (for the dispute).** As Sara, report a *Street lighting* problem at least 100 m from spot P. As Mona, triage it and assign **Downtown Roads Crew**; as Omar, travel, start and complete it at its pin. Leave it **Fixed**: do not confirm it.
3. **Map and charts.** Send four or five reports in other zones and confirm one repair with a rating, so the heatmap and the charts of step 8 are not empty. Do it at least 5 minutes before the start: the figures update every 5 minutes.
4. **Recorded e-KYC.** Record step 2 once on the demo phone and keep the video on the laptop. Use only the demo card of a teammate who agreed; the video and the card never go into the repository or a chat.
5. **Signed in and ready:** Dina on *Live SOS*, sound on, microphone allowed · Mona on *Civic map*, zoomed to spot P · Sara on the demo phone · Nour on the emulator, positioned at spot P.

## The demo

### 1. One command starts everything (0:40)

| | |
|---|---|
| Who, where | A, laptop terminal |
| Action | Run `docker compose ps`. The stack is already running; say that it was started with `docker compose up` |
| Audience sees | Eight containers, all `healthy`: gateway, identity, civic, emergency, worker, PostgreSQL, Redis, MinIO |
| Say | "Three services, one worker and three data stores start with one command, and everything runs on this laptop with free providers only." (ADR-001, ADR-013) |
| If it fails | Row *A container is unhealthy or restarts* |

### 2. Sign-up and identity check (1:40)

| | |
|---|---|
| Who, where | B, demo phone, a **new** phone number (a team member's) |
| Action | *Create account* → code from the SMS → name and password → *Add home address* (move the pin, the address fills in) → *Start identity check*: front, back, selfie with one blink → *Upload and submit* |
| Audience sees | The SMS code arrives on the phone; the address from the map; the guided camera takes the photos by itself; "You're verified" |
| Say | "The ID is read and compared with the selfie in the background, and the ID number is stored encrypted in its own database." (FR-01, FR-02, ADR-004, ADR-014) |
| If it fails | Play the recorded video from *Start identity check*. No SMS: row *OTP SMS does not arrive* |

When it is verified, B signs out and signs in as **Sara**. A talks meanwhile: "Civic reports need a verified citizen. An SOS does not, as you will see."

### 3. A report, and the same problem reported twice (1:30)

| | |
|---|---|
| Who, where | B as Sara on the demo phone, then D as Nour on the emulator |
| Action | **Sara:** *Report a problem* → *Roads & pavement* → one photo → move the pin to spot P → *Send report*. **Nour:** same category, pin on spot P → "Same issue reported nearby" → *Upvote this report* → *Send upvote* |
| Audience sees | Sara gets her receipt at once, then "Report accepted" as a push. Nour is offered Sara's report instead of making a second one. On Mona's map the ticket has 1 upvote |
| Say | "The phone shrinks the photo and sends it straight to storage; the report goes into a queue, so the citizen never waits. The same problem within 30 metres becomes an upvote." (FR-03, FR-04, FR-05, ADR-002, ADR-003, ADR-005) |
| If it fails | Rows *Photos do not upload or show*, *Push does not arrive*, *A new report is not on the console map or in its table* |

D signs Nour out and signs in as **Omar**.

### 4. The manager triages and assigns (0:50)

| | |
|---|---|
| Who, where | C as Mona, window 2 |
| Action | *Civic map*: show the pin and its row → *Triage* → open the ticket → *Triage*, severity High → *Assign crew* → **Downtown Roads Crew**, marked "Suggested" → *Assign* |
| Audience sees | Status Submitted → Triaged → Assigned; the job appears in Omar's app |
| Say | "The system suggests the crew of the right department in the right zone; every status change is written to a history nobody can edit." (FR-09) |
| If it fails | Pictures `civic-map.png`, `triage-assign.png`. Row *A new report is not on the console map or in its table* |

### 5. The crew proves the repair (1:20)

| | |
|---|---|
| Who, where | D as Omar, emulator |
| Action | Open the job → *Start travel* → *Start work* → *Complete*. First with the position about 110 m away: take the photo and send. Then set the position back to spot P, *Retake*, send |
| Audience sees | "You are 110 m from the reported spot (limit 50 m)"; then, at the spot, the job is done |
| Say | "A repair only counts with a live photo taken within 50 metres of the report: no gallery, no fake position." (FR-10) |
| If it fails | No change of distance: send the `geo fix` command again and wait 5 seconds. Row *The app cannot reach the laptop* |

### 6. The citizen has the last word (1:20)

| | |
|---|---|
| Who, where | B as Sara, demo phone; then C as Mona |
| Action | **Sara, ticket 1:** before and after photos → *Confirm & rate* → speed 5, quality 4 → *Send rating*. **Sara, ticket 2:** *Dispute the repair* → reason → live photo → *Send dispute*. **Mona:** *Disputes* → compare the three photos → *Decide* → *Accept — reopen the job*, reason → *Save decision* |
| Audience sees | Ticket 1 is closed with two ratings. The dispute badge appears in the console (it checks every 30 seconds); ticket 2 is reopened |
| Say | "The city cannot close a job on its own word: the citizen confirms it or disputes it, and a manager decides with all three photos side by side." (FR-11, FR-12) |
| If it fails | Picture `dispute-review.png`. Badge not there yet: open *Disputes* directly. Row *Photos do not upload or show* |

B signs out and signs in as **Ali**. C brings window 1 (Dina) to the front and turns the sound up.

### 7. SOS (2:00)

| | |
|---|---|
| Who, where | B as Ali, demo phone; C as Dina, window 1 |
| Action | **Ali:** *Emergency SOS* → hold the red button for 1 second. **Dina:** open the alert → *Call citizen*; Ali answers, both say one sentence; hang up → *Acknowledge*, Ambulance, Unconscious person → *Dispatch unit*; B walks a few steps → *On scene* → *Close alert* |
| Audience sees | The alert, its sound and its marker appear at once; a real call between browser and phone; the marker follows Ali; each step appears on Ali's phone |
| Say | "Ali has no verified ID, and the SOS still works. The alert reaches the dispatcher in less than a second; we measured 16.5 milliseconds at the 95th percentile. The call runs inside our app, so the dispatcher never sees his number." (FR-06, FR-07, FR-08, FR-13, QA 5.1, ADR-006, ADR-011) |
| If it fails | No alert: row *The console shows no new alert*. Call: rows *The call rings but has no sound, or ends as "Call failed"* and *The call does not ring*; go on without the call. Picture `dispatcher-live-alert.png` |

### 8. What the city learns (0:40)

| | |
|---|---|
| Who, where | C as Mona, window 2 |
| Action | *Analytics*: the heatmap → *Response times* by crew, then by category → *Crew ratings* |
| Audience sees | Where open defects cluster, how long each crew needs, how citizens rate them |
| Say | "The same data that closes tickets shows the manager where to send people next." (FR-14) |
| If it fails | Picture `analytics.png`. The figures are up to 5 minutes old: say so if the last repair is missing |

### 9. A new department while the system runs (0:50)

| | |
|---|---|
| Who, where | C as Mona, window 2; then D as Nour or B on a phone |
| Action | *Admin* → *Departments* → *New department* `PARK_MAINT`, Park Maintenance → *Categories* → *New category* `PLAYGROUND_DAMAGE`, Damaged playground equipment, 72 hours → open a new report in the citizen app |
| Audience sees | The new problem type in the app, without any restart |
| Say | "A new department is data, not code: no deployment, no restart, and citizens see the new category within a minute." (QA 5.5, ADR-009) |
| If it fails | Not in the app yet: the list is cached for up to 60 seconds. Start step 10 and come back to the phone. The code is taken after a rehearsal: use `PARK_MAINT_2` |

### 10. The evidence (0:40)

| | |
|---|---|
| Who, where | A, slide |
| Action | Show the table below |
| Say | "We did not only build it, we measured it, with load, with faults and with attacks; all raw data is in the repository." |
| If it fails | The numbers are in this file and in `docs/m3/qa/` |

| Scenario | Target | Measured | Source |
|---|---|---|---|
| **QA 5.1** SOS receipt, p95 | < 500 ms | 15.8 ms (9.9 ms with 300 reports/min at the same time) | [`qa51`](qa/qa51/results.md) |
| **QA 5.1** alert on the dispatcher console, p95 | < 1 s | 16.5 ms (11.2 ms busy) | [`qa51`](qa/qa51/results.md) |
| **QA 5.2** 300 reports/min with a killed worker and a paused database | 0 lost, ≥ 99.9 % available | 0 lost, 100 % available, three runs of 1,501 reports | [`qa52`](qa/qa52/results.md) |
| **Faults** F1 to F4: worker, PostgreSQL, Redis, poison message | recover, 0 lost | all four passed | [`resilience`](qa/resilience/analysis.md) |
| **QA 5.3** storage, logs, database dump, gateway errors | every check passes | passed | [`qa53`](qa/qa53/results.md) |
| **QA 5.4** sign-up time, first-try rate | < 3 min, ≥ 85 % | _to be filled from P7-03_ | `qa/qa54/` |
| **QA 5.5** new department while the system runs | < 2 h, 0 restarts | _to be filled from P7-03_ | `qa/qa55/` |
| **Console end to end** in a real browser | all pass | see the result file | [`web-e2e`](qa/web-e2e/results.md) |

## Time plan

| Step | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Budget | 0:40 | 1:40 | 1:30 | 0:50 | 1:20 | 1:20 | 2:00 | 0:40 | 0:50 | 0:40 |
| Clock at the end | 0:40 | 2:20 | 3:50 | 4:40 | 6:00 | 7:20 | 9:20 | 10:00 | 10:50 | 11:30 |

**Running late?** Play the e-KYC video from the selfie on (saves 0:40), then skip step 8. Never skip step 7.

## After a rehearsal

The department and category of step 9 disappear only with a data reset ([runbook, section 5](DEMO_RUNBOOK.md#5-data)): there is no delete button for them, and the codes of step 9 can be used once per database. Then prepare ticket 2 and the map data again.
