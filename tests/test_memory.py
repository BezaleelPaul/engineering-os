import pytest

from engos import memory


def test_add_hypothesis(env):
    rid = memory.add(env["conn"], title="Power rail sag", claim="12V rail sags under load",
                     evidence=2, project="board-a", tags=["power"])
    row = memory.show(env["conn"], rid)
    assert row["status"] == "hypothesis"
    assert row["evidence_name"] == "reference"
    assert row["tags"] == ["power"]


def test_verified_requires_evidence_floor(env):
    with pytest.raises(memory.EvidenceError):
        memory.add(env["conn"], title="T", claim="C", evidence=2, status="verified")


def test_verified_allowed_at_reproduction(env):
    rid = memory.add(env["conn"], title="T", claim="C", evidence=4, status="verified")
    assert memory.show(env["conn"], rid)["status"] == "verified"


def test_force_records_the_override(env):
    rid = memory.add(env["conn"], title="T", claim="C", evidence=2,
                     status="verified", force=True)
    assert "forced" in memory.show(env["conn"], rid)["claim"]


def test_invalid_evidence_and_status(env):
    with pytest.raises(memory.EvidenceError):
        memory.add(env["conn"], title="T", claim="C", evidence=9)
    with pytest.raises(memory.EvidenceError):
        memory.add(env["conn"], title="T", claim="C", evidence=1, status="maybe")


def test_search_filters_by_evidence(env):
    memory.add(env["conn"], title="A", claim="routing causes reflections", evidence=2)
    memory.add(env["conn"], title="B", claim="routing measured at 3.2 dB", evidence=5,
               status="verified")
    assert len(memory.search(env["conn"], "routing")) == 2
    assert len(memory.search(env["conn"], "routing", min_evidence=4)) == 1
    assert memory.search(env["conn"], "routing", min_evidence=4)[0]["title"] == "B"


def test_list_by_project(env):
    memory.add(env["conn"], title="A", claim="c", evidence=1, project="p1")
    memory.add(env["conn"], title="B", claim="c", evidence=1, project="p2")
    assert [r["title"] for r in memory.list_records(env["conn"], project="p1")] == ["A"]
