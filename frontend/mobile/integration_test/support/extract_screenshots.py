"""Rebuilds the integration-test screenshots from a saved `flutter test` log.

    flutter test integration_test/<file>.dart ... > run.log 2>&1
    uv run python integration_test/support/extract_screenshots.py run.log <out dir>

Each `P7-05 SHOT <name> <i>/<n> <base64>` line is one chunk; a screenshot
with a missing chunk is reported and not written.
"""

import base64
import re
import sys
from pathlib import Path

LINE = re.compile(r"P7-05 SHOT (\S+) (\d+)/(\d+) ([A-Za-z0-9+/=]+)")


def main(log: str, out: str) -> int:
    shots: dict[str, dict[int, str]] = {}
    totals: dict[str, int] = {}
    for line in Path(log).read_text(encoding="utf-8", errors="replace").splitlines():
        m = LINE.search(line)
        if m:
            name, i, n, chunk = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
            shots.setdefault(name, {})[i] = chunk
            totals[name] = n
    Path(out).mkdir(parents=True, exist_ok=True)
    bad = 0
    for name, chunks in shots.items():
        if len(chunks) != totals[name]:
            print(f"{name}: {len(chunks)} of {totals[name]} chunks, not written")
            bad += 1
            continue
        data = base64.b64decode("".join(chunks[i] for i in range(1, totals[name] + 1)))
        (Path(out) / f"{name}.png").write_bytes(data)
        print(f"{name}.png: {len(data)} bytes")
    return 1 if bad or not shots else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
