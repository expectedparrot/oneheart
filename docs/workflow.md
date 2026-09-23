# Workflow

`oneheart` is designed around a pilot-first workflow.

## Phase 1: Bootstrap

Goal: create a project and study shell.

Commands:

- `oneheart init`
- `oneheart study create`
- `oneheart study set-interaction`

## Phase 2: Define the Study

Goal: define who is in the simulation, what varies, and what will be measured.

Commands:

- `oneheart agent add`
- `oneheart agent attribute-set`
- `oneheart treatment add`
- `oneheart treatment level-set` — required for the manipulation to actually land; see `study-design`
- `oneheart measurement add`

## Phase 3: Validate

Goal: confirm the study is structurally coherent and the runtime is usable.

Commands:

- `oneheart validate`
- `oneheart validate --check-env`
- `oneheart doctor`

## Phase 4: Generate a Pilot

Goal: generate a runnable Concordia pilot job from the structured study definition.

Command:

- `oneheart codegen pilot`

Outputs:

- `concordia_config.json`
- `run_pilot.py`
- `prompts.md` — the exact resolved prompts for the selected condition
- `README.md`
- `manifest.json`

## Phase 5: Review Prompts

Goal: confirm the prompts that will be sent to the simulation are correct *before*
spending API calls. This is mandatory — the runner refuses to start otherwise.

Read `oneheart_jobs/<study>/prompts.md` and look for:

- the agent system prompts include the level-specific treatment instruction
- any "Warning: no per-level instruction set" notes (run `treatment level-set` to fix)
- the resolved premise reflects what you intended for the selected condition
- measurement prompts are unambiguous and answerable from the transcript

## Phase 6: Run the Pilot

Goal: execute the generated file explicitly and inspect the resulting logs.

Command:

- `python oneheart_jobs/<study>/run_pilot.py --confirm-prompts`

Or, for durable confirmation across reruns of the same generation:

- `touch oneheart_jobs/<study>/prompts.acknowledged && python oneheart_jobs/<study>/run_pilot.py`

## Phase 7: Record and Review

Goal: preserve provenance and evaluate whether the study design is good enough to continue.

Commands:

- `oneheart run record`
- `oneheart export outcomes`

## What A Coding Agent Should Do

A coding agent should:

1. Run `oneheart status`
2. Read the returned phase and checklist
3. Use CLI mutations rather than hand-editing `.oneheart/studies/*.json`
4. Set per-level instructions with `oneheart treatment level-set` for every level of every treatment
5. Run `oneheart doctor` before code generation if environment status is unclear
6. After `codegen pilot`, read `prompts.md` and pass `--confirm-prompts` (or create the sentinel) before running
7. Generate a pilot before trying to scale up the study

## Full experiments

After pilot review, use `oneheart codegen experiment <study> --repetitions 2`,
inspect its manifest with `oneheart experiment run <manifest>`, and execute with
`--execute --confirm-prompts` within the authorized inference budget. See
`oneheart docs show experiments` for recovery and measurement exports.
