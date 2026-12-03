"""Turn an objective into an ordered, role-assigned plan of verifiable tasks.

A task is one subdomain. Its action is:
  verify  — a skill covers it; run that skill's acceptance tests
  author  — no skill covers it; this is a capability gap, not executable

Ordering is the competency graph: no task is attempted before its prerequisites.
"""

from __future__ import annotations

import json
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
    row = conn.execute(
        "SELECT id, level, status FROM skills "
        "WHERE ',' || taxonomy || ',' LIKE ? "
        "ORDER BY (status='active') DESC, level DESC, id LIMIT 1",
        (f"%,{subdomain},%",),
    ).fetchone()
    return dict(row) if row else None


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


def _candidates(conn, taxonomy: dict, objective: str, limit: int = 12) -> list[dict]:
    tokens = _tokens(objective)
    skill_text = _skill_text(conn)
    scored = []
    index = graph.by_id(taxonomy)
    for div in taxonomy["divisions"]:
        for order, sub in enumerate(div["subdomains"]):
            score = score_subdomain(sub, tokens, skill_text.get(sub["id"], ""))
            scored.append((score, order, sub["id"]))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = [sid for score, _, sid in scored if score > 0][:limit]
    return [{"id": sid, "title": index[sid]["title"],
             "hint": index[sid]["levels"]["intermediate"][:160]} for sid in picked]


def select_with_router(conn, taxonomy: dict, objective: str, router,
                       limit: int = 3) -> list[str]:
    """Ask a model to pick from keyword-prefiltered candidates.

    Returns [] when the model is unavailable, returns nothing usable, or picks
    ids outside the candidate set. The caller then falls back to keywords.
    """
    candidates = _candidates(conn, taxonomy, objective, limit=12)
    if not candidates:
        return []
    listing = "\n".join(f"- {c['id']}: {c['title']} — {c['hint']}"
                         for c in candidates)
    system = ("You route engineering objectives to taxonomy subdomains. "
              "Reply with ONLY a JSON array of ids from the list, best first, "
              f"at most {limit}. No prose.")
    prompt = f"Objective: {objective}\n\nCandidates:\n{listing}"
    try:
        text = router.complete(system=system, prompt=prompt, max_tokens=200)
    except Exception:
        return []
    allowed = {c["id"] for c in candidates}
    found: list[str] = []
    match = re.search(r"\[.*?\]", text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, list):
                found = [str(x) for x in parsed if str(x) in allowed]
        except json.JSONDecodeError:
            found = []
    if not found:
        # tolerate a model that answers with bare ids, one per line
        found = [sid for sid in allowed if sid in text]
        found.sort(key=lambda sid: text.index(sid))
    return found[:limit]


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
          depth: int = 1, matches: int = MAX_MATCHES, router=None) -> dict:
    index = graph.by_id(taxonomy)
    matched_by = "keyword"
    matched: list[str] = []
    if router is not None:
        selected = [m for m in select_with_router(conn, taxonomy, objective, router)
                    if m in index]
        if selected:
            matched = selected[:max(1, matches)]
            matched_by = "router"
    if not matched:
        matched = [m for m in match_subdomains(conn, taxonomy, objective)
                   if m in index][:max(1, matches)]
    if not matched:
        return {"objective": objective, "matched": [], "tasks": [],
                "matched_by": matched_by}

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

    return {"objective": objective, "matched": matched, "matched_by": matched_by,
            "depth": depth, "tasks": [t.to_dict() for t in tasks]}
