#!/usr/bin/env python3
"""Measure planning accuracy: keyword matcher vs a model router.

Usage:
  python3 scripts/eval_router.py                 # baseline only
  python3 scripts/eval_router.py --router ollama # both arms
  python3 scripts/eval_router.py --router ollama --model <name> --json

Each objective has an expected subdomain and a stratum. The report shows top-1
accuracy per stratum and overall, plus latency for the router arm. Exit 0 is a
measurement; `--require-beat-baseline` turns it into a gate.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engos import intelligence, plan, registry  # noqa: E402
from engos.config import Config  # noqa: E402
from engos.db import connect  # noqa: E402


def accuracy(rows: list[dict], key: str) -> dict:
    by_stratum: dict[str, list[bool]] = {}
    for row in rows:
        by_stratum.setdefault(row["stratum"], []).append(row[key])
    out = {name: sum(hits) / len(hits) for name, hits in by_stratum.items()}
    out["all"] = sum(r[key] for r in rows) / len(rows)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--objectives", default=str(ROOT / "benchmarks" / "objectives.json"))
    parser.add_argument("--router", choices=["none", "ollama"], default="none")
    parser.add_argument("--model")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--limit", type=int, help="evaluate only the first N objectives")
    parser.add_argument("--require-beat-baseline", action="store_true")
    args = parser.parse_args()

    cfg = Config().ensure()
    conn = connect(cfg.db)
    taxonomy = registry.load_taxonomy(cfg.taxonomy)
    items = json.loads(Path(args.objectives).read_text(encoding="utf-8"))
    if args.limit:
        items = items[:args.limit]

    router = None
    if args.router == "ollama":
        router = intelligence.OllamaRouter(model=args.model)

    rows = []
    for item in items:
        objective, expected = item["objective"], item["expected"]
        baseline = plan.match_subdomains(conn, taxonomy, objective)[:1]
        row = {
            "objective": objective,
            "expected": expected,
            "stratum": item["stratum"],
            "keyword": bool(baseline) and baseline[0] == expected,
            "keyword_pick": baseline[0] if baseline else None,
        }
        if router is not None:
            started = time.perf_counter()
            selected = plan.select_with_router(conn, taxonomy, objective, router)[:1]
            row["router_seconds"] = round(time.perf_counter() - started, 2)
            row["router"] = bool(selected) and selected[0] == expected
            row["router_pick"] = selected[0] if selected else None
        rows.append(row)

    report = {"items": len(rows), "keyword": accuracy(rows, "keyword")}
    if router is not None:
        report["router"] = accuracy(rows, "router")
        report["router_mean_seconds"] = round(
            sum(r["router_seconds"] for r in rows) / len(rows), 2)
    report["rows"] = rows

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{'objective':52} {'stratum':12} {'kw':>3} {'router':>7}")
        for row in rows:
            router_mark = ("-" if "router" not in row
                           else ("hit" if row["router"] else "miss"))
            print(f"{row['objective'][:50]:52} {row['stratum']:12} "
                  f"{'hit' if row['keyword'] else 'miss':>4} {router_mark:>7}")
            if not row["keyword"]:
                print(f"    keyword picked: {row['keyword_pick']} "
                      f"(expected {row['expected']})")
        print()
        for arm in ("keyword", "router"):
            if arm not in report:
                continue
            scores = report[arm]
            print(f"{arm:8} " + "  ".join(
                f"{name}={value:.0%}" for name, value in scores.items()))
        if "router_mean_seconds" in report:
            print(f"router latency: {report['router_mean_seconds']}s/objective")

    if args.require_beat_baseline and router is not None:
        if report["router"]["all"] <= report["keyword"]["all"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
