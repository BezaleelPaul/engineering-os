import json
import textwrap
from pathlib import Path

import pytest

from engos import registry
from engos.db import connect

TAXONOMY = {
    "schema": "esr-taxonomy/1",
    "levels": ["basic", "intermediate", "advanced", "expert"],
    "stats": {},
    "divisions": [
        {
            "division": 1,
            "slug": "computer-science",
            "title": "Computer Science",
            "summary": "Test division.",
            "subdomains": [
                {
                    "id": "cs.discrete-mathematics",
                    "title": "Discrete Mathematics",
                    "levels": {
                        "basic": "Use sets and logic.",
                        "intermediate": "Apply graph theory.",
                        "advanced": "Prove combinatorial bounds.",
                        "expert": "Contribute new results.",
                    },
                    "prerequisites": [],
                    "sources": [{"name": "Test source", "kind": "textbook"}],
                },
                {
                    "id": "cs.algorithms",
                    "title": "Algorithms",
                    "levels": {
                        "basic": "Trace core algorithms.",
                        "intermediate": "Select algorithms with evidence.",
                        "advanced": "Design new algorithms.",
                        "expert": "Publish new bounds.",
                    },
                    "prerequisites": ["cs.discrete-mathematics"],
                    "sources": [{"name": "Test source", "kind": "textbook"}],
                },
            ],
        },
        {
            "division": 6,
            "slug": "electrical-engineering",
            "title": "Electrical Engineering",
            "summary": "Test division.",
            "subdomains": [
                {
                    "id": "ee.circuit-fundamentals",
                    "title": "Circuit Fundamentals",
                    "levels": {
                        "basic": "Apply Ohm's law.",
                        "intermediate": "Design a divider.",
                        "advanced": "Analyse feedback.",
                        "expert": "New topology proofs.",
                    },
                    "prerequisites": [],
                    "sources": [{"name": "Test source", "kind": "textbook"}],
                }
            ],
        },
    ],
}

SKILL_MD = """---
name: {name}
description: {description}
---

# 1. Definition

{body}

# 6. Procedure

1. Step one
2. Step two
3. Step three
4. Step four
5. Step five
"""


def make_skill(root: Path, division: str, name: str, refs: list[str],
               level: int = 2, tools: dict[str, tuple[str, str]] | None = None,
               tests: str | None = None) -> Path:
    skill = root / division / name
    (skill / "tools").mkdir(parents=True, exist_ok=True)
    (skill / "SKILL.md").write_text(
        SKILL_MD.format(name=name, description=f"{name} test capability for search",
                        body=" ".join(["capability"] * 8)),
        encoding="utf-8",
    )
    (skill / "metadata.yaml").write_text(textwrap.dedent(f"""\
        name: {name}
        version: 1.0.0
        level: {level}
        division: {division}
        status: active
        license: CC-BY-4.0
        taxonomy_refs: [{", ".join(refs)}]
        sources:
          - name: Test source
            kind: textbook
            license: CC-BY-4.0
        validated_by: tools/validate_skill.py
        last_reviewed: 2026-12-03
        """), encoding="utf-8")
    if tests is not None:
        (skill / "tests").mkdir(exist_ok=True)
        (skill / "tests" / "test_acceptance.py").write_text(tests, encoding="utf-8")
    for filename, (content, mode) in (tools or {}).items():
        path = skill / "tools" / filename
        path.write_text(content, encoding="utf-8")
        path.chmod(mode)
    return skill


@pytest.fixture
def env(tmp_path):
    taxonomy_path = tmp_path / "taxonomy.json"
    taxonomy_path.write_text(json.dumps(TAXONOMY), encoding="utf-8")

    catalog = tmp_path / "catalog"
    make_skill(catalog, "01-computer-science", "algorithm-selection", ["cs.algorithms"],
               tools={"calc.py": ("import sys\nprint(int(sys.argv[1]) + int(sys.argv[2]))\n", 0o644)})
    make_skill(catalog, "06-electrical-engineering", "circuit-analysis",
               ["ee.circuit-fundamentals"],
               tools={"hello.sh": ("#!/usr/bin/env bash\necho hello \"$1\"\n", 0o755)})
    # A directory without SKILL.md must be ignored.
    (catalog / "01-computer-science" / "not-a-skill").mkdir(parents=True)

    db = tmp_path / "engos.db"
    conn = connect(db)
    registry.index(conn, [catalog], taxonomy_path)
    return {"tmp": tmp_path, "db": db, "catalog": catalog,
            "taxonomy_path": taxonomy_path, "taxonomy": TAXONOMY, "conn": conn}


@pytest.fixture
def skill_factory():
    """Create additional skills inside a test catalog, then re-index."""
    def make(env, division, name, refs, level=2, tools=None, tests=None):
        make_skill(env["catalog"], division, name, refs, level=level,
                   tools=tools, tests=tests)
        registry.index(env["conn"], [env["catalog"]], env["taxonomy_path"])
        return env["catalog"] / division / name
    return make
