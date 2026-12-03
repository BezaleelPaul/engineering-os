from engos import graph


def test_order_puts_prerequisites_first(env):
    ordered = graph.order(env["taxonomy"], "cs.algorithms")
    assert ordered == ["cs.discrete-mathematics", "cs.algorithms"]


def test_order_rejects_unknown(env):
    import pytest
    with pytest.raises(KeyError):
        graph.order(env["taxonomy"], "nope.nope")


def test_coverage_maps_skills_to_subdomains(env):
    cover = graph.coverage(env["conn"])
    assert "cs.algorithms" in cover
    assert cover["cs.algorithms"]["skills"] == ["algorithm-selection"]
    assert cover["cs.algorithms"]["max_level"] == 2


def test_readiness_reports_missing_prerequisite(env):
    state = graph.readiness(env["conn"], env["taxonomy"], "cs.algorithms")
    assert state["covered"] is True
    assert state["ready"] is False
    assert state["missing"] == ["cs.discrete-mathematics"]


def test_readiness_true_when_all_prerequisites_covered(env):
    state = graph.readiness(env["conn"], env["taxonomy"], "ee.circuit-fundamentals")
    assert state["ready"] is True


def test_gaps_lists_uncovered_subdomains(env):
    gaps = graph.gaps(env["conn"], env["taxonomy"])
    ids = {g["subdomain"] for g in gaps}
    assert ids == {"cs.discrete-mathematics"}


def test_gaps_filter_by_division(env):
    gaps = graph.gaps(env["conn"], env["taxonomy"], "06")
    assert gaps == []


def test_division_coverage_percentages(env):
    rows = {r["division"]: r for r in graph.division_coverage(env["conn"], env["taxonomy"])}
    assert rows["01"]["covered"] == 1
    assert rows["01"]["percent"] == 50.0
    assert rows["06"]["percent"] == 100.0


def test_unlocked(env):
    assert [s["id"] for s in graph.unlocked(env["taxonomy"], "cs.discrete-mathematics")] == ["cs.algorithms"]
