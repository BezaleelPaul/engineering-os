from pathlib import Path

from engos import registry


def test_discover_finds_skills_and_ignores_other_dirs(env):
    skills = registry.discover([env["catalog"]])
    ids = [s["id"] for s in skills]
    assert ids == ["algorithm-selection", "circuit-analysis"]


def test_index_populates_tables(env):
    conn = env["conn"]
    assert conn.execute("SELECT count(*) c FROM skills").fetchone()["c"] == 2
    assert conn.execute("SELECT count(*) c FROM subdomains").fetchone()["c"] == 3
    row = conn.execute("SELECT * FROM skills WHERE id='algorithm-selection'").fetchone()
    assert row["division"] == "01-computer-science"
    assert row["level"] == 2
    assert row["status"] == "active"
    assert row["taxonomy"] == "cs.algorithms"


def test_reindex_is_idempotent(env):
    registry.index(env["conn"], [env["catalog"]], env["taxonomy_path"])
    assert env["conn"].execute("SELECT count(*) c FROM skills").fetchone()["c"] == 2
    assert env["conn"].execute("SELECT count(*) c FROM search").fetchone()["c"] == 5


def test_load_skill_rejects_missing_frontmatter(tmp_path):
    skill = tmp_path / "broken"
    skill.mkdir()
    (skill / "SKILL.md").write_text("# no front matter\n")
    assert registry.load_skill(skill) is None


def test_missing_taxonomy_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        registry.load_taxonomy(tmp_path / "nope.json")


def test_invalid_yaml_frontmatter_still_indexed(tmp_path):
    skill = tmp_path / "catalog" / "01-computer-science" / "loose-skill"
    (skill / "tools").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: loose-skill\ndescription: robotics: a broken plain scalar\n---\n\n# 1. X\n"
    )
    loaded = registry.load_skill(skill)
    assert loaded is not None
    assert loaded["id"] == "loose-skill"
    assert "broken" in loaded["description"]


def test_directory_name_wins_over_mismatched_frontmatter(tmp_path):
    skill = tmp_path / "catalog" / "01-computer-science" / "vgv-animations"
    (skill / "tools").mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: animations\ndescription: Flutter animation guidance for test.\n---\n\n"
        "# 1. X\n")
    loaded = registry.load_skill(skill)
    assert loaded["id"] == "vgv-animations"
    assert loaded["name"] == "animations"
