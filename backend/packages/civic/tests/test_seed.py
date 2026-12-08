"""Deterministic civic seed (P1-02 R5/R6): idempotent, sequences reset, valid zones."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from civic.seed import load_manifest, main

ADMIN = "postgres"
DB = "citypulse_db"
EXPECTED = {"departments": 5, "categories": 5, "zones": 4, "crews": 5, "crew_members": 5}
COUNTS = (
    "SELECT (SELECT count(*) FROM civic.departments), (SELECT count(*) FROM civic.categories), "
    "(SELECT count(*) FROM civic.zones), (SELECT count(*) FROM civic.crews), "
    "(SELECT count(*) FROM civic.crew_members)"
)


# ---------------------------------------------------------------- manifest only (no Docker)
def test_manifest_matches_the_task(manifest_path: Path) -> None:
    manifest = load_manifest(manifest_path)
    assert [(d.id, d.code) for d in manifest.departments] == [
        (1, "ROADS"),
        (2, "LIGHTING"),
        (3, "WATER"),
        (4, "WASTE"),
        (5, "PARKS"),
    ]
    assert [
        (c.id, c.department_id, c.code, c.name, c.sla_hours, c.sort_order)
        for c in manifest.categories
    ] == [
        (1, 1, "ROADS_PAVEMENT", "Roads & Pavement", 72, 1),
        (2, 2, "STREET_LIGHTING", "Street Lighting", 48, 2),
        (3, 3, "WATER_SEWAGE", "Water & Sewage", 24, 3),
        (4, 4, "WASTE_MANAGEMENT", "Waste Management", 24, 4),
        (5, 5, "PARKS_PUBLIC", "Parks & Public Property", 96, 5),
    ]
    assert [(z.id, z.name) for z in manifest.zones] == [
        (1, "Downtown"),
        (2, "Zamalek"),
        (3, "Garden City"),
        (4, "Dokki"),
    ]
    roles = sorted(u.role for u in manifest.users)
    assert roles == ["CITIZEN"] * 3 + ["DISPATCHER"] * 2 + ["MANAGER"] + ["WORKER"] * 5
    citizens = sorted(u.kyc_status for u in manifest.users if u.role == "CITIZEN")
    assert citizens == ["UNVERIFIED", "VERIFIED", "VERIFIED"]
    assert sorted(c.department_id for c in manifest.crews) == [1, 2, 3, 4, 5]
    assert {c.zone_id for c in manifest.crews} == {1, 2, 3, 4}
    workers = {u.id for u in manifest.users if u.role == "WORKER"}
    assert {m.user_id for m in manifest.crew_members} == workers
    assert sorted(m.crew_id for m in manifest.crew_members if m.is_lead) == [1, 2, 3, 4, 5]


def test_manifest_has_no_secrets_or_real_numbers(manifest_path: Path) -> None:
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    for user in raw["users"]:  # identity reads these: no password or hash field at all
        assert set(user) == {"id", "full_name", "phone_number", "role", "kyc_status"}
    phones = [u["phone_number"] for u in raw["users"]]
    assert all(p.startswith("+2010000000") and len(p) == 13 for p in phones)


def test_manifest_rejects_a_crew_member_who_is_not_a_worker(
    manifest_path: Path, tmp_path: Path
) -> None:
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    citizen = next(u["id"] for u in raw["users"] if u["role"] == "CITIZEN")
    raw["crew_members"][0]["user_id"] = citizen
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValidationError, match="not a WORKER"):
        load_manifest(bad)


# ---------------------------------------------------------------- against PostGIS
def _seed(server: Any, manifest_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any) -> str:
    for key, value in server.env(ADMIN, DB).items():
        monkeypatch.setenv(key, value)
    assert main(["--manifest", str(manifest_path)]) == 0
    return str(capsys.readouterr().out)


def test_seed_twice_gives_the_same_rows(
    db: Any, manifest_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _seed(db, manifest_path, monkeypatch, capsys)
    first = db.run(COUNTS)
    second_out = _seed(db, manifest_path, monkeypatch, capsys)
    assert db.run(COUNTS) == first == [tuple(EXPECTED.values())]
    for table, count in EXPECTED.items():
        assert f"civic.{table}: {count} rows (0 inserted)" in second_out
    assert "+20" not in second_out  # never prints phone numbers


def test_reseed_keeps_a_managers_edits(
    db: Any, manifest_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """QA 5.5: runtime config edits survive the seed that runs on every `compose up`."""
    _seed(db, manifest_path, monkeypatch, capsys)
    edits = (
        "UPDATE civic.categories SET name = 'Parks', sla_hours = 12, is_active = false "
        "WHERE id = 5",
        "UPDATE civic.departments SET name = 'Roads & Bridges' WHERE id = 1",
        "UPDATE civic.crew_members SET is_lead = false WHERE crew_id = 2",
    )
    revert = (
        "UPDATE civic.categories SET name = 'Parks & Public Property', sla_hours = 96, "
        "is_active = true WHERE id = 5",
        "UPDATE civic.departments SET name = 'Roads' WHERE id = 1",
        "UPDATE civic.crew_members SET is_lead = true WHERE crew_id = 2",
    )
    db.run(*edits, commit=True)
    try:
        out = _seed(db, manifest_path, monkeypatch, capsys)
        assert "civic.categories: 5 rows (0 inserted)" in out
        assert db.run("SELECT name, sla_hours, is_active FROM civic.categories WHERE id = 5") == [
            ("Parks", 12, False)
        ]
        assert db.run("SELECT name FROM civic.departments WHERE id = 1") == [("Roads & Bridges",)]
        assert db.run("SELECT is_lead FROM civic.crew_members WHERE crew_id = 2") == [(False,)]
    finally:
        db.run(*revert, commit=True)


def test_reseed_inserts_only_missing_rows(
    db: Any, manifest_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _seed(db, manifest_path, monkeypatch, capsys)
    db.run("DELETE FROM civic.crew_members WHERE crew_id = 3", commit=True)
    out = _seed(db, manifest_path, monkeypatch, capsys)
    assert "civic.crew_members: 5 rows (1 inserted)" in out
    assert "civic.crews: 5 rows (0 inserted)" in out


def test_identity_sequences_continue_after_the_seed(seeded: Any) -> None:
    """A manager's INSERT (as civic_svc, no explicit id) must not collide with the fixed ids."""
    rows = seeded.run(
        "INSERT INTO departments (code, name) VALUES ('TEST_DEPT', 'Test') RETURNING id",
        login="civic_svc",
    )
    assert rows == [(6,)]
    rows = seeded.run(
        "INSERT INTO zones (name, boundary) VALUES "
        "('Test', 'SRID=4326;POLYGON((31.1 30.1, 31.11 30.1, 31.11 30.11, 31.1 30.1))') "
        "RETURNING id",
        login="civic_svc",
    )
    assert rows == [(5,)]


def test_zones_are_valid_and_do_not_overlap(seeded: Any) -> None:
    assert seeded.run("SELECT id FROM civic.zones WHERE NOT ST_IsValid(boundary::geometry)") == []
    # On geometry, not geography: geography edges are geodesic, so two rectangles that share a
    # latitude edge with different end points can overlap by a few centimetres. Interiors must
    # not intersect (touching edges are allowed: Garden City/Downtown, Dokki/Zamalek).
    overlapping = seeded.run(
        "SELECT a.id, b.id FROM civic.zones a JOIN civic.zones b ON a.id < b.id "
        "WHERE ST_Relate(a.boundary::geometry, b.boundary::geometry, 'T********')"
    )
    assert overlapping == []


def test_seeded_point_lies_in_downtown(seeded: Any) -> None:
    rows = seeded.run(
        "SELECT id FROM civic.zones "
        "WHERE ST_Within(ST_SetSRID(ST_MakePoint(31.2357, 30.0444), 4326), boundary::geometry)"
    )
    assert rows == [(1,)]
