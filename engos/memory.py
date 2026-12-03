"""Engineering memory: findings tagged with an evidence level and status.

The guard is the point: an AI-generated insight cannot be marked `verified`
without reaching evidence level 4 (reproduction) or 5 (measurement), unless a
human explicitly overrides and that override is recorded.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

EVIDENCE = {
    1: "assertion",
    2: "reference",
    3: "artifact",
    4: "reproduction",
    5: "measurement",
    6: "independent replication",
}
STATUSES = {"hypothesis", "verified", "rejected", "superseded"}
MIN_VERIFIED_EVIDENCE = 4


class EvidenceError(ValueError):
    pass


def add(conn, *, title: str, claim: str, evidence: int, project: str | None = None,
        status: str = "hypothesis", source: str | None = None,
        tags: list[str] | None = None, artifact: str | None = None,
        force: bool = False) -> int:
    if evidence not in EVIDENCE:
        raise EvidenceError(f"evidence must be 1..6, got {evidence}")
    if status not in STATUSES:
        raise EvidenceError(f"status must be one of {sorted(STATUSES)}")
    if not claim.strip() or not title.strip():
        raise EvidenceError("title and claim are required")
    if status == "verified" and evidence < MIN_VERIFIED_EVIDENCE and not force:
        raise EvidenceError(
            f"refusing to mark verified at evidence level {evidence} "
            f"({EVIDENCE[evidence]}); need {MIN_VERIFIED_EVIDENCE}+ or --force"
        )
    note = ""
    if status == "verified" and evidence < MIN_VERIFIED_EVIDENCE and force:
        note = " [forced: below evidence floor]"
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = conn.execute(
        "INSERT INTO records (created_at,project,title,claim,evidence,status,source,tags,artifact) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (created, project, title.strip(), claim.strip() + note, evidence, status,
         source, ",".join(tags or []), artifact),
    )
    conn.commit()
    return int(cur.lastrowid)


def _row(row) -> dict:
    data = dict(row)
    data["evidence_name"] = EVIDENCE.get(data["evidence"], "unknown")
    data["tags"] = [t for t in (data["tags"] or "").split(",") if t]
    return data


def list_records(conn, project: str | None = None, status: str | None = None,
                 min_evidence: int = 1) -> list[dict]:
    sql = "SELECT * FROM records WHERE evidence >= ?"
    params: list = [min_evidence]
    if project:
        sql += " AND project = ?"
        params.append(project)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY id DESC"
    return [_row(r) for r in conn.execute(sql, params)]


def search(conn, text: str, min_evidence: int = 1, status: str | None = None) -> list[dict]:
    like = f"%{text.lower()}%"
    sql = ("SELECT * FROM records WHERE evidence >= ? "
           "AND (lower(title) LIKE ? OR lower(claim) LIKE ? OR lower(tags) LIKE ?)")
    params: list = [min_evidence, like, like, like]
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY evidence DESC, id DESC"
    return [_row(r) for r in conn.execute(sql, params)]


def show(conn, record_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    return _row(row) if row else None
