"""Competency graph: prerequisite order, readiness, coverage and gaps."""

from __future__ import annotations

from collections import defaultdict


def by_id(taxonomy: dict) -> dict[str, dict]:
    return {s["id"]: s for d in taxonomy["divisions"] for s in d["subdomains"]}


def prerequisites(taxonomy: dict, sid: str) -> list[str]:
    sub = by_id(taxonomy).get(sid)
    return list(sub["prerequisites"]) if sub else []


def order(taxonomy: dict, sid: str) -> list[str]:
    """Topological order: every prerequisite before the target."""
    index = by_id(taxonomy)
    if sid not in index:
        raise KeyError(f"unknown subdomain: {sid}")
    result: list[str] = []
    seen: set[str] = set()

    def visit(node: str) -> None:
        if node in seen:
            return
        seen.add(node)
        for pre in index[node]["prerequisites"]:
            if pre in index:
                visit(pre)
        result.append(node)

    visit(sid)
    return result


def unlocked(taxonomy: dict, sid: str) -> list[dict]:
    return [s for s in by_id(taxonomy).values() if sid in s["prerequisites"]]


def coverage(conn) -> dict[str, dict]:
    """Map subdomain id -> skills covering it (from metadata taxonomy_refs)."""
    out: dict[str, dict] = defaultdict(lambda: {"count": 0, "max_level": 0, "skills": []})
    for row in conn.execute("SELECT id, level, taxonomy FROM skills"):
        for ref in filter(None, (row["taxonomy"] or "").split(",")):
            ref = ref.strip()
            if not ref:
                continue
            entry = out[ref]
            entry["count"] += 1
            entry["max_level"] = max(entry["max_level"], row["level"] or 0)
            entry["skills"].append(row["id"])
    return dict(out)


def readiness(conn, taxonomy: dict, sid: str) -> dict:
    """A subdomain is ready when every direct prerequisite is covered by a skill."""
    cover = coverage(conn)
    missing = [p for p in prerequisites(taxonomy, sid) if p not in cover]
    covered = sid in cover
    return {
        "subdomain": sid,
        "covered": covered,
        "ready": not missing,
        "missing": missing,
        "skills": cover.get(sid, {}).get("skills", []),
    }


def gaps(conn, taxonomy: dict, division: str | None = None) -> list[dict]:
    cover = coverage(conn)
    out = []
    for div in taxonomy["divisions"]:
        if division and f"{div['division']:02d}" != division.zfill(2):
            continue
        for sub in div["subdomains"]:
            if sub["id"] in cover:
                continue
            missing = [p for p in sub["prerequisites"] if p not in cover]
            out.append({
                "division": f"{div['division']:02d}",
                "division_title": div["title"],
                "subdomain": sub["id"],
                "title": sub["title"],
                "blocked_by": missing,
            })
    return out


def division_coverage(conn, taxonomy: dict) -> list[dict]:
    cover = coverage(conn)
    rows = []
    for div in taxonomy["divisions"]:
        total = len(div["subdomains"])
        done = sum(1 for s in div["subdomains"] if s["id"] in cover)
        rows.append({
            "division": f"{div['division']:02d}",
            "title": div["title"],
            "subdomains": total,
            "covered": done,
            "percent": round(100 * done / total, 1) if total else 0.0,
        })
    return rows
