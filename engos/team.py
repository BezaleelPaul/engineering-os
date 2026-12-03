"""Assemble a specialist team for an objective.

Deterministic on purpose: retrieval picks the skills, the taxonomy division
decides the role, the competency graph reports what is missing. No model call is
made here — a ModelRouter would rank or explain, not invent the roster.
"""

from __future__ import annotations

from . import graph, search

ROLES = {
    "01": "Computer Scientist",
    "02": "Software Engineer",
    "03": "AI/ML Engineer",
    "04": "Data Engineer",
    "05": "Systems Engineer",
    "06": "Electrical Engineer",
    "07": "Electronics Engineer",
    "08": "Hardware Engineer",
    "09": "Semiconductor Engineer",
    "10": "Mechanical Engineer",
    "11": "Robotics Engineer",
    "12": "Aerospace Engineer",
    "13": "Chemical Engineer",
    "14": "Civil Engineer",
    "15": "Materials Engineer",
    "16": "Industrial Engineer",
    "17": "Systems Integrator",
    "18": "Research Scientist",
    "19": "Tooling Engineer",
}


def role_for(division: str | None) -> str:
    code = (division or "")[:2]
    return ROLES.get(code, "Engineer")


def assemble(conn, taxonomy: dict, objective: str, limit: int = 8) -> dict:
    hits = search.search_skills(conn, objective, limit=limit * 3)
    if not hits:
        return {"objective": objective, "roles": [], "note": "no matching skills"}

    def eligible(hit: dict) -> bool:
        division = hit.get("division") or ""
        refs = [r for r in (hit.get("taxonomy") or "").split(",") if r.strip()]
        return division[:2].isdigit() and bool(refs)

    hits = [h for h in hits if eligible(h)]
    if not hits:
        return {"objective": objective, "roles": [],
                "note": "no taxonomy-mapped skills matched"}

    grouped: dict[str, list[dict]] = {}
    for hit in hits:
        division = (hit.get("division") or "00")[:2]
        grouped.setdefault(division, []).append(hit)

    roles = []
    for division, skills in sorted(grouped.items()):
        chosen = skills[:limit]
        refs = sorted({ref.strip()
                       for skill in chosen
                       for ref in (skill.get("taxonomy") or "").split(",")
                       if ref.strip()})
        gaps = []
        for ref in refs:
            state = graph.readiness(conn, taxonomy, ref)
            if not state["ready"]:
                gaps.append({"subdomain": ref, "missing": state["missing"]})
        roles.append({
            "role": role_for(division),
            "division": division,
            "skills": [{"id": s["ref"], "level": s.get("level"), "status": s.get("status")}
                       for s in chosen],
            "taxonomy_refs": refs,
            "gaps": gaps,
        })

    return {
        "objective": objective,
        "roles": roles,
        "skill_count": sum(len(r["skills"]) for r in roles),
    }
