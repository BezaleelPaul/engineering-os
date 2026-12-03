import pytest

from engos import memory, orchestrator, project, registry

PASS = "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"
FAIL = "import unittest\nclass T(unittest.TestCase):\n    def test_seeded(self):\n        self.fail('seeded defect')\n"


def make_orch(env):
    return orchestrator.Orchestrator(env["conn"], env["taxonomy"])


def test_full_happy_path_verifies_and_remembers(env, skill_factory):
    skill_factory(env, "01-computer-science", "discrete-math-basics",
                  ["cs.discrete-mathematics"], tests=PASS)
    skill_factory(env, "01-computer-science", "algorithm-selection",
                  ["cs.algorithms"], tests=PASS)
    orch = make_orch(env)
    pid = orch.start("happy", "algorithm selection")
    result = orch.work(pid, limit=5)
    assert result["status"] == "verified"
    assert [s["status"] for s in result["steps"] if s["status"] != "idle"] == ["verified", "verified"]

    rows = {t["subdomain"]: t for t in project.tasks(env["conn"], pid)}
    assert rows["cs.algorithms"]["status"] == "verified"
    assert rows["cs.algorithms"]["result_json"]

    records = memory.list_records(env["conn"], project="happy", status="verified")
    assert len(records) == 2
    assert all(r["evidence"] == 4 for r in records)
    assert all(r["artifact"] for r in records)


def test_failed_acceptance_fails_project(env, skill_factory):
    skill_dir = env["catalog"] / "06-electrical-engineering" / "circuit-analysis"
    (skill_dir / "tests").mkdir()
    (skill_dir / "tests" / "test_acceptance.py").write_text(FAIL)
    registry.index(env["conn"], [env["catalog"]], env["taxonomy_path"])

    orch = make_orch(env)
    pid = orch.start("failing", "circuit divider")
    result = orch.step(pid)
    assert result.status == "failed"
    assert result.exit_code != 0
    proj = project.get(env["conn"], pid)
    assert proj["status"] == "failed"

    records = memory.list_records(env["conn"], project="failing")
    assert records[0]["status"] == "hypothesis"
    assert records[0]["evidence"] == 3
    assert "do not rely" in records[0]["claim"]


def test_skill_without_tests_is_blocked(env):
    orch = make_orch(env)
    pid = orch.start("notests", "circuit divider")
    result = orch.step(pid)
    assert result.status == "blocked"
    assert "no tests" in result.reason
    assert project.get(env["conn"], pid)["status"] == "partial"


def test_unverified_prerequisite_blocks_dependant(env):
    orch = make_orch(env)
    pid = orch.start("blocked", "algorithm selection")
    result = orch.step(pid)
    # the only pending task is cs.algorithms; its prerequisite is an unverified gap
    assert result.status == "blocked"
    assert "cs.discrete-mathematics" in result.reason


def test_start_records_gaps_as_hypotheses(env):
    orch = make_orch(env)
    pid = orch.start("gaps", "algorithm selection")
    records = memory.list_records(env["conn"], project="gaps", status="hypothesis")
    assert len(records) == 1
    assert records[0]["title"].startswith("Capability gap: cs.discrete-mathematics")
    assert records[0]["evidence"] == 2


def test_unknown_objective_raises(env):
    with pytest.raises(ValueError, match="did not match"):
        make_orch(env).start("nope", "quantumchromodynamics")


def test_duplicate_project_name_rejected(env):
    orch = make_orch(env)
    orch.start("dup", "circuit divider")
    with pytest.raises(Exception):
        orch.start("dup", "circuit divider")


def test_work_stops_when_no_pending(env):
    orch = make_orch(env)
    pid = orch.start("idle", "circuit divider")
    first = orch.work(pid, limit=1)
    second = orch.work(pid, limit=3)
    assert second["steps"][0]["status"] == "idle"
    assert first["status"] in {"partial", "verified", "failed"}


def test_report_shape(env):
    orch = make_orch(env)
    pid = orch.start("report", "circuit divider")
    body = orch.report(pid)
    assert body["id"] == pid
    assert body["objective"].startswith("circuit")
    assert body["tasks"][0]["subdomain"] == "ee.circuit-fundamentals"


def test_covered_but_out_of_plan_prereq_is_assumed_not_blocking(env, skill_factory):
    skill_factory(env, "01-computer-science", "discrete-math-basics",
                  ["cs.discrete-mathematics"], tests=PASS)
    skill_factory(env, "01-computer-science", "algorithm-selection",
                  ["cs.algorithms"], tests=PASS)
    orch = make_orch(env)
    pid = orch.start("assumed", "algorithm selection", depth=0)
    result = orch.step(pid)
    assert result.status == "verified"
    assert project.get(env["conn"], pid)["status"] == "partial"
    record = memory.list_records(env["conn"], project="assumed", status="verified")[0]
    assert "assumed prerequisites" in record["claim"]
    task = project.tasks(env["conn"], pid)[0]
    assert "cs.discrete-mathematics" in task["result_json"]


def test_uncovered_out_of_plan_prereq_blocks(env):
    orch = make_orch(env)
    pid = orch.start("blocked2", "algorithm selection", depth=0)
    result = orch.step(pid)
    assert result.status == "blocked"
    assert "missing prerequisite skills" in result.reason
    assert "cs.discrete-mathematics" in result.reason
