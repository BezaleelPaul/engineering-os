"""The orchestration loop: plan → execute → verify → remember.

No model is required. The loop executes only work items that have a machine
acceptance check (a skill's test suite). Everything else becomes an explicit
blocked task, because an orchestrator that reports unverified work as done is
worse than no orchestrator.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import graph, memory, plan as planner, project, runner


@dataclass
class StepResult:
    subdomain: str
    skill: str | None
    status: str
    exit_code: int | None
    duration_ms: int
    digest: str | None
    reason: str | None

    def to_dict(self) -> dict:
        return {
            "subdomain": self.subdomain, "skill": self.skill, "status": self.status,
            "exit_code": self.exit_code, "duration_ms": self.duration_ms,
            "digest": self.digest, "reason": self.reason,
        }


class Orchestrator:
    def __init__(self, conn, taxonomy: dict, verify_timeout: int = 180, router=None):
        self.conn = conn
        self.taxonomy = taxonomy
        self.verify_timeout = verify_timeout
        self.router = router

    # ---------------------------------------------------------------- planning
    def plan(self, objective: str, max_tasks: int = 16, depth: int = 1,
             matches: int = 1) -> dict:
        return planner.build(self.conn, self.taxonomy, objective, max_tasks,
                             depth=depth, matches=matches, router=self.router)

    def start(self, name: str, objective: str, max_tasks: int = 16,
              depth: int = 1, matches: int = 1) -> int:
        body = self.plan(objective, max_tasks, depth=depth, matches=matches)
        if not body["tasks"]:
            raise ValueError("objective did not match any taxonomy subdomain")
        pid = project.create(self.conn, name, objective, body)
        for task in body["tasks"]:
            if task["action"] == "author":
                memory.add(
                    self.conn, project=name,
                    title=f"Capability gap: {task['subdomain']}",
                    claim=(f"No skill covers {task['subdomain']} ({task['title']}); "
                           f"required for: {objective}"),
                    evidence=2, status="hypothesis",
                    source="engos orchestrator", tags=["gap", task["role"]],
                )
        project.event(self.conn, pid, "started", {"objective": objective})
        return pid

    # --------------------------------------------------------------- execution
    def _skill_path(self, skill_id: str) -> Path:
        row = self.conn.execute("SELECT path FROM skills WHERE id = ?", (skill_id,)).fetchone()
        if not row:
            raise ValueError(f"skill not indexed: {skill_id}")
        return Path(row["path"])

    def _run_acceptance(self, skill_id: str) -> tuple[int, str, int, str]:
        skill_dir = self._skill_path(skill_id)
        tests = skill_dir / "tests"
        if not tests.is_dir():
            raise FileNotFoundError(f"no tests/ directory in {skill_dir.name}")
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                cwd=skill_dir, env=runner.clean_env(), capture_output=True,
                text=True, timeout=self.verify_timeout,
            )
            code, out = proc.returncode, proc.stdout + proc.stderr
        except subprocess.TimeoutExpired:
            code, out = 124, f"acceptance timed out after {self.verify_timeout}s"
        duration = int((time.perf_counter() - started) * 1000)
        digest = hashlib.sha256(out.encode("utf-8", "replace")).hexdigest()
        return code, out, duration, digest

    def _prerequisites_met(self, pid: int, subdomain: str) -> tuple[list[str], list[str]]:
        """Return (blocking, assumed).

        blocking: prerequisite has no skill and no verified in-plan task.
        assumed:  prerequisite is out of plan but covered by a skill; execution
                  may proceed, but the project cannot end `verified`.
        """
        rows = {r["subdomain"]: r for r in project.tasks(self.conn, pid)}
        covered = graph.coverage(self.conn)
        blocking: list[str] = []
        assumed: list[str] = []
        for pre in graph.prerequisites(self.taxonomy, subdomain):
            row = rows.get(pre)
            if row is not None:
                if row["status"] != "verified":
                    blocking.append(pre)
            elif pre in covered:
                assumed.append(pre)
            else:
                blocking.append(pre)
        return blocking, assumed

    def step(self, pid: int) -> StepResult:
        proj = project.get(self.conn, pid)
        if proj is None:
            raise ValueError(f"unknown project {pid}")
        pending = [t for t in project.tasks(self.conn, pid) if t["status"] == "pending"]
        if not pending:
            project.recompute_status(self.conn, pid)
            return StepResult(subdomain="-", skill=None, status="idle", exit_code=None,
                              duration_ms=0, digest=None, reason="no pending tasks")

        task = pending[0]
        subdomain, skill = task["subdomain"], task["skill"]

        blocking, assumed = self._prerequisites_met(pid, subdomain)
        if blocking:
            unreached = [p for p in blocking
                         if p not in graph.coverage(self.conn)]
            reason = ("missing prerequisite skills: " + ", ".join(unreached)
                      if unreached else
                      "unverified prerequisites: " + ", ".join(blocking))
            project.update_task(self.conn, pid, subdomain, "blocked",
                                result={"blocking": blocking}, reason=reason)
            project.event(self.conn, pid, "blocked", {"blocking": blocking}, subdomain)
            status = project.recompute_status(self.conn, pid)
            return StepResult(subdomain, skill, "blocked", None, 0, None,
                              f"{reason} (project {status})")

        try:
            code, output, duration, digest = self._run_acceptance(skill)
        except FileNotFoundError as exc:
            reason = str(exc)
            project.update_task(self.conn, pid, subdomain, "blocked", reason=reason)
            project.event(self.conn, pid, "blocked", {"reason": reason}, subdomain)
            project.recompute_status(self.conn, pid)
            return StepResult(subdomain, skill, "blocked", None, 0, None, reason)

        passed = code == 0
        result = {"exit_code": code, "duration_ms": duration, "digest": digest,
                  "assumed": assumed, "output": output[-2000:]}
        project.update_task(self.conn, pid, subdomain,
                            "verified" if passed else "failed", result=result)
        project.event(self.conn, pid, "verified" if passed else "failed",
                      {"digest": digest, "exit_code": code}, subdomain)

        if passed:
            caveat = (f"; assumed prerequisites not verified here: {', '.join(assumed)}"
                      if assumed else "")
            memory.add(
                self.conn, project=proj["name"],
                title=f"Verified {skill}",
                claim=(f"{skill} passed its acceptance tests for {subdomain} "
                       f"(exit 0, {duration} ms){caveat}"),
                evidence=4, status="verified", source="engos orchestrator",
                tags=["verification", subdomain], artifact=digest,
            )
        else:
            memory.add(
                self.conn, project=proj["name"],
                title=f"Verification failed: {skill}",
                claim=(f"{skill} failed its acceptance tests for {subdomain} "
                       f"(exit {code}); do not rely on this capability"),
                evidence=3, status="hypothesis", source="engos orchestrator",
                tags=["failure", subdomain], artifact=digest,
            )

        status = project.recompute_status(self.conn, pid)
        return StepResult(subdomain, skill, "verified" if passed else "failed",
                          code, duration, digest, f"project {status}")

    def work(self, pid: int, limit: int = 5) -> dict:
        steps: list[dict] = []
        for _ in range(max(1, limit)):
            result = self.step(pid)
            steps.append(result.to_dict())
            if result.status in {"idle"}:
                break
        proj = project.get(self.conn, pid)
        return {"project": pid, "status": proj["status"], "steps": steps}

    # ------------------------------------------------------------------ report
    def report(self, pid: int) -> dict:
        proj = project.get(self.conn, pid)
        if proj is None:
            raise ValueError(f"unknown project {pid}")
        rows = project.tasks(self.conn, pid)
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        return {
            "id": pid,
            "name": proj["name"],
            "objective": proj["objective"],
            "status": proj["status"],
            "created_at": proj["created_at"],
            "counts": counts,
            "tasks": [
                {k: row[k] for k in ("subdomain", "title", "action", "role", "skill",
                                     "status", "reason")}
                for row in rows
            ],
        }
