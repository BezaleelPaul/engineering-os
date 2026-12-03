import json

from engos import cli


def base(env):
    return ["--db", str(env["db"]), "--catalog", str(env["catalog"]),
            "--taxonomy", str(env["taxonomy_path"])]


def test_search_command(env, capsys):
    assert cli.main(base(env) + ["search", "divider"]) == 0
    out = capsys.readouterr().out
    assert "ee.circuit-fundamentals" in out


def test_stats_command(env, capsys):
    assert cli.main(base(env) + ["stats"]) == 0
    out = capsys.readouterr().out
    assert "skills indexed" in out
    assert "Computer Science" in out


def test_path_command(env, capsys):
    assert cli.main(base(env) + ["path", "cs.algorithms"]) == 0
    out = capsys.readouterr().out
    assert out.index("cs.discrete-mathematics") < out.index("cs.algorithms")


def test_ready_exit_code(env):
    assert cli.main(base(env) + ["ready", "cs.algorithms"]) == 1
    assert cli.main(base(env) + ["ready", "ee.circuit-fundamentals"]) == 0


def test_team_json(env, capsys):
    assert cli.main(base(env) + ["team", "algorithm", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["roles"][0]["role"] == "Computer Scientist"


def test_run_command(env, capsys):
    code = cli.main(base(env) + ["run", "algorithm-selection", "calc.py", "4", "5"])
    assert code == 0
    assert "9" in capsys.readouterr().out


def test_run_refusal_exit_code(env):
    assert cli.main(base(env) + ["run", "algorithm-selection", "../x.py"]) == 2


def test_record_guard_exit_code(env):
    code = cli.main(base(env) + ["record", "add", "--title", "T", "--claim", "C",
                                 "--evidence", "2", "--status", "verified"])
    assert code == 2


def test_record_add_then_search(env, capsys):
    assert cli.main(base(env) + ["record", "add", "--title", "Thermal", "--claim",
                                 "vrm overheats at 40C", "--evidence", "4",
                                 "--status", "verified", "--project", "board"]) == 0
    capsys.readouterr()
    assert cli.main(base(env) + ["record", "search", "--query", "overheats"]) == 0
    assert "Thermal" in capsys.readouterr().out


def test_plan_command(env, capsys):
    assert cli.main(base(env) + ["plan", "algorithm"]) == 0
    out = capsys.readouterr().out
    assert "GAP" in out and "verify" in out


def test_project_lifecycle_commands(env, capsys):
    assert cli.main(base(env) + ["start", "circuit divider", "--name", "cli-proj"]) == 0
    capsys.readouterr()
    assert cli.main(base(env) + ["status", "--project", "1"]) == 0
    assert "circuit-analysis" in capsys.readouterr().out
    assert cli.main(base(env) + ["work", "--project", "1", "--limit", "1"]) == 0
    capsys.readouterr()
    assert cli.main(base(env) + ["report", "--project", "1"]) == 0
    assert "# Project 1" in capsys.readouterr().out
    assert cli.main(base(env) + ["projects"]) == 0
    assert "cli-proj" in capsys.readouterr().out


def test_start_unknown_objective_fails(env):
    assert cli.main(base(env) + ["start", "quantumchromodynamics", "--name", "x"]) == 1
