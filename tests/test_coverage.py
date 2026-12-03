"""Tests for coverage accounting: authored, scaffolded, missing and conflicts."""
from pathlib import Path

from engos import coverage


def test_counts_authored_and_scaffolded(env, tmp_path):
    scaffold_dir = tmp_path / "scaffolds"
    scaffold_dir.mkdir()
    (scaffold_dir / "cs.discrete-mathematics.md").write_text("---\nstatus: scaffold\n---\n")
    data = coverage.report(env["conn"], env["taxonomy"], scaffold_dir)
    totals = data["totals"]
    assert totals["subdomains"] == 3
    assert totals["authored"] == 2       # cs.algorithms, ee.circuit-fundamentals
    assert totals["scaffolded"] == 1     # cs.discrete-mathematics
    assert totals["missing"] == 0
    assert data["represented_percent"] == 100.0
    assert data["executable_percent"] == 66.7


def test_missing_when_no_scaffold(env, tmp_path):
    scaffold_dir = tmp_path / "scaffolds"
    scaffold_dir.mkdir()
    data = coverage.report(env["conn"], env["taxonomy"], scaffold_dir)
    assert data["totals"]["missing"] == 1
    assert data["represented_percent"] == 66.7


def test_conflict_detected(env, tmp_path):
    scaffold_dir = tmp_path / "scaffolds"
    scaffold_dir.mkdir()
    (scaffold_dir / "cs.algorithms.md").write_text("---\nstatus: scaffold\n---\n")
    data = coverage.report(env["conn"], env["taxonomy"], scaffold_dir)
    assert data["conflicts"] == ["cs.algorithms"]


def test_missing_scaffold_dir_is_not_an_error(env, tmp_path):
    data = coverage.report(env["conn"], env["taxonomy"], tmp_path / "does-not-exist")
    assert data["totals"]["scaffolded"] == 0
    assert data["totals"]["missing"] == 1


def test_rows_cover_every_division(env, tmp_path):
    data = coverage.report(env["conn"], env["taxonomy"], tmp_path)
    assert [r["division"] for r in data["rows"]] == ["01", "06"]
    for row in data["rows"]:
        assert row["authored"] + row["scaffolded"] + row["missing"] == row["subdomains"]
