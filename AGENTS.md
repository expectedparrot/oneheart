# Agent Guide for OneHeart

OneHeart is a local, JSON-first CLI for designing auditable multi-agent social
simulations and generating resumable Concordia pilot and experiment runners. It owns study design,
validation, code generation, provenance, and exports; it does not silently run
remote inference.

## Start here

Install from GitHub or a local checkout, then ask the CLI for state-aware
guidance:

```bash
pip install "git+https://github.com/expectedparrot/oneheart.git"
oneheart agent-start
```

In a project, rerun `oneheart agent-start` or `oneheart status` after material
changes. Do not edit `.oneheart/` directly.

## Canonical workflow

```bash
oneheart init <project> --title "..."
cd <project>
oneheart study create <study> --title "..." --description "..."
oneheart study set-interaction <study> --premise "..." \
  --protocol ordered_dialogue --max-turns 8 --game-master dialogic
oneheart agent add <study> <agent> --name "..." --role "..." \
  --goal "..." --prefab conversational
oneheart measurement add <study> <measure> --kind outcome \
  --response-type numeric --agent game_master --prompt "..."
oneheart validate <study> --check-env
oneheart codegen pilot <study>
```

Inspect `prompts.md`, `concordia_config.json`, and `run_pilot.py` before running
generated code. Remote inference may cost money and requires explicit user
approval. Never expose or commit credentials. After a run, record its outputs
with `oneheart run record` and export outcomes or transcripts through the CLI.

## Design discipline

- Start with two to four agents, one legible treatment contrast, a short turn
  limit, one primary outcome, and a manipulation check.
- Separate public biography from private context.
- Give every focal agent a role and goal; for dialogue protocols, prefer the
  conversational prefab.
- Define a behavioral instruction for every treatment level.
- Treat generated code as a derived artifact. The study under `.oneheart/` is
  the durable design record.
- A plausible transcript is not evidence of a treatment effect. Replicate
  conditions and inspect manipulation fidelity before interpreting outcomes.

Use `oneheart docs list` and `oneheart docs show <topic>` for the complete
offline documentation.

## Experiments and recovery

Use `oneheart codegen experiment <study> --repetitions N` for a condition grid.
Inspect with `oneheart experiment run <manifest>`; paid execution requires
`--execute --confirm-prompts` within the user-approved budget. Use bounded
`--workers`; execution stops new scheduling after a failure. Diagnose before
resuming the same manifest. The runner preserves logs and completed measurements.
Use `--retry-failed-measurements` only when deliberately replacing an invalid
extraction; ordinary resume reuses its saved raw response.

Batch runs are recorded automatically, including pending and failed rows.
`export outcomes` exports actual measurement values with conditions and run
status. Smoke runs and transcript duplicates are not independent observations.
Read `oneheart docs show experiments` before batch execution.
