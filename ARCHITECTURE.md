# Engineering OS — Architecture Decision Record (v1)

**Status:** accepted · rev 0.2 · **Date:** 2026-12-03 · **Owner:** Bezaleel Paul

## Context

We have a validated engineering taxonomy (19 divisions, 146 subdomains, 584
graded competencies) and a standard for executable skills (Standard v1, 10
skills, 49 tests). The next temptation is to turn every skill into an agent.
That is the wrong shape: 2,000 electronics skills would become 2,000 agents,
each with duplicated context, no shared memory and no way to measure competence.

This record fixes the architecture before more code exists.

## Decision

Build an **Engineering OS**: a substrate with five layers, where skills are
capabilities, not agents.

```
            ┌──────────────────────────────┐
            │        Orchestrator          │  objectives → plans → teams
            └──────────────┬───────────────┘
     ┌─────────────────────┼─────────────────────┐
     │                     │                     │
┌────▼─────┐        ┌──────▼──────┐       ┌──────▼──────┐
│Specialist│        │  Capability │       │ Intelligence│
│  teams   │        │  runtime    │       │  (models)   │
└────┬─────┘        └──────┬──────┘       └──────┬──────┘
     │                     │                     │
     └──────────┬──────────┴──────────┬──────────┘
                │                     │
         ┌──────▼──────┐       ┌──────▼──────┐
         │  Knowledge  │       │   Memory    │
         │ taxonomy +  │       │ evidence-   │
         │   skills    │       │ tagged      │
         └─────────────┘       └─────────────┘
```

## Non-negotiable decisions

1. **One agent per role, not per skill.** A specialist loads the skills it needs
   at task time. The taxonomy division is the natural role boundary.
2. **The competency graph is the scheduler.** Prerequisites decide what can be
   attempted; readiness is computed, not assumed.
3. **Memory separates verified from hypothesised.** An AI-generated insight is
   `hypothesis` until it reaches evidence level 4 (reproduction) or 5
   (measurement). The store refuses to mark it `verified` otherwise.
4. **Execution is sandboxed and recorded.** Only `tools/` scripts inside a
   registered skill run; every run is logged with exit code, duration and output
   digest.
5. **No distributed infrastructure yet.** SQLite + FTS5 + local processes. A
   queue, graph database or vector store is added only when a measured limit is
   hit.
6. **Model-independent.** The orchestrator calls a `ModelRouter` interface.
   LiteLLM/Ollama/hosted models are interchangeable implementations; nothing in
   the substrate imports a provider SDK.
7. **Internal first.** The first customer is our own engineering work. The
   commercial platform is a later deployment of the same substrate, not a fork.

## Deviations from the original sketch (and why)

| Sketch | Chosen here | Reason |
|---|---|---|
| NetworkX for the graph | ~60 lines of stdlib DFS | graph is a DAG of ≤200 nodes; a dependency buys nothing yet |
| Vector store for retrieval | SQLite FTS5 (BM25) | exact technical terms matter more than semantics at this scale; embeddings can be added as a second index |
| One agent per skill | role agents + skill loading | avoids 2,000 duplicated contexts |
| Full research lab in v1 | Phase 4, after memory + runtime | a lab without verified memory just produces confident hypotheses |

## Scope of v1 (this repository)

| Layer | v1 status |
|---|---|
| Knowledge | **implemented** — index skills + taxonomy, FTS5 search |
| Competency graph | **implemented** — prereq order, readiness, coverage/gap |
| Memory | **implemented** — evidence-tagged records, retrieval, guard on `verified` |
| Capability runtime | **implemented** — sandboxed `tools/` execution with run log |
| Specialist teams | **implemented (deterministic)** — objective → skills → roles; no LLM |
| Intelligence | **implemented (opt-in)** — `OllamaRouter` over HTTP; keyword fallback stays the default |
| Orchestrator | **implemented** — plan → execute → verify → remember, project state, resumable |
| Research lab | out of scope for v1 |

## What we deliberately do not build yet

- A long-running autonomous loop that edits repositories.
- Automatic skill authoring from web research.
- A proprietary model or fine-tune.
- A hosted multi-tenant service.

Each requires the previous layer to have measured evidence. Building them now
would produce a demo, not an operating system.

## Addendum — the router is measured, not assumed

`ModelRouter` is implemented against Ollama's `/api/chat` with `temperature=0`,
a timeout, and no provider SDK. It is **opt-in** (`--router ollama`); the
deterministic matcher remains the default.

Planning is a two-stage process: keyword scoring produces 12 candidates, then the
model picks up to 3 ids from that list. If the model is unavailable, returns
prose, or names an id outside the candidates, the plan falls back to keywords.
A model outage degrades planning quality; it cannot break the OS.

`benchmarks/objectives.json` holds 20 objectives in three strata: easy,
adversarial (where the literal keyword is the wrong answer), and multi-domain.
`scripts/eval_router.py` reports top-1 accuracy per stratum for both arms. The
keyword baseline is recorded before the router is allowed to gate anything.

**Outcome:** the 3B local model scored 35% versus 70% for keywords, regressing
easy objectives from 100% to 25%. It does not ship. The only positive signal is
multi-domain (17% → 50%), which motivates a hybrid that consults the model only
when keyword confidence is low. That hypothesis must be tested on a development
set; this 20-objective set is now the test set.

## Success criteria for v1

1. `engos index` ingests 780+ skills and 146 subdomains in under 5 seconds.
2. `engos team "reduce p95 latency of the ingest pipeline"` returns roles with
   concrete skills and named prerequisite gaps.
3. A memory record cannot be marked `verified` at evidence level ≤ 3.
   An orchestrator task cannot be marked `verified` unless its acceptance
   command exits 0; failures become `hypothesis` records, not successes.
4. Running a non-`tools/` path is refused.
5. Every claim in this document maps to code and a test.


---

## Addendum — orchestrator v0.2

The loop is implemented in `engos/orchestrator.py`. Four rules define it:

1. **Only verifiable work executes.** A task's acceptance command is the skill's
   own test suite. No test suite → `blocked`, not "done".
2. **In-plan prerequisites must verify.** A pending task whose prerequisite task
   is not `verified` stays `blocked`.
3. **Out-of-plan prerequisites are explicit assumptions.** If a prerequisite has
   no task but is covered by a skill, the task may run and the assumption is
   recorded in the result and the memory claim. Any assumption forces the
   project to end `partial`, never `verified`.
4. **Uncovered prerequisites block.** "No skill covers X" is a real answer; the
   plan becomes a work order for authoring, not a fake success.

Planning matches objectives with a deterministic scorer: title/id match 3,
covering-skill description match 2, competency body match 1. Skill coverage was
added after "make the test suite able to fail" matched chip DFT (`semi.dft`,
because its title contains "Test") instead of `se.testing`. The lesson: a plan
that cannot be executed should not outrank one that can.

A second matcher lesson from the AI chain: `"train a deep learning model and
check gradients"` matched `ai.math-foundations`, not `ai.deep-learning`, because
the word *gradients* is stronger in the math skill. Rewording to
`"train a neural network with gradient descent"` matched correctly. Keyword
scoring cannot infer intent; this is the concrete case for `ModelRouter`, and the
reason its evaluation set must include objectives where the target is not the
most literally-matching word.

A registry fix landed alongside it: skill identity is the directory name, not
frontmatter `name`. Several third-party Flutter skills declare a generic
`name` (`animations`, `bloc`) in a prefixed directory (`vgv-animations`), which
collapsed distinct skills under one id. The catalog addresses skills by
directory; the registry now does too.

Project states: `planned → active → verified | partial | failed`.

- `verified`: every task verified, zero assumptions, zero blocked.
- `partial`: terminal work plus any blocked task or assumption.
- `failed`: any acceptance check failed.

At the time of writing, the first hardware objective has been verified
end-to-end after authoring the two missing foundations:

```
$ engos plan "design a controlled impedance USB board" --depth 2
1. [verify] xd.applied-physics       -> applied-physics
2. [verify] ee.circuit-fundamentals  -> circuit-analysis
3. [verify] el.digital-logic         -> digital-logic
4. [verify] el.pcb-design            -> pcb-impedance-design

$ engos work --limit 6
project 3: verified        # 4/4 tasks, 0 assumptions, 0 gaps
```

Before those two skills existed the same objective ended `partial` with
`missing prerequisite skills: xd.applied-physics, el.digital-logic`. The gate
did its job: it named the missing work instead of papering over it.
