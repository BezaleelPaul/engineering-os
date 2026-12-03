"""Retrieval over skills and taxonomy subdomains using SQLite FTS5 (BM25)."""

from __future__ import annotations

import re

TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")


def build_query(text: str) -> str | None:
    tokens = [t.lower() for t in TOKEN_RE.findall(text)]
    if not tokens:
        return None
    seen: list[str] = []
    for token in tokens:
        if token not in seen:
            seen.append(token)
    return " OR ".join(f"{t}*" for t in seen)


def search(conn, text: str, limit: int = 10, kind: str | None = None) -> list[dict]:
    query = build_query(text)
    if not query:
        return []
    sql = (
        "SELECT kind, ref, title, "
        "snippet(search, 3, '[', ']', '…', 12) AS snippet, "
        "bm25(search) AS score "
        "FROM search WHERE search MATCH ?"
    )
    params: list = [query]
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    sql += " ORDER BY score LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def search_skills(conn, text: str, limit: int = 10) -> list[dict]:
    hits = search(conn, text, limit=limit, kind="skill")
    if not hits:
        return []
    ids = [h["ref"] for h in hits]
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT id,division,level,status,path,taxonomy FROM skills WHERE id IN ({placeholders})",
        ids,
    ).fetchall()
    meta = {row["id"]: dict(row) for row in rows}
    for hit in hits:
        hit.update(meta.get(hit["ref"], {}))
    return hits
