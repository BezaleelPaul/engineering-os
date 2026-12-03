# Engineering OS

A substrate for engineering intelligence: it knows the disciplines, indexes the
skills, checks prerequisites, remembers verified findings, and runs skill tools
under a sandbox — so specialists can be assembled per project instead of
creating one agent per skill.

**Status:** v1 substrate. See [ARCHITECTURE.md](ARCHITECTURE.md) for the
decisions and the explicit non-goals.

## What works now

| Layer | Command | Behaviour |
|---|---|---|
| Knowledge | `engos index` | indexes skills + 146 taxonomy subdomains into SQLite FTS5 |
| Retrieval | `engos search "controlled impedance"` | BM25 over skills and competencies |
| Competency graph | `engos path el.pcb-design` | prerequisite order, marking gaps |
| Readiness | `engos ready semi.rtl-design` | is every prerequisite covered by a skill? |
| Coverage | `engos gaps --division 09` | what the organisation cannot yet do |
| Teams | `engos team "reduce p95 ingest latency"` | roles + skills + missing prerequisites |
| Capability runtime | `engos run circuit-analysis divider.py --vin 12 --r1 10k --r2 2.2k` | sandboxed, recorded |
| Memory | `engos record add ...` | evidence-tagged; `verified` requires evidence ≥ 4 |

## Install

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
engos index
engos stats
```

Defaults: database `~/.engos/engos.db`, catalog `~/.gemini/config/skills`,
taxonomy `~/.gemini/repos/engineering-skills/taxonomy/engineering-taxonomy.json`.
Override with `--db`, `--catalog` (repeatable), `--taxonomy`, or the
`ENGOS_DB` / `ENGOS_CATALOGS` / `ENGOS_TAXONOMY` environment variables.

## Examples

```sh
$ engos team "design a controlled-impedance USB board"
Electronics Engineer (division 07)
  - pcb-impedance-design (L2, active)
  ! prerequisite gap: el.pcb-design needs el.signal-integrity

$ engos run pcb-impedance-design impedance.py width \
      --kind microstrip --target 50 --h 0.2 --er 4.3
microstrip: width 0.372 mm for 50 ohm (check: 50.0 ohm)
exit=0 duration=41ms digest=9c1f...

$ engos record add --title "1.6 mm FR-4" \
      --claim "50 ohm microstrip needs a 2.99 mm trace" \
      --evidence 5 --status verified --project board-a
```

## Design rules

1. Skills are capabilities; specialists are roles. A role loads skills; it is not
   defined by one.
2. The prerequisite graph decides what can be attempted.
3. Memory distinguishes `hypothesis` from `verified` by evidence level, not by
   confidence in the wording.
4. A tool runs only from its own `tools/` directory, with a timeout and an audit
   record.
5. No LLM is imported by the substrate. A `ModelRouter` plugs in at the
   orchestrator boundary; retrieval and planning work without it.

## Tests

```sh
pip install -e ".[dev]"
pytest
```

## Repository status

This is the runtime, not the knowledge. Skills and taxonomy live in
[`BezaleelPaul/engineering-skills`](https://github.com/BezaleelPaul/engineering-skills).
