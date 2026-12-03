"""Project state: plan, tasks, events. SQLite only, resumable by id."""

from __future__ import annotations

import json
from datetime import datetime, timezone

STATUSES = {"planned", "active", "verified", "partial", "failed"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create(conn, name: str, objective: str, plan: dict) -> int:
    now = _now()
    cur = conn.execute(
        "INSERT INTO projects (name,objective,status,created_at,updated_at,plan_json) "
        "VALUES (?,?,?,?,?,?)",
        (name, objective, "planned", now, now, json.dumps(plan)),
    )
    pid = int(cur.lastrowid)
    for order, task in enumerate(plan["tasks"]):
        status = "pending" if task["action"] == "verify" else "blocked"
        reason = task.get("reason")
        if task["action"] == "author":
            reason = "no skill covers this subdomain"
        conn.execute(
            "INSERT INTO tasks (project_id,subdomain,title,action,role,skill,status,"
            "reason,updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (pid, task["subdomain"], task["title"], task["action"], task["role"],
             task["skill"], status, reason, now),
        )
        conn.execute(
            "INSERT INTO events (project_id,task_subdomain,created_at,kind,payload) "
            "VALUES (?,?,?,?,?)",
            (pid, task["subdomain"], now, "planned", json.dumps({"order": order})),
        )
    conn.commit()
    return pid


def get(conn, pid: int):
    return conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()


def latest(conn):
    return conn.execute("SELECT * FROM projects ORDER BY id DESC LIMIT 1").fetchone()


def list_projects(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id,name,objective,status,created_at,updated_at FROM projects "
        "ORDER BY id DESC")]


def tasks(conn, pid: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM tasks WHERE project_id = ? ORDER BY id", (pid,))]


def task(conn, pid: int, subdomain: str):
    return conn.execute(
        "SELECT * FROM tasks WHERE project_id = ? AND subdomain = ?",
        (pid, subdomain)).fetchone()


def update_task(conn, pid: int, subdomain: str, status: str, result: dict | None = None,
                reason: str | None = None) -> None:
    conn.execute(
        "UPDATE tasks SET status = ?, result_json = ?, reason = COALESCE(?, reason), "
        "updated_at = ? WHERE project_id = ? AND subdomain = ?",
        (status, json.dumps(result) if result is not None else None, reason,
         _now(), pid, subdomain),
    )
    conn.commit()


def set_status(conn, pid: int, status: str) -> None:
    assert status in STATUSES
    conn.execute("UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
                 (status, _now(), pid))
    conn.commit()


def event(conn, pid: int, kind: str, payload: dict, subdomain: str | None = None) -> None:
    conn.execute(
        "INSERT INTO events (project_id,task_subdomain,created_at,kind,payload) "
        "VALUES (?,?,?,?,?)",
        (pid, subdomain, _now(), kind, json.dumps(payload)),
    )
    conn.commit()


def events(conn, pid: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM events WHERE project_id = ? ORDER BY id", (pid,))]


def recompute_status(conn, pid: int) -> str:
    rows = tasks(conn, pid)
    statuses = [r["status"] for r in rows]
    assumed = any(json.loads(r["result_json"] or "{}").get("assumed")
                  for r in rows if r["status"] == "verified")
    if "failed" in statuses:
        status = "failed"
    elif statuses and all(s in {"verified", "blocked"} for s in statuses):
        status = ("verified" if statuses.count("blocked") == 0 and not assumed
                  else "partial")
    elif "pending" in statuses:
        status = "active"
    else:
        status = "partial"
    set_status(conn, pid, status)
    return status
