"""Sandboxed execution of a skill's own tools, with an audit record.

Policy:
- the skill must be registered in the index;
- the tool must resolve inside `<skill>/tools/` (no traversal);
- only `.py` and `.sh` are executed;
- a sanitised environment and a timeout are always applied;
- every run is stored with exit code, duration and an output digest.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

ALLOWED_SUFFIXES = {".py", ".sh"}
MAX_OUTPUT = 20_000


class SandboxError(ValueError):
    pass


@dataclass
class RunResult:
    skill: str
    tool: str
    exit_code: int
    duration_ms: int
    output: str
    digest: str

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def to_dict(self) -> dict:
        return asdict(self) | {"ok": self.ok}


def resolve_skill(conn, name: str) -> Path:
    row = conn.execute("SELECT path FROM skills WHERE id = ?", (name,)).fetchone()
    if not row:
        raise SandboxError(f"unknown skill: {name!r} (run `engos index` first)")
    return Path(row["path"]).resolve()


def resolve_tool(skill_dir: Path, tool: str) -> Path:
    tools_dir = (skill_dir / "tools").resolve()
    candidate = (tools_dir / tool).resolve()
    if tools_dir != candidate and tools_dir not in candidate.parents:
        raise SandboxError(f"tool must be inside {tools_dir}")
    if candidate.suffix not in ALLOWED_SUFFIXES:
        raise SandboxError(f"only {sorted(ALLOWED_SUFFIXES)} tools may run")
    if not candidate.is_file():
        raise SandboxError(f"tool not found: {tool}")
    return candidate


def clean_env() -> dict:
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TZ")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.setdefault("HOME", tempfile.gettempdir())
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run(conn, skill: str, tool: str, args: list[str] | None = None,
        timeout: int = 60, record: bool = True) -> RunResult:
    args = args or []
    skill_dir = resolve_skill(conn, skill)
    tool_path = resolve_tool(skill_dir, tool)
    command = ([sys.executable, str(tool_path)] if tool_path.suffix == ".py"
               else ["bash", str(tool_path)]) + args

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            command, cwd=skill_dir, env=clean_env(), capture_output=True,
            text=True, timeout=timeout,
        )
        exit_code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code = 124
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = f"timeout after {timeout}s"
    duration = int((time.perf_counter() - started) * 1000)

    combined = (out + err)[:MAX_OUTPUT]
    digest = hashlib.sha256(combined.encode("utf-8", "replace")).hexdigest()
    result = RunResult(skill, tool, exit_code, duration, combined.strip(), digest)

    if record:
        from datetime import datetime, timezone
        conn.execute(
            "INSERT INTO runs (created_at,skill,tool,args,exit_code,duration_ms,"
            "output_digest,output) VALUES (?,?,?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),
             skill, tool, " ".join(args), exit_code, duration, digest, combined),
        )
        conn.commit()
    return result


def recent_runs(conn, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        "SELECT id,created_at,skill,tool,exit_code,duration_ms,output_digest "
        "FROM runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]
