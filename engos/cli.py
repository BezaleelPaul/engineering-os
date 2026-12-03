"""Command line interface: engos <command>."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import coverage, graph, memory, orchestrator, plan as planner, project, registry, runner, search, team
from .config import Config
from .db import connect


def _print_table(rows: list[dict], columns: list[str]) -> None:
    if not rows:
        print("(nothing)")
        return
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in columns}
    print("  ".join(c.upper().ljust(widths[c]) for c in columns))
    for row in rows:
        print("  ".join(str(row.get(c, "")).ljust(widths[c]) for c in columns))


def cmd_index(args, cfg) -> int:
    conn = connect(cfg.db)
    stats = registry.index(conn, cfg.catalogs, cfg.taxonomy)
    print(f"indexed {stats['skills']} skills, {stats['subdomains']} subdomains "
          f"from {stats['divisions']} divisions")
    print(f"database: {cfg.db}")
    return 0


def cmd_search(args, cfg) -> int:
    conn = connect(cfg.db)
    hits = search.search(conn, args.query, limit=args.limit, kind=args.kind)
    if args.json:
        print(json.dumps(hits, indent=2))
        return 0
    for hit in hits:
        print(f"[{hit['kind']:9}] {hit['ref']}  {hit['title']}")
        print(f"            {hit['snippet']}")
    if not hits:
        print("no matches")
    return 0 if hits else 1


def cmd_skills(args, cfg) -> int:
    conn = connect(cfg.db)
    sql = "SELECT id,division,level,status FROM skills"
    params = []
    if args.division:
        sql += " WHERE division LIKE ?"
        params.append(f"{args.division.zfill(2)}%")
    sql += " ORDER BY division, id"
    rows = [dict(r) for r in conn.execute(sql, params)]
    _print_table(rows, ["id", "division", "level", "status"])
    print(f"\n{len(rows)} skill(s)")
    return 0


def cmd_path(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    cover = graph.coverage(conn)
    try:
        ordered = graph.order(taxonomy, args.subdomain)
    except KeyError as exc:
        print(exc, file=sys.stderr)
        return 1
    for i, sid in enumerate(ordered, 1):
        mark = "have" if sid in cover else "gap "
        print(f"{i:2d}. [{mark}] {sid}")
    return 0


def cmd_ready(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    state = graph.readiness(conn, taxonomy, args.subdomain)
    print(json.dumps(state, indent=2) if args.json else
          f"{state['subdomain']}: ready={state['ready']} covered={state['covered']} "
          f"missing={state['missing'] or 'none'} skills={state['skills'] or 'none'}")
    return 0 if state["ready"] else 1


def cmd_gaps(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    rows = graph.gaps(conn, taxonomy, args.division)
    _print_table(rows, ["division", "subdomain", "title", "blocked_by"])
    print(f"\n{len(rows)} uncovered subdomain(s)")
    return 0


def cmd_team(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    result = team.assemble(conn, taxonomy, args.objective, limit=args.limit)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"objective: {args.objective}\n")
    for role in result["roles"]:
        print(f"{role['role']} (division {role['division']})")
        for skill in role["skills"]:
            print(f"  - {skill['id']} (L{skill['level']}, {skill['status']})")
        for gap in role["gaps"]:
            print(f"  ! prerequisite gap: {gap['subdomain']} needs {gap['missing']}")
        print()
    return 0 if result["roles"] else 1


def cmd_run(args, cfg) -> int:
    conn = connect(cfg.db)
    try:
        result = runner.run(conn, args.skill, args.tool, args.args, timeout=args.timeout)
    except runner.SandboxError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(result.output)
        print(f"\nexit={result.exit_code} duration={result.duration_ms}ms "
              f"digest={result.digest[:12]}")
    return 0 if result.ok else 1


def cmd_record(args, cfg) -> int:
    conn = connect(cfg.db)
    if args.action == "add":
        try:
            rid = memory.add(
                conn, title=args.title, claim=args.claim, evidence=args.evidence,
                project=args.project, status=args.status, source=args.source,
                tags=args.tags.split(",") if args.tags else None,
                artifact=args.artifact, force=args.force,
            )
        except memory.EvidenceError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"record {rid} added")
        return 0
    if args.action == "search":
        rows = memory.search(conn, args.query, min_evidence=args.min_evidence,
                             status=args.status_filter)
    else:
        rows = memory.list_records(conn, project=args.project,
                                   status=args.status_filter,
                                   min_evidence=args.min_evidence)
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0
    for row in rows:
        print(f"#{row['id']} [{row['status']}/{row['evidence_name']}] {row['title']}")
        print(f"    {row['claim']}")
        if row["project"]:
            print(f"    project={row['project']} tags={','.join(row['tags'])}")
    print(f"\n{len(rows)} record(s) at evidence >= {args.min_evidence}")
    return 0



def _pid(conn, args):
    if getattr(args, "project", None):
        return args.project
    proj = project.latest(conn)
    if not proj:
        print("no project yet: run `engos start \"<objective>\" --name <name>`", file=sys.stderr)
        return None
    return proj["id"]


def cmd_plan(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    body = planner.build(conn, taxonomy, args.objective, args.max_tasks,
                         depth=args.depth, matches=args.matches)
    if args.json:
        print(json.dumps(body, indent=2))
        return 0 if body["tasks"] else 1
    print(f"objective: {body['objective']}")
    print(f"matched:   {', '.join(body['matched']) or 'none'}\n")
    for i, task in enumerate(body["tasks"], 1):
        mark = "verify" if task["action"] == "verify" else "GAP   "
        skill = f" -> {task['skill']}" if task["skill"] else ""
        print(f"{i:2d}. [{mark}] {task['subdomain']:32} {task['role']}{skill}")
    print(f"\n{len(body['tasks'])} task(s); {sum(1 for t in body['tasks'] if t['action'] == 'author')} gap(s)")
    return 0 if body["tasks"] else 1


def cmd_start(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    try:
        pid = orchestrator.Orchestrator(conn, taxonomy).start(
            args.name, args.objective, args.max_tasks,
            depth=args.depth, matches=args.matches)
    except Exception as exc:  # no match, duplicate name, db error
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"project {pid} '{args.name}' created")
    print(f"run `engos step` or `engos work --project {pid}`")
    return 0


def cmd_step(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    pid = _pid(conn, args)
    if pid is None:
        return 1
    result = orchestrator.Orchestrator(conn, taxonomy).step(pid)
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(f"{result.subdomain} [{result.status}] skill={result.skill} "
              f"exit={result.exit_code} {result.reason or ''}".strip())
    return 0 if result.status in {"verified", "blocked", "idle"} else 1


def cmd_work(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    pid = _pid(conn, args)
    if pid is None:
        return 1
    result = orchestrator.Orchestrator(conn, taxonomy).work(pid, args.limit)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for step in result["steps"]:
            print(f"{step['subdomain']:32} {step['status']:9} "
                  f"exit={step['exit_code']} {step['reason'] or ''}")
        print(f"\nproject {pid}: {result['status']}")
    return 0 if result["status"] in {"verified", "partial"} else 1


def cmd_status(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    pid = _pid(conn, args)
    if pid is None:
        return 1
    body = orchestrator.Orchestrator(conn, taxonomy).report(pid)
    if args.json:
        print(json.dumps(body, indent=2))
        return 0
    print(f"project {body['id']} '{body['name']}' [{body['status']}]")
    print(f"{body['objective']}\n")
    counts = "  ".join(f"{k}={v}" for k, v in sorted(body["counts"].items()))
    print(counts + "\n")
    _print_table(body["tasks"], ["subdomain", "action", "role", "skill", "status", "reason"])
    return 0


def cmd_report(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    pid = _pid(conn, args)
    if pid is None:
        return 1
    body = orchestrator.Orchestrator(conn, taxonomy).report(pid)
    if args.json:
        print(json.dumps(body, indent=2))
        return 0
    print(f"# Project {body['id']}: {body['name']}\n")
    print(f"**Objective:** {body['objective']}  ")
    print(f"**Status:** {body['status']}  ")
    print(f"**Created:** {body['created_at']}\n")
    print("| Task | Role | Skill | Status | Note |")
    print("|---|---|---|---|---|")
    for t in body["tasks"]:
        print(f"| `{t['subdomain']}` | {t['role']} | {t['skill'] or '—'} | "
              f"{t['status']} | {t['reason'] or ''} |")
    return 0


def cmd_coverage(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    data = coverage.report(conn, taxonomy, cfg.scaffolds)
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    _print_table(data["rows"], ["division", "title", "subdomains", "authored",
                                "scaffolded", "missing", "executable_percent",
                                "represented_percent"])
    t = data["totals"]
    print(f"\nrepresented {t['authored'] + t['scaffolded']}/{t['subdomains']} "
          f"({data['represented_percent']}%)  executable {t['authored']} "
          f"({data['executable_percent']}%)  scaffolds {t['scaffolded']}  "
          f"missing {t['missing']}")
    if data["conflicts"]:
        print("conflicts (scaffold and skill for the same subdomain): "
              + ", ".join(data["conflicts"]))
    return 0 if t["missing"] == 0 and not data["conflicts"] else 1


def cmd_projects(args, cfg) -> int:
    conn = connect(cfg.db)
    _print_table(project.list_projects(conn), ["id", "name", "status", "objective"])
    return 0


def cmd_stats(args, cfg) -> int:
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    conn = connect(cfg.db)
    skills = conn.execute("SELECT count(*) c FROM skills").fetchone()["c"]
    subs = conn.execute("SELECT count(*) c FROM subdomains").fetchone()["c"]
    records = conn.execute("SELECT count(*) c FROM records").fetchone()["c"]
    runs = conn.execute("SELECT count(*) c FROM runs").fetchone()["c"]
    projects = conn.execute("SELECT count(*) c FROM projects").fetchone()["c"]
    covered = len(graph.coverage(conn))
    print(f"skills indexed     {skills}")
    print(f"subdomains         {subs}")
    print(f"subdomains covered {covered} ({round(100 * covered / subs, 1) if subs else 0}%)")
    print(f"memory records     {records}")
    print(f"tool runs          {runs}")
    print(f"projects           {projects}")
    print()
    _print_table(graph.division_coverage(conn, taxonomy),
                 ["division", "title", "subdomains", "covered", "percent"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="engos",
                                     description="Engineering OS substrate")
    parser.add_argument("--db", help="override database path")
    parser.add_argument("--catalog", action="append",
                        help="catalog root (repeatable); default ~/.gemini/config/skills")
    parser.add_argument("--taxonomy", help="taxonomy JSON path")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("index", help="index skills and taxonomy")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("search", help="search skills and subdomains")
    p.add_argument("query")
    p.add_argument("-n", "--limit", type=int, default=10)
    p.add_argument("--kind", choices=["skill", "subdomain"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("skills", help="list indexed skills")
    p.add_argument("--division")
    p.set_defaults(func=cmd_skills)

    p = sub.add_parser("path", help="prerequisite order for a subdomain")
    p.add_argument("subdomain")
    p.set_defaults(func=cmd_path)

    p = sub.add_parser("ready", help="is a subdomain ready to attempt?")
    p.add_argument("subdomain")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ready)

    p = sub.add_parser("gaps", help="subdomains with no skill")
    p.add_argument("--division")
    p.set_defaults(func=cmd_gaps)

    p = sub.add_parser("team", help="assemble specialists for an objective")
    p.add_argument("objective")
    p.add_argument("-n", "--limit", type=int, default=4)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_team)

    p = sub.add_parser("run", help="run a skill tool in the sandbox")
    p.add_argument("skill")
    p.add_argument("tool")
    p.add_argument("args", nargs=argparse.REMAINDER)
    p.add_argument("--timeout", type=int, default=60)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("record", help="engineering memory")
    p.add_argument("action", choices=["add", "list", "search"])
    p.add_argument("--title", default="")
    p.add_argument("--claim", default="")
    p.add_argument("--evidence", type=int, default=1)
    p.add_argument("--status", default="hypothesis")
    p.add_argument("--project")
    p.add_argument("--source")
    p.add_argument("--tags")
    p.add_argument("--artifact")
    p.add_argument("--force", action="store_true")
    p.add_argument("--query", default="")
    p.add_argument("--status-filter", dest="status_filter")
    p.add_argument("--min-evidence", dest="min_evidence", type=int, default=1)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_record)


    p = sub.add_parser("plan", help="preview an execution plan")
    p.add_argument("objective")
    p.add_argument("-n", "--max-tasks", dest="max_tasks", type=int, default=16)
    p.add_argument("--depth", type=int, default=1, help="prerequisite levels (0=target only)")
    p.add_argument("--matches", type=int, default=1, help="number of matched subdomains")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("start", help="create a project from an objective")
    p.add_argument("objective")
    p.add_argument("--name", required=True)
    p.add_argument("-n", "--max-tasks", dest="max_tasks", type=int, default=16)
    p.add_argument("--depth", type=int, default=1, help="prerequisite levels (0=target only)")
    p.add_argument("--matches", type=int, default=1, help="number of matched subdomains")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("step", help="execute the next task")
    p.add_argument("--project", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_step)

    p = sub.add_parser("work", help="execute up to N tasks")
    p.add_argument("--project", type=int)
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_work)

    p = sub.add_parser("status", help="show project tasks")
    p.add_argument("--project", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("report", help="markdown project report")
    p.add_argument("--project", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("coverage", help="represented vs executable coverage")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_coverage)

    p = sub.add_parser("projects", help="list projects")
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser("stats", help="coverage summary")
    p.set_defaults(func=cmd_stats)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config()
    if args.db:
        cfg.db = Path(args.db).expanduser()
    if args.catalog:
        cfg.catalogs = [Path(c).expanduser() for c in args.catalog]
    if args.taxonomy:
        cfg.taxonomy = Path(args.taxonomy).expanduser()
    cfg.ensure()
    try:
        return args.func(args, cfg)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
