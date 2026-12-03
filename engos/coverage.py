"""Coverage accounting: represented (taxonomy), scaffolded (work orders), executable."""

from __future__ import annotations

from pathlib import Path


def scaffold_ids(scaffold_dir: Path) -> set[str]:
    if not scaffold_dir.is_dir():
        return set()
    return {path.stem for path in scaffold_dir.glob("*.md")}


def authored_ids(conn) -> set[str]:
    refs: set[str] = set()
    for row in conn.execute("SELECT taxonomy FROM skills"):
        for ref in (row["taxonomy"] or "").split(","):
            ref = ref.strip()
            if ref:
                refs.add(ref)
    return refs


def report(conn, taxonomy: dict, scaffold_dir: Path) -> dict:
    authored = authored_ids(conn)
    scaffolded = scaffold_ids(scaffold_dir)

    rows = []
    totals = {"subdomains": 0, "authored": 0, "scaffolded": 0, "missing": 0}
    for division in taxonomy["divisions"]:
        subs = division["subdomains"]
        div_authored = sum(1 for s in subs if s["id"] in authored)
        div_scaffolded = sum(1 for s in subs if s["id"] in scaffolded and s["id"] not in authored)
        div_missing = sum(1 for s in subs
                          if s["id"] not in authored and s["id"] not in scaffolded)
        total = len(subs)
        rows.append({
            "division": f"{division['division']:02d}",
            "title": division["title"],
            "subdomains": total,
            "authored": div_authored,
            "scaffolded": div_scaffolded,
            "missing": div_missing,
            "executable_percent": round(100 * div_authored / total, 1) if total else 0.0,
            "represented_percent": round(100 * (div_authored + div_scaffolded) / total, 1)
            if total else 0.0,
        })
        totals["subdomains"] += total
        totals["authored"] += div_authored
        totals["scaffolded"] += div_scaffolded
        totals["missing"] += div_missing

    return {
        "totals": totals,
        "executable_percent": round(100 * totals["authored"] / totals["subdomains"], 1)
        if totals["subdomains"] else 0.0,
        "represented_percent": round(
            100 * (totals["authored"] + totals["scaffolded"]) / totals["subdomains"], 1)
        if totals["subdomains"] else 0.0,
        "conflicts": sorted(authored & scaffolded),
        "rows": rows,
    }
