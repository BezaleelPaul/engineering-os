"""SQLite schema and helpers. One file, no server, FTS5 for retrieval."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    division    TEXT,
    level       INTEGER,
    status      TEXT,
    description TEXT,
    path        TEXT NOT NULL,
    taxonomy    TEXT,
    indexed_at  TEXT
);

CREATE TABLE IF NOT EXISTS subdomains (
    id           TEXT PRIMARY KEY,
    division     TEXT,
    division_title TEXT,
    title        TEXT,
    basic        TEXT,
    intermediate TEXT,
    advanced     TEXT,
    expert       TEXT,
    prerequisites TEXT,
    sources      TEXT
);

CREATE TABLE IF NOT EXISTS records (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    project    TEXT,
    title      TEXT NOT NULL,
    claim      TEXT NOT NULL,
    evidence   INTEGER NOT NULL,
    status     TEXT NOT NULL,
    source     TEXT,
    tags       TEXT,
    artifact   TEXT
);

CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    skill         TEXT NOT NULL,
    tool          TEXT NOT NULL,
    args          TEXT,
    exit_code     INTEGER,
    duration_ms   INTEGER,
    output_digest TEXT,
    output        TEXT
);


CREATE TABLE IF NOT EXISTS projects (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    objective  TEXT NOT NULL,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    plan_json  TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    subdomain  TEXT NOT NULL,
    title      TEXT,
    action     TEXT NOT NULL,
    role       TEXT,
    skill      TEXT,
    status     TEXT NOT NULL,
    reason     TEXT,
    result_json TEXT,
    updated_at TEXT,
    UNIQUE(project_id, subdomain)
);

CREATE TABLE IF NOT EXISTS events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    INTEGER NOT NULL,
    task_subdomain TEXT,
    created_at    TEXT NOT NULL,
    kind          TEXT NOT NULL,
    payload       TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(
    kind, ref, title, body, tokenize='porter'
);
"""


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def has_fts5() -> bool:
    try:
        sqlite3.connect(":memory:").execute(
            "CREATE VIRTUAL TABLE t USING fts5(x)")
        return True
    except sqlite3.OperationalError:
        return False
