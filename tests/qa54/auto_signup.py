"""QA 5.4 automated API walkthrough of sign-up through the gateway (P7-03 scope change, no person).

    make qa54-auto ARGS="--count 8"
    uv run --project backend --with pillow python tests/qa54/auto_signup.py --count 8

Not a usability study and never a tester: it makes the calls the mobile app makes, in the app's
order, and lets ``kyc_stats.py`` measure the **server side** (sign-up duration, KYC decision time,
pipeline outcome). For each walkthrough A1..An:

1. ``POST /otp/request`` (``SIGNUP``) for the next unused session number ``+2010950000NN``;
2. reads the code from the worker log (``SMS_PROVIDER=console``, ``APP_ENV=local``: the line
   ``OTP for +20…NN: 123456``), never printing it;
3. ``POST /signup`` → ``PUT /me/address`` (a Downtown point) → ``POST /kyc/upload-urls`` →
   presigned ``PUT`` of front, back and selfie → ``POST /kyc`` (``BLINK``, completed now) →
   polls ``GET /kyc/status`` until the verdict.

Images: the committed synthetic cards ``infra/seed/sample-images/synthetic_id_{front,back}_N.png``
(cycled 1-3), converted to JPEG in memory. The repo has no synthetic face, so the "selfie" is the
card's own face box (a drawn silhouette, no real face): the pipeline is expected to reject it
(``LIVENESS_FAILED`` or ``FACE_MISMATCH``). No file is written: the images stay in memory.

Prints one line per walkthrough with status, rejection code and client-side times. Never prints or
writes a phone number, an OTP, a token, a password or a presigned URL. Local stack only (the
``qa54-auto`` target has ``require-local-stack``); the OTP gateway limit (3/min per IP) is honoured.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "infra" / "seed" / "sample-images"
PHONE_PREFIX = "+2010950000"  # the session list of PROTOCOL.md; filtered by kyc_stats.py
FACE_BOX = (40, 100, 240, 370)  # the synthetic card's face area (make_demo_card.py)
DOWNTOWN = {"lat": 30.0444, "lng": 31.2357}
OTP_SPACING_S = 21.0  # gateway otp_ip: 3 requests/min per IP
FINAL = {"VERIFIED", "REJECTED"}
IDENTITY = "/api/identity"


class WalkError(RuntimeError):
    """Safe to print: method, path, status and problem code only."""


def say(text: str) -> None:
    print(f"[{datetime.now(UTC):%H:%M:%S}] {text}", flush=True)


def jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.convert("RGB").save(out, format="JPEG", quality=90)
    return out.getvalue()


def images(n: int) -> dict[str, bytes]:
    card = 1 + (n - 1) % 3
    front = Image.open(SAMPLES / f"synthetic_id_front_{card}.png")
    back = Image.open(SAMPLES / f"synthetic_id_back_{card}.png")
    face = front.crop(FACE_BOX).resize((600, 810))
    return {"id_front": jpeg(front), "id_back": jpeg(back), "selfie": jpeg(face)}


class Walk:
    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, timeout=httpx.Timeout(15.0, connect=5.0))
        self.storage = httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))
        self.token: str | None = None
        self.last_otp = 0.0

    def call(self, method: str, path: str, *, ok: tuple[int, ...], **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        for _ in range(4):
            reply = self.http.request(method, path, headers=headers, **kwargs)
            if reply.status_code != 429:
                break
            time.sleep(float(reply.headers.get("Retry-After") or 20))
        if reply.status_code not in ok:
            code = None
            if reply.headers.get("content-type", "").startswith("application/problem+json"):
                code = reply.json().get("code")
            raise WalkError(f"{method} {path} -> {reply.status_code} {code}")
        return reply.json() if reply.content else None

    def otp_code(self, phone: str, since: str, timeout_s: float = 45) -> str:
        """The code of the console SMS line for this number (masked to ``+20…NN``)."""
        tail = re.escape(phone[-2:])
        pattern = re.compile(rf"OTP for \+20…{tail}: (\d{{6}})")
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            logs = subprocess.run(  # noqa: S603 - fixed command
                ["docker", "compose", "logs", "--no-log-prefix", "--since", since, "worker"],  # noqa: S607
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                stdin=subprocess.DEVNULL,
                check=False,
            ).stdout
            found = pattern.findall(logs)
            if found:
                return found[-1]
            time.sleep(1)
        raise WalkError("no console OTP line for this number (is SMS_PROVIDER=console?)")

    def run(self, n: int, phone: str) -> dict[str, Any]:
        self.token = None
        wait = OTP_SPACING_S - (time.monotonic() - self.last_otp)
        if wait > 0:
            time.sleep(wait)
        since = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        started = time.monotonic()
        self.last_otp = started
        otp = self.call(
            "POST",
            f"{IDENTITY}/otp/request",
            json={"phone_number": phone, "purpose": "SIGNUP"},
            ok=(202,),
        )
        code = self.otp_code(phone, since)
        tokens = self.call(
            "POST",
            f"{IDENTITY}/signup",
            json={
                "otp_id": otp["otp_id"],
                "code": code,
                "full_name": f"Auto Walkthrough {n}",
                "phone_number": phone,
                "password": f"Qa54-{secrets.token_urlsafe(12)}9",
            },
            ok=(201,),
        )
        self.token = tokens["access_token"]
        self.call(
            "PUT",
            f"{IDENTITY}/me/address",
            json={
                "home": DOWNTOWN,
                "governorate": "Cairo",
                "district": "Downtown",
                "street": "Synthetic Street",
                "building": str(n),
            },
            ok=(200,),
        )
        urls = self.call("POST", f"{IDENTITY}/kyc/upload-urls", ok=(200,))
        for doc, data in images(n).items():
            upload = urls["uploads"][doc]
            reply = self.storage.put(upload["url"], content=data, headers=upload["headers"])
            if reply.status_code != 200:
                raise WalkError(f"PUT {doc} to storage -> {reply.status_code}")
        completed = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        self.call(
            "POST",
            f"{IDENTITY}/kyc",
            json={
                "kyc_record_id": urls["kyc_record_id"],
                "liveness": {"challenge": "BLINK", "completed_at": completed},
            },
            ok=(202,),
        )
        submitted = time.monotonic()
        status: dict[str, Any] = {}
        while time.monotonic() - submitted < 120:
            status = self.call("GET", f"{IDENTITY}/kyc/status", ok=(200,))
            if status["status"] in FINAL:
                break
            time.sleep(0.5)
        return {
            "walkthrough": f"A{n}",
            "status": status.get("status"),
            "rejection_code": status.get("rejection_code"),
            "client_signup_s": round(submitted - started, 1),
            "client_decision_s": round(time.monotonic() - submitted, 1),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--first", type=int, default=1, help="first NN of +2010950000NN")
    parser.add_argument("--base-url", default="http://localhost:8080")
    args = parser.parse_args(argv)
    if not 1 <= args.first <= 99 - args.count + 1:
        parser.error("numbers run out: NN is 01..99")
    walk = Walk(args.base_url.rstrip("/"))
    say(f"QA 5.4 automated API walkthrough (not a usability study): {args.count} sign-ups")
    results, failed = [], 0
    for i in range(args.count):
        n = i + 1
        phone = f"{PHONE_PREFIX}{args.first + i:02d}"
        try:
            result = walk.run(n, phone)
        except (WalkError, httpx.HTTPError) as exc:
            failed += 1
            text = str(exc) if isinstance(exc, WalkError) else type(exc).__name__
            result = {"walkthrough": f"A{n}", "status": "error", "error": text}
        results.append(result)
        say(json.dumps(result))
    say(f"done: {args.count - failed} completed, {failed} errors")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
