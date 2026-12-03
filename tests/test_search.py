from engos import search


def test_query_builder_handles_punctuation():
    assert search.build_query("RTL latch, verilog!") == "rtl* OR latch* OR verilog*"
    assert search.build_query("   ") is None
    assert search.build_query("a") is None


def test_search_finds_skill(env):
    hits = search.search(env["conn"], "capability")
    assert {h["ref"] for h in hits} >= {"algorithm-selection", "circuit-analysis"}


def test_search_kind_filter(env):
    hits = search.search(env["conn"], "divider", kind="subdomain")
    assert hits and all(h["kind"] == "subdomain" for h in hits)
    assert hits[0]["ref"] == "ee.circuit-fundamentals"


def test_search_returns_snippet(env):
    hits = search.search(env["conn"], "divider")
    assert "[" in hits[0]["snippet"] or "…" in hits[0]["snippet"]


def test_no_match_is_empty(env):
    assert search.search(env["conn"], "quantumchromodynamics") == []


def test_search_skills_joins_metadata(env):
    hits = search.search_skills(env["conn"], "algorithm")
    assert hits[0]["ref"] == "algorithm-selection"
    assert hits[0]["level"] == 2
    assert hits[0]["division"] == "01-computer-science"
