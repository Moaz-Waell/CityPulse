"""Architecture conformance check for docs/m3/CONFORMANCE.md (P7-05 R7).

    uv run python tests/conformance/check_conformance.py      # from the repo root

Fails (exit 1, one line per problem) when:
  * a repository path written in backticks in a table of CONFORMANCE.md does not exist;
  * a table names an import-linter contract (`contract:<key>`) that backend/.importlinter
    does not define, or .importlinter defines a contract the document does not list;
  * an element of SAD Table 3.2 (containers) or Tables 3.4-3.6 (components) is not in the
    document.
Standard library only; reads files, changes nothing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs" / "m3" / "CONFORMANCE.md"
LINTER = REPO / "backend" / ".importlinter"
SAD = REPO / "docs" / "project" / "SAD.md"

PATH_ROOTS = ("backend/", "frontend/", "infra/", "docs/", "tests/", ".github/")
ROOT_FILES = {"compose.yaml", "compose.demo.yaml", "compose.override.yaml", "Makefile", "README.md"}
TICKS = re.compile(r"`([^`]+)`")
CONTRACT = re.compile(r"^contract:(\S+)$")
LINTER_CONTRACT = re.compile(r"^\[importlinter:contract:([^\]]+)\]", re.MULTILINE)
# SAD tables whose first column (3.2: second) holds the element names.
SAD_TABLES = {"3.2": 1, "3.4": 0, "3.5": 0, "3.6": 0}


def is_path(token: str) -> bool:
    return token in ROOT_FILES or (token.startswith(PATH_ROOTS) and " " not in token and "{" not in token)


def doc_rows(text: str) -> list[tuple[int, str]]:
    return [(n, line) for n, line in enumerate(text.splitlines(), 1) if line.lstrip().startswith("|")]


def sad_elements(sad: str) -> dict[str, list[str]]:
    """Element names per SAD table, without a trailing "(...)" note."""
    found: dict[str, list[str]] = {}
    lines = sad.splitlines()
    for table, column in SAD_TABLES.items():
        start = next((i for i, ln in enumerate(lines) if f"Table {table}:" in ln and "**" in ln), None)
        if start is None:
            found[table] = []
            continue
        names: list[str] = []
        rows = 0
        for ln in lines[start + 1 :]:
            if ln.lstrip().startswith("|"):
                rows += 1
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if rows <= 2 or len(cells) <= column:  # header + separator
                    continue
                name = re.sub(r"\s*\(.*\)$", "", cells[column]).strip()
                if name:
                    names.append(name)
            elif rows:
                break
        found[table] = names
    return found


def main() -> int:
    problems: list[str] = []
    if not DOC.exists():
        print(f"missing: {DOC.relative_to(REPO)}")
        return 1
    text = DOC.read_text(encoding="utf-8")
    linter = LINTER.read_text(encoding="utf-8")
    defined = set(LINTER_CONTRACT.findall(linter))
    named: set[str] = set()
    paths = 0

    for line_no, row in doc_rows(text):
        for token in TICKS.findall(row):
            token = token.strip()
            contract = CONTRACT.match(token)
            if contract:
                named.add(contract.group(1))
                if contract.group(1) not in defined:
                    problems.append(f"CONFORMANCE.md:{line_no}: import-linter contract not in backend/.importlinter: {contract.group(1)}")
            elif is_path(token):
                paths += 1
                if not (REPO / token.rstrip("/")).exists():
                    problems.append(f"CONFORMANCE.md:{line_no}: path not found: {token}")

    for key in sorted(defined - named):
        problems.append(f"CONFORMANCE.md: contract defined in backend/.importlinter but not listed: {key}")

    plain = text.replace("&amp;", "&")
    for table, names in sad_elements(SAD.read_text(encoding="utf-8")).items():
        if not names:
            problems.append(f"SAD.md: Table {table} not found or empty")
        for name in names:
            if name.replace("&amp;", "&") not in plain:
                problems.append(f"CONFORMANCE.md: SAD Table {table} element not covered: {name}")

    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"conformance: OK ({paths} paths, {len(named)} import-linter contracts, SAD Tables 3.2/3.4-3.6 covered)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
