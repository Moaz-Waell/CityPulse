"""Export each service's OpenAPI 3.1 document to ``docs/api/openapi-<service>.json``.

Usage (from ``backend/``)::

    uv run python scripts/export_openapi.py           # write the files
    uv run python scripts/export_openapi.py --check   # exit 1 if a committed file is stale (CI)

Output is deterministic (2-space indent, LF line endings, trailing newline). ``--check`` ignores
CRLF/LF differences so a Windows checkout with ``core.autocrlf`` does not report false drift.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

SERVICES = ("identity", "civic", "emergency")
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "docs" / "api"


def render(service: str) -> str:
    module = importlib.import_module(f"{service}.main")
    app = module.create_app()
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="fail if committed files are stale")
    args = parser.parse_args(argv)

    stale: list[str] = []
    for service in SERVICES:
        path = OUT_DIR / f"openapi-{service}.json"
        expected = render(service)
        if args.check:
            current = path.read_text(encoding="utf-8") if path.exists() else None
            if current is None or current.replace("\r\n", "\n") != expected:
                stale.append(path.relative_to(REPO_ROOT).as_posix())
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected.encode("utf-8"))
            print(f"wrote {path.relative_to(REPO_ROOT).as_posix()}")

    if stale:
        print("Stale OpenAPI files; run: python scripts/export_openapi.py", file=sys.stderr)
        for name in stale:
            print(f"  {name}", file=sys.stderr)
        return 1
    if args.check:
        print(f"OpenAPI files up to date: {', '.join(SERVICES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
