# Benchmarks and experiments

## Planning router (evaluated, rejected)

- `objectives.json` — 20 objectives: 8 easy, 6 adversarial, 6 multi-domain.
- `results/router-2026-12-03.md` — report and verdict.
- `results/router-2026-12-03.json` — raw per-objective output.

Result: a local 3B model scored **35%** top-1 versus **70%** for the deterministic
matcher (easy 25% vs 100%, adversarial 33% vs 83%, multi-domain 50% vs 17%). The
router code was removed after the experiment; these files are evidence, and the
objectives are a held-out test set for any future attempt.

## Reproduce the deterministic baseline

```sh
python3 -c "
import json
from engos import plan, registry
from engos.config import Config
from engos.db import connect
cfg = Config().ensure(); conn = connect(cfg.db)
tax = registry.load_taxonomy(cfg.taxonomy)
items = json.load(open('benchmarks/objectives.json'))
hits = sum(1 for i in items
           if plan.match_subdomains(conn, tax, i['objective'])[:1] == [i['expected']])
print(f'{hits}/{len(items)} = {hits/len(items):.0%}')
"
```

Expected: `14/20 = 70%`.

## Skill benchmarks

Each skill carries `benchmarks/protocol.md`; none has been run yet. Results go
under `benchmarks/results/` and are append-only.
