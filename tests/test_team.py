from engos import team


def test_assembles_role_from_division(env):
    result = team.assemble(env["conn"], env["taxonomy"], "algorithm capability", limit=2)
    roles = {r["role"]: r for r in result["roles"]}
    assert "Computer Scientist" in roles
    assert roles["Computer Scientist"]["skills"][0]["id"] == "algorithm-selection"


def test_reports_prerequisite_gaps(env):
    result = team.assemble(env["conn"], env["taxonomy"], "algorithm capability", limit=2)
    role = next(r for r in result["roles"] if r["role"] == "Computer Scientist")
    assert role["gaps"] == [{"subdomain": "cs.algorithms",
                             "missing": ["cs.discrete-mathematics"]}]


def test_no_match_returns_empty(env):
    result = team.assemble(env["conn"], env["taxonomy"], "quantumchromodynamics")
    assert result["roles"] == []
    assert "no matching" in result["note"]


def test_roles_are_grouped_not_duplicated(env):
    result = team.assemble(env["conn"], env["taxonomy"], "capability divider", limit=4)
    names = [r["role"] for r in result["roles"]]
    assert len(names) == len(set(names))


def test_role_lookup_fallback():
    assert team.role_for("07") == "Electronics Engineer"
    assert team.role_for(None) == "Engineer"
