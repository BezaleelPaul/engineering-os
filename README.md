# Engineering OS

A substrate for engineering intelligence: it knows the disciplines, indexes the
skills, checks prerequisites, remembers verified findings, and runs skill tools
under a sandbox — so specialists can be assembled per project instead of
creating one agent per skill.

**Status:** v0.2 — orchestrator included. See [ARCHITECTURE.md](ARCHITECTURE.md) for the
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
| Orchestrator | `engos start "..." --name p1` then `engos work` | plan → run acceptance → verify → remember |
| Projects | `engos status`, `engos report` | resumable state, markdown report |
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

## Orchestrator

```sh
$ engos plan "design a controlled impedance USB board"
 1. [verify] ee.circuit-fundamentals      Electrical Engineer -> circuit-analysis
 2. [GAP   ] el.digital-logic             Electronics Engineer
 3. [verify] el.pcb-design                Electronics Engineer -> pcb-impedance-design

$ engos start "design a controlled impedance USB board" --name usb-board
$ engos work --project 1 --limit 4
ee.circuit-fundamentals          verified  exit=0 project active
el.pcb-design                    blocked   exit=None prerequisites not verified: el.digital-logic

project 1: partial
```

Three rules make this more than a task list:

1. **A task is `verified` only when its acceptance command exits 0.** For a
   covered subdomain that command is the skill's own test suite.
2. **A blocked prerequisite blocks its dependants.** The project stays `partial`
   and the gap is recorded as an evidence-2 hypothesis, not papered over.
3. **Assumptions are visible.** A prerequisite that is out of plan but covered by
   a skill is recorded as an assumption in the task result and the memory claim;
   any assumption caps the project at `partial`, never `verified`.

A real run that can proceed, and one that correctly cannot:

```
$ engos start "constrained random functional verification" --name rtl --depth 0
$ engos work --project 2
semi.verification   verified  exit=0 project partial
# memory: Verified rtl-design-review (evidence 4)
#   assumed prerequisites not verified here: semi.rtl-design, el.hardware-verification

$ engos start "design a controlled impedance USB board" --name usb
$ engos work --project 1
ee.circuit-fundamentals  blocked  missing prerequisite skills: xd.applied-physics
el.pcb-design            blocked  missing prerequisite skills: el.digital-logic
```

### First fully verified chain

```
$ engos plan "design a controlled impedance USB board" --depth 2
1. [verify] xd.applied-physics       -> applied-physics
2. [verify] ee.circuit-fundamentals  -> circuit-analysis
3. [verify] el.digital-logic         -> digital-logic
4. [verify] el.pcb-design            -> pcb-impedance-design

$ engos work
xd.applied-physics       verified  exit=0
ee.circuit-fundamentals  verified  exit=0
el.digital-logic         verified  exit=0
el.pcb-design            verified  exit=0

project 3: verified
```

Four capability suites, zero assumptions, zero gaps. The same objective ended
`partial` yesterday because the two foundation skills did not exist yet.

### Second chain (software)

```
$ engos plan "make the test suite able to fail" --depth 4
1. [verify] cs.discrete-mathematics  -> discrete-mathematics
2. [verify] cs.data-structures       -> algorithm-selection
3. [verify] cs.algorithms            -> algorithm-selection
4. [verify] se.architecture          -> software-architecture
5. [verify] se.design-patterns       -> design-patterns
6. [verify] se.testing               -> testing

$ engos work --limit 8
project 5: verified                  # 6/6 tasks, 0 assumptions
```

Two independent chains now verify end-to-end: physics → circuits → logic → PCB,
and discrete math → algorithms → architecture → testing.

### Third chain (AI)

```
$ engos plan "train a neural network with gradient descent" --depth 3
1. [verify] cs.discrete-mathematics  -> discrete-mathematics
2. [verify] ai.math-foundations      -> ml-math-foundations
3. [verify] cs.data-structures       -> algorithm-selection
4. [verify] cs.algorithms            -> algorithm-selection
5. [verify] ai.deep-learning         -> deep-learning-training

$ engos work --limit 8
project 6: verified                  # 5/5 tasks

$ engos start "evaluate a classifier with precision and recall" --name ai-eval --depth 3
$ engos work
project 7: verified                  # 3/3 tasks
```

Three domains now verify with the same substrate: hardware, software, AI.

### Fourth chain (systems)

```
$ engos plan "diagnose packet loss and MTU problems on the network" --depth 4
1. [verify] cs.discrete-mathematics  -> discrete-mathematics
2. [verify] cs.data-structures       -> algorithm-selection
3. [verify] cs.concurrency           -> concurrency
4. [verify] sys.linux-administration -> linux-administration
5. [verify] sys.networking           -> networking

$ engos work
project 8: verified                  # 5/5 tasks, 0 assumptions
```

Four domains: hardware, software, AI, systems.

### Fifth chain (security)

```
$ engos plan "audit the application for authorization gaps and leaked secrets" --depth 3
1. [verify] cs.discrete-mathematics  -> discrete-mathematics
2. [verify] cs.data-structures       -> algorithm-selection
3. [verify] cs.algorithms            -> algorithm-selection
4. [verify] cs.complexity-theory     -> algorithm-selection
5. [verify] cs.cryptography          -> cryptography
6. [verify] se.architecture          -> software-architecture
7. [verify] se.api-design            -> api-contract-design
8. [verify] se.application-security  -> application-security

$ engos work --limit 10
project 9: verified                  # 8/8 tasks, 0 assumptions
```

### Sixth and seventh chains (delivery, debugging)

```
$ engos plan "make the CI pipeline deploy safely" --depth 5
  ... se.version-control -> git-history-safety
  ... se.delivery-devops -> delivery-devops
project 10: verified                 # 8/8 tasks

$ engos plan "find the root cause of an intermittent bug" --depth 5
  ... se.testing -> testing
  ... se.debugging -> debugging
project 11: verified                 # 7/7 tasks
```

With these, every `se.*` subdomain is covered by an authored skill: architecture,
design, testing, version control, API design, application security, delivery and
debugging. The software division is end to end.

### Depth matters

The same objective at two depths:

- `--depth 2` verified all three tasks but ended `partial`: `xd.applied-physics`
  was outside the plan and only assumed.
- `--depth 3` included it, verified 4/4, and ended `verified`.

That is the assumption rule working, not a flake.

### Mechanical opening

```
$ engos plan "validate a CAD mesh before simulation" --depth 3
1. xd.applied-physics       -> applied-physics
2. mech.statics-dynamics    -> statics-dynamics
3. mech.cad                 -> mechanical-cad
4. tool.cad-cae             -> cad-tools
project 17: verified                 # 4/4 tasks
```

Mechanical engineering is no longer a blank division. Division 19 is now 5 of 6;
only `tool.lab-safety` remains, blocked by `ee.electrical-safety`.

### Materials opening

```
$ engos plan "identify a phase from an XRD pattern" --depth 3
1. cs.discrete-mathematics  -> discrete-mathematics
2. ai.math-foundations      -> ml-math-foundations
3. res.statistics           -> engineering-skill-quality-assurance
4. xd.applied-physics       -> applied-physics
5. mat.crystal-structure    -> crystal-structure
6. mat.characterization     -> materials-characterization
project 18: verified                 # 6/6 tasks
```

Structure and measurement are now executable.

### Thermodynamics chain

```
$ engos plan "read a binary phase diagram with the lever rule" --depth 2
1. xd.applied-physics    -> applied-physics
2. chem.thermodynamics   -> thermodynamics
3. mat.crystal-structure -> crystal-structure
4. mat.phase-thermodynamics -> phase-equilibria
project 19: verified                 # 4/4 tasks
```

### Materials-mechanics chain

```
$ engos plan "calculate stress in a shaft under combined loading" --depth 3
1. xd.applied-physics       -> applied-physics
2. chem.thermodynamics      -> thermodynamics
3. mat.crystal-structure    -> crystal-structure
4. mat.phase-thermodynamics -> phase-equilibria
5. mat.mechanical-behavior  -> mechanical-behavior
6. mech.statics-dynamics    -> statics-dynamics
7. mech.materials-mechanics -> materials-mechanics
project 20: verified                 # 7/7, zero assumptions
```

The chain needed two skills, not one: `mat.mechanical-behavior` unlocked the
prerequisites, but the target itself still required `mech.materials-mechanics`.
The graph said so before any work started.

### Quality and review

```
$ engos plan "set up statistical process control and capability" --depth 3
  ... res.statistics -> statistical-inference
  ... ind.quality-engineering -> quality-engineering
project 21: verified                 # 4/4

$ engos plan "review a manuscript and write a referee report" --depth 3
  ... res.literature-review -> engineering-attribution
  ... res.statistics -> statistical-inference
  ... res.peer-review -> peer-review
project 22: verified                 # 5/5
```

Two planner fixes came out of this: the most specific skill now wins (a skill
with one `taxonomy_ref` beats an umbrella skill with three), and `res.statistics`
now resolves to `statistical-inference` rather than the QA skill that also
mentions it.

### Electrical tail, part 1

```
$ engos plan "design a 24V to 12V buck converter" --depth 3
1. xd.applied-physics      -> applied-physics
2. ee.circuit-fundamentals -> circuit-analysis
3. ee.analog-electronics   -> analog-electronics
4. ee.magnetics            -> magnetics
5. ee.power-electronics    -> power-electronics
project 23: verified                 # 5/5
```

`ee.electrical-safety` and `tool.lab-safety` complete the tail:

```
$ engos plan "plan safe work on a 230V supply" --depth 5
1. xd.applied-physics      -> applied-physics
2. ee.circuit-fundamentals -> circuit-analysis
3. ee.analog-electronics   -> analog-electronics
4. ee.magnetics            -> magnetics
5. ee.power-electronics    -> power-electronics
6. ee.electrical-safety    -> electrical-safety
7. tool.lab-safety         -> lab-safety
project 24: verified                 # 7/7
```

Division 19 is **complete (6/6)**.

### Electrical complete

```
$ engos plan "size a motor and gearbox for a robot joint" --depth 3
1. xd.applied-physics      -> applied-physics
2. ee.circuit-fundamentals -> circuit-analysis
3. ee.analog-electronics   -> analog-electronics
4. ee.magnetics            -> magnetics
5. ee.power-electronics    -> power-electronics
6. ee.electric-machines    -> electric-machines
project 25: verified                 # 6/6
```

**Electrical is 7/7.**

### Computer science complete

```
$ engos plan "design a small configuration language" --depth 1
1. cs.discrete-mathematics -> discrete-mathematics
2. cs.programming-languages -> programming-languages
project 26: verified                 # 2/2
```

**Computer science is 7/7**, the fourth complete division after software,
electrical and tools.

### Research methodology complete

```
$ engos plan "draft a paper with a defensible claim" --depth 2
1. res.literature-review   -> engineering-attribution
2. res.scientific-writing  -> scientific-writing
project 27: verified                 # 2/2
```

**Division 18 is 6/6**, the fifth complete division.

### Economics, sustainability, human factors

```
project 28: verified   # NPV decision, 4/4
project 29: verified   # carbon comparison, 6/6
project 30: verified   # task success, 4/4
```

Division 17 is now **7/7**: the mechatronics chain needed four skills —
microcontrollers, kinematics, dynamics control and the integration skill — not the
three I first estimated. It also opened robotics at 2/9.

```
$ engos plan "budget the control loop latency for a mechatronic device" --depth 7
... 14 tasks, 0 gaps
project 31: verified                 # 14/14
```

Nineteen complete divisions — all of them: computer science, software, AI,
data, systems, hardware, electrical, electronics, semiconductor, mechanical,
materials, chemical, civil, robotics, industrial, aerospace, cross-disciplinary,
research and tools.

### Robotics: estimation, SLAM, planning

```
$ engos plan "evaluate SLAM trajectory error against ground truth" --depth 8
... 10 tasks, 0 gaps
project 33: verified                 # 10/10
```

Projects 32 and 34 verified the estimation and planning halves of the same chain.

Middleware and safety closed the next two:

```
project 35: verified   # QoS diagnosis, 5/5
project 36: verified   # required PL, 13/13
```

The last two gaps needed one foundation each, and both foundations were worth
writing on their own terms:

```
project 37: verified   # bearing + motor selection, 14/14
project 38: verified   # policy evaluation, 16/16
```

**Robotics is 9/9**, the seventh complete division. `mech.machine-design` and
`ai.reinforcement-learning` also open mechanical and AI, now 4/8 each.

### AI: language, vision, operations, agents

```
project 39: verified   # tokenizer and context cost, 6/6
project 40: verified   # conv shapes and IoU, 6/6
project 41: verified   # drift and rollback, 11/11
project 42: verified   # agent trajectory, 10/10
```

**AI is 8/8**, the eighth complete division. Four skills did it because the two
deep-learning foundations were already verified — the same leverage that closed
robotics.

### Electronics: firmware, timing, compliance

```
project 43: verified   # fixed point, 7/7
project 44: verified   # FPGA timing, 4/4
project 45: verified   # EMC margin, 7/7
```

**Electronics is 8/8**, the ninth complete division. It only needed three skills
because `pcb-impedance-design` and `rtl-design-review` already covered two
subdomains each.

### Mechanical: thermal, fluids, FEA, manufacturing

```
project 46: verified   # heat exchanger, 2/2
project 47: verified   # pump and pipe, 4/4
project 48: verified   # FEA verification, 8/8
project 50: verified   # process + stack-up, 9/9
```

**Mechanical is 8/8**, the tenth complete division. Project 49 exposed a planner
ambiguity rather than a gap: "stack tolerances to check an assembly fits" matched
`machine-design` (fits and tolerances) instead of `manufacturing`. It verified a
real skill, just not the intended one, so the manufacturing chain was re-run under
a clearer objective and project 50 is the one that counts.

### Materials: alloys, polymers, ceramics, semiconductors

```
project 51: verified   # carbon equivalent, 6/6
project 52: verified   # copolymer Tg, 5/5
project 53: verified   # Weibull reliability, 5/5
project 54: verified   # doping and resistivity, 3/3
```

**Materials is 8/8**, the eleventh complete division. The same planner trap
appeared again — "welded frame" matched `rob.kinematics` on the word "frame" — so
the objective was reworded to "steel alloy ... carbon equivalent" before the count
was accepted. Rewording is not fixing the matcher; the mismatch is recorded here
rather than hidden.

### Data engineering opens

```
project 55: verified   # normalisation, 3/3
project 56: verified   # join cost, 4/4
project 57: verified   # storage engine, 6/6
project 58: verified   # DAG pipeline, 5/5
```

And closes:

```
project 59: verified   # ratio metric, 7/7
project 60: verified   # late events, 7/7
project 61: verified   # quorum R/W, 8/8
project 62: verified   # data contract, 12/12
```

**Data is 8/8**, the twelfth complete division. The matcher needed rephrasing twice
more — "strong consistency" matched ceramic alloys, "data contract" matched
`api-design` — so the objectives name the objects (`replication quorum R and W`,
`schema compatibility freshness and volume`). Three divisions have now exposed the
same weakness: keyword scoring over shared English words.

### Systems opens

```
project 63: verified   # kernel unwind, 5/5
project 64: verified   # expression compiler, 4/4
project 65: verified   # scaling model, 6/6
```

And closes:

```
project 66: verified   # VM exit overhead, 6/6
project 67: verified   # register bitfield, 10/10
project 68: verified   # cgroup limits, 7/7
```

**Systems is 8/8**, the thirteenth complete division. The chain held: kernel first,
then drivers and virtualisation in parallel, then containers.

### Industrial opens

```
project 69: verified   # assignment, 6/6
project 70: verified   # takt and balance, 1/1
project 71: verified   # task schedulability, 9/9
project 72: verified   # lifting index, 5/5
```

Industrial is **8/8**, the fourteenth complete division.

### Hardware opens

```
project 76: verified   # execution time, 6/6
project 77: verified   # pipeline CPI, 7/7
project 78: verified   # roofline, 8/8
project 79: verified   # thermal budget, 5/5
```

Hardware is **4/8**. Memory, I/O, motherboard integration and bring-up depend on
the architecture skill and are reachable now; `hw.thermal-mechanical` also unblocks
`semi.packaging`.

And closes:

```
project 80: verified   # AMAT, 7/7
project 81: verified   # PCIe bandwidth, 10/10
project 82: verified   # VRM phases, 12/12
project 83: verified   # DPPM, 18/18
```

**Hardware is 8/8**, the fifteenth complete division. The shared catalog already
had a `motherboard-design` skill, so the installer refused ours; it was renamed
`motherboard-integration` rather than overwriting. The taxonomy id is still
`hw.motherboard-design`.

### Semiconductor opens and closes

```
project 84: verified   # MOS bias, 4/4
project 85: verified   # lithography, 5/5
project 86: verified   # placement wire delay, 9/9
project 87: verified   # scan test, 13/13
project 88: verified   # solder fatigue, 10/10
project 89: verified   # yield model, 9/9
```

**Semiconductor is 8/8**, the sixteenth complete division. `rtl-design-review`
already covered two of its subdomains, so six skills closed it — and only after
`hw.thermal-mechanical` unblocked packaging.

### Chemical opens

```
project 90: verified   # recycle balance, 3/3
project 91: verified   # tube HTC, 6/6
project 92: verified   # PID tuning, 7/7
project 93: verified   # LOPA and SIL, 9/9
```

Chemical is **5/8**. Reaction engineering and separations are ready; scale-up follows
from both.

And closes:

```
project 94: verified   # reactor sizing, 5/5
project 95: verified   # distillation stages, 7/7
project 96: verified   # impeller scale-up, 10/10
```

**Chemical is 8/8**, the seventeenth complete division. The recycle constraint from
the first batch carried through: `X + r ≤ 1` is the same arithmetic in the reactor
sizing and the flowsheet balance.

### Aerospace opens

```
project 97: verified    # wing lift, 5/5
project 98: verified    # column buckling, 8/8
project 99: verified    # DAL mapping, 12/12
project 100: verified   # thrust and TSFC, 6/6
```

Aerospace is **4/8**. Flight dynamics, space systems and certification are ready;
GNC follows flight dynamics, so the last four form one chain.

And closes:

```
project 101: verified   # climb and turn, 15/15
project 102: verified   # PN guidance, 19/19
project 103: verified   # delta-v budget, 13/13
project 104: verified   # certification evidence, 13/13
```

**Aerospace is 8/8**, the eighteenth complete division. GNC drew on the robotics
estimation work from another division — the deepest cross-division prerequisite
chain in the taxonomy, nineteen tasks.

### Civil completes the taxonomy

```
project 109: verified   # RC reinforcement, 10/10
project 110: verified   # bearing capacity, 6/6
project 111: verified   # stopping sight distance, 9/9
project 112: verified   # earned value forecast, 5/5
```

**Civil is 8/8**, the nineteenth and final division. The taxonomy is **146/146
executable (100%)**, with zero scaffolds and zero missing subdomains. Every one of
the 584 competencies now has a skill that can be planned, run and verified.

## Planning (no model in the loop)

Planning is deterministic: title/id scoring over the taxonomy, with skill text as
a secondary signal, then prerequisite expansion. It is fast (7 ms), reproducible,
and fails visibly.

A local 3B model was evaluated as a router and **rejected**: 35% top-1 accuracy
against 70% for the matcher, with easy objectives regressing from 100% to 25%.
It did improve multi-domain objectives (17% to 50%), which is recorded as the one
open hypothesis. The router code was removed rather than left dormant; the data
is kept in `benchmarks/results/` and the 20 objectives remain a held-out test set.

## Coverage is two numbers

```
$ engos coverage
represented 146/146 (100.0%)  executable 106 (72.6%)  scaffolds 40  missing 0
```

*Represented* means the taxonomy maps the subdomain and a scaffold exists.
*Executable* means a validated skill can actually do the work. The orchestrator
only plans executable subdomains; scaffolds are a work order, never a claim.

## Design rules

1. Skills are capabilities; specialists are roles. A role loads skills; it is not
   defined by one.
2. The prerequisite graph decides what can be attempted.
3. Memory distinguishes `hypothesis` from `verified` by evidence level, not by
   confidence in the wording.
4. A tool runs only from its own `tools/` directory, with a timeout and an audit
   record.
5. No LLM is imported by the substrate. A router was evaluated and removed;
   retrieval, planning and execution work without one.

## Tests

```sh
pip install -e ".[dev]"
pytest
```

## Repository status

This is the runtime, not the knowledge. Skills and taxonomy live in
[`BezaleelPaul/engineering-skills`](https://github.com/BezaleelPaul/engineering-skills).
