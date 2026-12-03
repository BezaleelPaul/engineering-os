"""Turn an objective into an ordered, role-assigned plan of verifiable tasks.

A task is one subdomain. Its action is:
  verify  — a skill covers it; run that skill's acceptance tests
  author  — no skill covers it; this is a capability gap, not executable

Ordering is the competency graph: no task is attempted before its prerequisites.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from . import graph, team

MAX_MATCHES = 1


@dataclass
class Task:
    subdomain: str
    title: str
    action: str
    role: str
    skill: str | None
    level: int
    prerequisites: list[str]
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _best_skill(conn, subdomain: str) -> dict | None:
    """Most specific active skill wins; level breaks ties between equals.

    A skill that lists five taxonomy refs is a broad umbrella; one that lists a
    single ref is the specialist for that subdomain.
    """
    rows = conn.execute(
        "SELECT id, level, status, taxonomy FROM skills "
        "WHERE ',' || taxonomy || ',' LIKE ?",
        (f"%,{subdomain},%",),
    ).fetchall()
    if not rows:
        return None
    def rank(row):
        refs = [r for r in (row["taxonomy"] or "").split(",") if r.strip()]
        return (row["status"] != "active", len(refs), -(row["level"] or 0), row["id"])
    best = sorted(rows, key=rank)[0]
    return {"id": best["id"], "level": best["level"], "status": best["status"]}


def topo_subset(taxonomy: dict, ids: set[str]) -> list[str]:
    index = graph.by_id(taxonomy)
    indegree = {sid: sum(1 for p in index[sid]["prerequisites"] if p in ids) for sid in ids}
    ready = sorted((sid for sid, n in indegree.items() if n == 0),
                   key=lambda s: (s.split(".")[0], s))
    ordered: list[str] = []
    while ready:
        sid = ready.pop(0)
        ordered.append(sid)
        for dependant in sorted(ids):
            if sid in index[dependant]["prerequisites"]:
                indegree[dependant] -= 1
                if indegree[dependant] == 0 and dependant not in ordered and dependant not in ready:
                    ready.append(dependant)
        ready.sort()
    if len(ordered) != len(ids):
        raise ValueError("prerequisite cycle inside plan")
    return ordered


STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "of", "to", "in", "on", "with", "how",
    "what", "why", "build", "design", "make", "create", "new", "using", "my",
    "our", "we", "need", "want", "help", "please", "system", "project",
}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _token_hit(token: str, words: set[str]) -> bool:
    if token in words:
        return True
    return len(token) >= 4 and any(w.startswith(token) for w in words)


def score_subdomain(sub: dict, tokens: list[str], skill_text: str = "") -> int:
    """Title/id match 3, covering-skill text 2, competency body 1."""
    strong = _words(sub["id"].replace(".", " ").replace("-", " ")) | _words(sub["title"])
    skills = _words(skill_text)
    body = _words(" ".join(sub["levels"].values()))
    score = 0
    for token in tokens:
        if _token_hit(token, strong):
            score += 3
        elif _token_hit(token, skills):
            score += 2
        elif _token_hit(token, body):
            score += 1
    return score


def _skill_text(conn) -> dict[str, str]:
    """Subdomain id -> descriptions of the skills that cover it."""
    texts: dict[str, str] = {}
    for row in conn.execute("SELECT taxonomy, description FROM skills"):
        for ref in filter(None, (row["taxonomy"] or "").split(",")):
            ref = ref.strip()
            if ref:
                texts[ref] = (texts.get(ref, "") + " " + (row["description"] or "")).strip()
    return texts


def match_subdomains(conn, taxonomy: dict, objective: str) -> list[str]:
    tokens = _tokens(objective)
    if not tokens:
        return []
    skill_text = _skill_text(conn)
    scored = []
    for div in taxonomy["divisions"]:
        for order, sub in enumerate(div["subdomains"]):
            score = score_subdomain(sub, tokens, skill_text.get(sub["id"], ""))
            if score >= 2:
                scored.append((score, order, sub["id"]))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [sid for _, _, sid in scored]


def _with_prerequisites(index: dict, sid: str, depth: int) -> set[str]:
    """The target plus its prerequisites up to `depth` levels (1 = direct)."""
    ids = {sid}
    frontier = {sid}
    for _ in range(max(0, depth)):
        nxt: set[str] = set()
        for node in frontier:
            for pre in index[node]["prerequisites"]:
                if pre in index and pre not in ids:
                    nxt.add(pre)
        ids |= nxt
        frontier = nxt
        if not frontier:
            break
    return ids


def build(conn, taxonomy: dict, objective: str, max_tasks: int = 16,
          depth: int = 1, matches: int = MAX_MATCHES) -> dict:
    index = graph.by_id(taxonomy)
    matched = [m for m in match_subdomains(conn, taxonomy, objective)
               if m in index][:max(1, matches)]
    if not matched:
        return {"objective": objective, "matched": [], "tasks": []}

    ids: set[str] = set()
    for sid in matched:
        ids.update(_with_prerequisites(index, sid, depth))

    ordered = topo_subset(taxonomy, ids)
    if len(ordered) > max_tasks:
        raise ValueError(
            f"plan needs {len(ordered)} tasks for depth={depth}, matches={len(matched)}; "
            f"raise --max-tasks or lower --depth")

    tasks: list[Task] = []
    for sid in ordered:
        sub = index[sid]
        skill = _best_skill(conn, sid)
        division = sid.split(".")[0]
        role = team.role_for({"ee": "06", "cs": "01", "se": "02", "ai": "03",
                              "de": "04", "sys": "05", "el": "07", "hw": "08",
                              "semi": "09", "mech": "10", "rob": "11", "aero": "12",
                              "chem": "13", "civ": "14", "mat": "15", "ind": "16",
                              "xd": "17", "res": "18", "tool": "19"}.get(division, "00"))
        tasks.append(Task(
            subdomain=sid,
            title=sub["title"],
            action="verify" if skill else "author",
            role=role,
            skill=skill["id"] if skill else None,
            level=skill["level"] if skill else 0,
            prerequisites=list(sub["prerequisites"]),
            reason=None if skill else "no skill covers this subdomain",
        ))

    return {"objective": objective, "matched": matched,
            "depth": depth, "tasks": [t.to_dict() for t in tasks]}
