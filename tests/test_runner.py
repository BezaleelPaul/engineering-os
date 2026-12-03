import pytest

from engos import runner


def test_runs_python_tool(env):
    result = runner.run(env["conn"], "algorithm-selection", "calc.py", ["2", "3"])
    assert result.ok
    assert result.output == "5"
    assert len(result.digest) == 64


def test_runs_shell_tool(env):
    result = runner.run(env["conn"], "circuit-analysis", "hello.sh", ["world"])
    assert result.ok
    assert "hello world" in result.output


def test_records_every_run(env):
    runner.run(env["conn"], "algorithm-selection", "calc.py", ["1", "1"])
    runs = runner.recent_runs(env["conn"])
    assert runs and runs[0]["skill"] == "algorithm-selection"
    assert runs[0]["exit_code"] == 0


def test_refuses_unknown_skill(env):
    with pytest.raises(runner.SandboxError, match="unknown skill"):
        runner.run(env["conn"], "nope", "calc.py")


def test_refuses_path_traversal(env):
    with pytest.raises(runner.SandboxError):
        runner.run(env["conn"], "algorithm-selection", "../../../etc/passwd")


def test_refuses_disallowed_suffix(env):
    (env["catalog"] / "01-computer-science" / "algorithm-selection" / "tools" / "evil.exe").write_text("x")
    from engos import registry
    registry.index(env["conn"], [env["catalog"]], env["taxonomy_path"])
    with pytest.raises(runner.SandboxError, match="only"):
        runner.run(env["conn"], "algorithm-selection", "evil.exe")


def test_refuses_tool_outside_tools_dir(env):
    skill = env["catalog"] / "01-computer-science" / "algorithm-selection"
    (skill / "outside.py").write_text("print(1)")
    with pytest.raises(runner.SandboxError):
        runner.run(env["conn"], "algorithm-selection", "../outside.py")


def test_failure_exit_code_is_reported(env):
    skill = env["catalog"] / "01-computer-science" / "algorithm-selection"
    (skill / "tools" / "fail.py").write_text("raise SystemExit(3)")
    result = runner.run(env["conn"], "algorithm-selection", "fail.py")
    assert not result.ok
    assert result.exit_code == 3
