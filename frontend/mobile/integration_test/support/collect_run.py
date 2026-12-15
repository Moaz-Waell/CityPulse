"""Turns one saved `flutter test integration_test/<flow>_test.dart` log into
evidence (P7-05): `docs/m3/qa/mobile-e2e/mobile-e2e-<flow>-<stamp>.json` and,
for a passed run, `screenshots/<name>.png`.

    uv run python integration_test/support/collect_run.py <log> <flow> <stamp> <exit code>

Only measurements leave the log: no ids, tokens, phone numbers or URLs.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

MOBILE = Path(__file__).resolve().parents[2]
REPO = MOBILE.parents[1]
OUT = REPO / "docs" / "m3" / "qa" / "mobile-e2e"

TIMING = re.compile(r"P7-05 TIMING flow=(\S+) (\w+)=([0-9.]+) unit=(\w+)")
APP_201 = re.compile(r"sos: (RECEIVED|ACKNOWLEDGED) answer in (\d+) ms")
CLOCK = re.compile(r"^(\d+):(\d+) \+(\d+)(?: -(\d+))?:")
SHOT = re.compile(r"P7-05 SHOT (\S+) ")


def sh(*args: str) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, check=False, cwd=REPO).stdout.strip()
    except OSError:
        return ""


def main(log_path: str, flow: str, stamp: str, exit_code: str) -> int:
    text = Path(log_path).read_text(encoding="utf-8", errors="replace")
    timings = {m.group(2): {"value": float(m.group(3)), "unit": m.group(4)} for m in TIMING.finditer(text)}
    app = APP_201.search(text)
    if app:
        timings["app_post_sos_ms"] = {"value": float(app.group(2)), "unit": "ms", "source": "app log: request -> 201 of POST /sos"}
    duration = passed = failed = 0
    for line in text.splitlines():
        m = CLOCK.match(line.strip())
        if m:
            duration = int(m.group(1)) * 60 + int(m.group(2))
            passed, failed = int(m.group(3)), int(m.group(4) or 0)
    failure = next((ln.strip() for ln in text.splitlines() if "timed out after" in ln or ln.strip().startswith("Expected:")), None)
    status = "passed" if exit_code == "0" and failed == 0 and passed > 0 else "failed"
    shots = sorted(set(SHOT.findall(text)))
    record = {
        "run": stamp,
        "flow": flow,
        "file": f"integration_test/{flow}_flow_test.dart",
        "commit": sh("git", "rev-parse", "--short", "HEAD"),
        "status": status,
        "exit_code": int(exit_code),
        "duration_s": duration,
        "timings": timings,
        "screenshots": shots,
        "failure": failure,
        "device": {
            "model": sh("adb", "shell", "getprop", "ro.product.model"),
            "android": sh("adb", "shell", "getprop", "ro.build.version.release"),
            "sdk": sh("adb", "shell", "getprop", "ro.build.version.sdk"),
            "avd": sh("adb", "shell", "getprop", "ro.boot.qemu.avd_name"),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"mobile-e2e-{flow}-{stamp}.json"
    out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{out.relative_to(REPO)}: {status}, {duration} s, {json.dumps({k: v['value'] for k, v in timings.items()})}")
    if status == "passed" and shots:
        subprocess.run([sys.executable, str(Path(__file__).with_name("extract_screenshots.py")), log_path, str(OUT / "screenshots")], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
