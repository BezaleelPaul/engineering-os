import pytest

from engos import plan


def test_plan_puts_prerequisite_first(env):
    body = plan.build(env["conn"], env["taxonomy"], "algorithm selection")
    ids = [t["subdomain"] for t in body["tasks"]]
    assert ids == ["cs.discrete-mathematics", "cs.algorithms"]


def test_missing_skill_becomes_author_task(env):
    body = plan.build(env["conn"], env["taxonomy"], "algorithm selection")
    prereq = next(t for t in body["tasks"] if t["subdomain"] == "cs.discrete-mathematics")
    assert prereq["action"] == "author"
    assert prereq["skill"] is None
    assert "no skill" in prereq["reason"]


def test_covered_subdomain_becomes_verify_task(env):
    body = plan.build(env["conn"], env["taxonomy"], "algorithm selection")
    target = next(t for t in body["tasks"] if t["subdomain"] == "cs.algorithms")
    assert target["action"] == "verify"
    assert target["skill"] == "algorithm-selection"
    assert target["role"] == "Computer Scientist"


def test_unknown_objective_matches_nothing(env):
    body = plan.build(env["conn"], env["taxonomy"], "quantumchromodynamics")
    assert body["tasks"] == []


def test_plan_refuses_to_silently_drop_prerequisites(env):
    with pytest.raises(ValueError, match="plan needs"):
        plan.build(env["conn"], env["taxonomy"], "algorithm selection", max_tasks=1)


def test_depth_zero_is_target_only(env):
    body = plan.build(env["conn"], env["taxonomy"], "algorithm selection", depth=0)
    assert [t["subdomain"] for t in body["tasks"]] == ["cs.algorithms"]


def test_topo_subset_detects_cycle():
    taxonomy = {"divisions": [{"division": 1, "slug": "x", "title": "X", "summary": "",
                               "subdomains": [
                                   {"id": "a.x", "title": "A", "levels": {},
                                    "prerequisites": ["a.y"], "sources": []},
                                   {"id": "a.y", "title": "B", "levels": {},
                                    "prerequisites": ["a.x"], "sources": []}]}]}
    with pytest.raises(ValueError, match="cycle"):
        plan.topo_subset(taxonomy, {"a.x", "a.y"})
