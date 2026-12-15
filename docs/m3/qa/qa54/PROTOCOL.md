# QA 5.4 — Sign-up usability session protocol (P7-03 R4)

The facilitator follows this text word for word, once per tester. One tester at a time. Target 8 testers, minimum 5. If fewer than 5 sessions happen, the number is reported as it is: no tester is ever simulated.

## 1. Roles

| Role | Who | Does |
|---|---|---|
| Facilitator | Moaz | Prepares the device and the card, reads the consent and task text, reads the OTP aloud, runs the stopwatch, says nothing else |
| Tester | P1..Pn (friends or family preferred, not team members) | Signs up in the app alone |
| Note taker | Shahd or the facilitator | Fills one row of `sessions.csv`: retakes, help given, ease score, notes |

Testers are written as **P1..Pn only**, in session order. No real name, phone number, photo, age or other detail of a tester goes into any file, chat or screenshot.

## 2. Set-up (once, before the first session)

1. **Local stack with the console SMS provider only.** No `make demo` and no SMS gateway phone, so no real SMS can be sent to the session numbers. From the repo root: `printf 'reset\n' | make reset && make smoke`. The OTP is printed by the worker (`make logs s=worker`, line `OTP for … : NNNNNN`, local only, CLAUDE.md §9).
2. `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000` (the default). Device: the `citypulse_pixel` emulator with the laptop webcam as the back and front camera, or an Android phone over USB. Run `make android-ports` (`adb reverse` for 8080 and 9000), then start the app with `--dart-define-from-file=env/local.json`. Use the same device for every tester if possible, and write it in the `device` column.
3. **Session numbers.** Prepare on paper (never in the repo) a list `+2010950000NN`, NN = 01, 02, …: one unused number per tester, never the tester's own number. `make qa54-stats` counts only numbers that start with `+2010950000`.
4. Note the UTC start time of the first session (for `--since`): `date -u +%Y-%m-%dT%H:%M:%SZ`.
5. Nothing else runs on the laptop during a session: no load test, no e2e suite (CLAUDE.md §17).

## 3. Before each session

1. Ask the tester for one front-facing photo of their face, or take it on the laptop. Save it only under `local/kyc-demo/` (gitignored).
2. Generate the tester's synthetic card (CLAUDE.md §12, `backend/packages/worker/tools/make_demo_card.py`). From the repo root in Git Bash:

   ```bash
   MSYS_NO_PATHCONV=1 docker run --rm --network none \
     -v "$(pwd -W)/backend/packages/worker:/work/worker:ro" \
     -v "$(pwd -W)/local:/work/local" \
     cp-cv-315 python /work/worker/tools/make_demo_card.py \
       --face /work/local/kyc-demo/<photo>.jpg --out /work/local/kyc-demo
   ```

   The image `cp-cv-315` is built once (the command is in the tool's docstring). The output is `demo_front.png` and `demo_back.png`. The card shows an invented name, an invented National ID number and "SYNTHETIC TEST CARD". The tool prints file names only.
3. Show the card **printed** (one sheet, cut to card size) **or on a second screen** (a tablet or phone at full brightness, flat). Write which in `notes`.
4. Reset the app: uninstall and reinstall it, or clear its data, so it opens on the **Sign in** screen.
5. Give the tester a slip with the session number for this session (one NN from the list).

## 4. Consent (read aloud, then ask "Do you agree?")

> "Thank you for helping. We are testing how easy it is to create an account in our student project app, CityPulse. We test the app, not you.
> We record only: how long the task takes, whether it worked on the first try, how many times you retook a photo, whether you needed help, and one score from 1 to 7 for how easy it was. We do not record your name, your phone number or anything else about you. You will appear in our report as a code like 'P3'.
> We will make a fake ID card with your face on it. The card and your photo stay on this laptop only and are deleted right after this session; you can watch us delete them.
> You can stop at any time without giving a reason. Do you agree?"

If the tester does not agree: no session, nothing is written, delete the photo at once.

## 5. Task wording (read aloud exactly, then hand over the device)

> "Please create a CityPulse account with the phone number on this slip, as if this card were your ID card. Use the name printed on the card. When the app asks for a code, I will read it to you. Pin any address you like as your home address. Then do the identity check with this card and a selfie. Tell me when you think you are done. Please do it the way you would at home; I can't help you with the steps."

## 6. During the session

- **Stopwatch start:** when the tester receives the device, the app open on the **Sign in** screen.
- **Stopwatch stop:** when the **Identity check** status screen shows "We're checking your ID…" (the KYC submission was sent). Write the seconds in `stopwatch_s`. The server measures its own duration (first OTP request → KYC submitted); the stopwatch is the human view.
- The facilitator **may say only**:
  - "Please continue." (at most once a minute, when the tester stops and looks up);
  - the 6-digit code, read from `make logs s=worker` when the tester asks for it or reaches the code screen;
  - "That is up to you." (answer to any question about the steps).
- The facilitator **must not**: point at the screen, name a button, explain the card overlay, the blink or any error message, or touch the device. If the tester is stuck for 3 minutes or asks to stop, give the smallest hint needed and write it in `help_given` (`y: <what was said>`); the session continues and counts.
- **Retakes** inside the capture screens (front, back, selfie) are allowed. The note taker counts them in `retakes_front`, `retakes_back` and `retakes_selfie`.
- If the identity check is **rejected**, the tester may try again (the app offers it). The first try decides the first-try measure; the retry is noted in `notes`.

## 7. Ease question (after the stopwatch stops; read aloud)

> "Overall, this task was … 1 very difficult, 2, 3, 4, 5, 6, 7 very easy. Which number?"

Write the number in `ease_1_7`. Do not ask why; if the tester explains on their own, write a short neutral summary in `notes` without names or personal details.

## 8. After the session (always, also after a stopped session)

1. Delete the card files and the face photo, with the tester watching:
   `rm -f local/kyc-demo/demo_front.png local/kyc-demo/demo_back.png local/kyc-demo/<photo>.jpg`
2. Check that nothing remains of this tester: `ls local/kyc-demo/`. If the photo was taken with another device, delete it there too.
3. Write `cards_deleted = y` in the sheet only after step 2.
4. Remove the slip; cross the number off the list. Never reuse a number.
5. Next tester: go back to section 3. Do **not** reset the stack between sessions (the statistics read every session in the window).

## 9. After the last session

1. `make qa54-stats ARGS="--since <start of the first session, UTC> --sheet docs/m3/qa/qa54/sessions.csv"` → one verdict line and `docs/m3/qa/qa54/qa54-<stamp>.json`.
2. `uv run --with matplotlib python tests/qa54/plot_qa54.py` → `docs/m3/qa/qa54/graphs/`.
3. Paste the verdict line to the agent. Check `sessions.csv` contains only P1..Pn and no name, number or photo before it is committed.
4. Destroy the paper list of session numbers.

## 10. Sheet columns (`sessions-template.csv` → copy to `sessions.csv`)

| Column | Value |
|---|---|
| `pseudonym` | `P1`, `P2`, … in session order (must match the order of the first OTP requests) |
| `date_utc` | `2026-12-16 10:05` (UTC, minutes) |
| `device` | `citypulse_pixel + webcam` or `Android phone (model)` |
| `sms_mode` | `console (facilitator read code)` |
| `stopwatch_s` | seconds, whole number |
| `retakes_front`, `retakes_back`, `retakes_selfie` | counts |
| `help_given` | `n`, or `y: <what was said>` |
| `ease_1_7` | 1–7 |
| `cards_deleted` | `y` once section 8 is done |
| `notes` | card printed or on a screen; retries; anything that slowed the tester down; never a name or number |
