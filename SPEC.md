# OneHeart CLI Specification

`oneheart` is a JSON-first, agent-facing command-line tool for designing and running
Concordia-based social simulations as reproducible studies. It is intended to replace a
prompt-heavy skill with a structured CLI that an agent can use to:

- initialize a study project
- register the scenario, agents, variables, measurements, and treatments
- inspect current workflow state
- generate Concordia-ready code and config artifacts
- record runs and analysis notes under a local `.oneheart/` directory

The CLI is modeled on the other tools in this parent directory: Typer-based, local-first,
JSON by default, embedded docs, workflow-aware, and explicit about provenance.

---

## Goals

- Make simulation setup incremental and scriptable instead of depending on one large prompt.
- Store all study definition state under a project-local `.oneheart/` directory.
- Let agents build a study through many small CLI commands with clear validation failures.
- Generate inspectable code and config artifacts for Concordia without silently running them.
- Preserve a record of generated artifacts, simulation runs, seeds, models, and notes.
- Support pilot-first workflows, then full-condition sweeps, then analysis handoff.

## Non-Goals For V1

- Running Concordia internally as a library.
- Hiding Concordia assumptions behind a black box.
- Full GUI or browser-based authoring.
- Distributed job orchestration.
- Automatic causal identification or statistical analysis beyond structured export hooks.
- Replacing domain judgment about whether a simulation is substantively valid.

---

## Philosophy

**Small commands over giant specs.** Agents recover better from `oneheart agent add ...`
than from repairing a hand-authored 400-line JSON file.

**The study definition is explicit state.** The CLI owns the canonical study record under
`.oneheart/`. Generated files are artifacts derived from that state.

**Code generation is a boundary, not an implementation detail.** `oneheart` produces files
to inspect, edit, and run. It does not silently consume tokens or launch expensive jobs.

**Pilot before scale.** The happy path is: define study, validate, generate pilot runner,
review, then generate factorial experiment runner.

**Agents are first-class users.** JSON is the default output. Every error includes a
recovery hint. Every successful command can include recommended next steps.

---

## Environment Contract

`oneheart` itself is a local CLI package, but the generated simulation runners depend on a
working Concordia runtime. V1 should make this dependency explicit and testable.

### Required Runtime For Generated Artifacts

Generated Concordia runners target the EDSL-compatible Concordia environment used by the
Expected Parrot workflow. The spec should not assume that plain Concordia or an arbitrary
fork is sufficient.

The tool must define:

- which Concordia package or fork is expected
- the minimum supported Python version for generated runners
- whether EDSL extras or companion packages are required
- how the environment should be checked before code generation or run recording

### Environment States

`oneheart` should classify the environment into one of these states:

| State | Meaning |
| --- | --- |
| `ok` | Concordia runtime is importable and matches expected capabilities. |
| `missing` | Concordia runtime is not importable. |
| `incompatible` | Concordia is importable but does not expose required APIs or fork-specific behavior. |
| `unknown` | Environment could not be conclusively checked. |

### Required Checks

Environment checks should verify at minimum:

- active Python version is supported
- Concordia imports successfully
- expected Concordia modules used by generated code import successfully
- EDSL-related integration points required by generated runners are available
- optional packages referenced by selected codegen features are installed

If a future implementation can detect an exact fork or version marker, it should do so and
report the resolved value in the JSON output.

---

## Project Layout

A OneHeart project is a normal directory containing `.oneheart/project.json`. Commands find
the project by walking upward from `cwd`, or by using `--project <path>`.

```text
study_name/
  .oneheart/
    project.json
    docs/
      overrides/
    studies/
      hiring_negotiation.json
    generated/
      gen_20260425T181500Z_hiring_negotiation/
        manifest.json
        concordia_config.json
        run_pilot.py
        run_experiment.py
        conditions.csv
        README.md
    runs/
      pilot_20260425T190011Z/
        meta.json
        notes.md
        inputs/
        outputs/
    analyses/
      analysis_20260425T204355Z.json
    exports/
      outcomes.csv
  oneheart_jobs/
    hiring_negotiation/
      run_pilot.py
      run_experiment.py
      concordia_config.json
      conditions.csv
```

`project.json`:

```json
{
  "id": "uuid",
  "title": "Hiring Negotiation Study",
  "schema_version": 1,
  "created_at": "2026-04-25T18:15:00Z",
  "default_model": "gpt-5.4",
  "default_output_dir": "oneheart_jobs"
}
```

### Layout Rules

- `.oneheart/studies/` stores the canonical study definitions.
- `.oneheart/generated/` is append-only provenance for generated artifacts.
- `oneheart_jobs/` holds working copies that agents may inspect and edit.
- `.oneheart/runs/` stores metadata about executed pilots or experiment sweeps.
- Commands never assume a global active study; they require a study id or a default set by
  explicit command.

---

## Output Contract

Every command emits one JSON object to stdout by default:

```json
{
  "command": "oneheart status",
  "status": "ok",
  "project_root": "/path/to/project",
  "data": {},
  "artifacts": {},
  "warnings": [],
  "errors": [],
  "next_steps": []
}
```

Failures use the same envelope:

```json
{
  "command": "oneheart codegen experiment hiring_negotiation",
  "status": "error",
  "project_root": "/path/to/project",
  "data": {},
  "artifacts": {},
  "warnings": [],
  "errors": [
    {
      "code": "MISSING_MEASUREMENT",
      "message": "Study 'hiring_negotiation' has no outcome measurements.",
      "context": {"study": "hiring_negotiation"},
      "hint": "Run `oneheart measurement add hiring_negotiation outcome_score --type ordinal --agent candidate --question ...` first."
    }
  ],
  "next_steps": []
}
```

Human-readable output is opt-in with `--human` or `ONEHEART_HUMAN_OUTPUT=true`.

---

## Error Model

Suggested error classes:

| Class | Code | Exit | Meaning |
| --- | --- | ---: | --- |
| `ProjectNotFound` | `NO_PROJECT` | 2 | No `.oneheart/project.json` found. |
| `InvalidProject` | `INVALID_PROJECT` | 2 | Bad project structure or invalid JSON. |
| `EnvironmentError` | `ENVIRONMENT_INVALID` | 2 | Required runtime dependencies are missing or incompatible. |
| `UserError` | `INVALID_INPUT` | 1 | Bad flags, duplicate ids, malformed values. |
| `NotFound` | `NOT_FOUND` | 3 | Study or entity id does not exist. |
| `ValidationError` | `VALIDATION_FAILED` | 4 | Study definition is incomplete or inconsistent. |
| `GenerationError` | `CODEGEN_FAILED` | 5 | Code generation could not complete. |
| `RunError` | `RUN_RECORD_FAILED` | 6 | A run artifact or run record could not be registered. |

Every error payload must include:

- `code`
- `message`
- `context`
- `hint`

---

## Core Concepts

### Project

A OneHeart project contains one or more simulation studies plus generated artifacts and run
records.

### Study

A study is the canonical definition of one Concordia simulation experiment.

Minimum fields:

```json
{
  "id": "hiring_negotiation",
  "title": "Hiring Negotiation",
  "description": "A candidate and hiring manager negotiate salary and role expectations.",
  "status": "draft",
  "interaction": {
    "premise": "The candidate has reached the final stage.",
    "protocol": "ordered_dialogue",
    "max_turns": 12
  },
  "agents": [],
  "treatments": [],
  "measurements": [],
  "derived": {
    "condition_count": 1,
    "validation_state": "incomplete"
  }
}
```

### Agent

An agent is a simulation participant that maps onto a Concordia entity.

Fields:

- `id`
- `name`
- `role`
- `goal`
- `public_bio`
- `private_context`
- `prefab`
- `model` optional override
- `attributes` key-value map

### Treatment

A treatment is an exogenous variable whose levels define study conditions.

Fields:

- `id`
- `label`
- `scope`: `study`, `agent`, or `environment`
- `target` optional agent id when `scope=agent`
- `type`: `categorical`, `ordinal`, `binary`, `numeric`
- `levels`: ordered list of values
- `public`: whether other agents can observe the assigned value
- `description`

### Measurement

A measurement is a post-run or in-run question used to extract outcomes or process
variables.

Fields:

- `id`
- `kind`: `outcome`, `process`, or `manipulation_check`
- `response_type`: `text`, `categorical`, `ordinal`, `numeric`, `boolean`
- `agent`: target agent id or `game_master`
- `prompt`
- `options` optional
- `aggregation` optional

### Run Record

A run record captures what was executed and where outputs were stored.

Fields:

- `id`
- `study_id`
- `run_type`: `pilot` or `experiment`
- `generated_artifact_id`
- `executed_at`
- `seed`
- `model`
- `condition_selector`
- `output_paths`
- `notes`

---

## Study Workflow

The CLI should infer workflow phase from the stored study definition and run history.

### Phases

| Phase | Meaning |
| --- | --- |
| `no-project` | No OneHeart project exists. |
| `empty-project` | Project exists but no studies are defined. |
| `drafting` | A study exists but is missing required structure. |
| `ready-for-pilot` | Study validates and has no pilot generation yet. |
| `pilot-generated` | Pilot artifacts exist but no pilot run is recorded. |
| `pilot-reviewed` | Pilot run recorded and notes exist. |
| `ready-for-experiment` | Treatments and measurements validate for full sweep. |
| `experiment-generated` | Experiment artifacts exist but no experiment run is recorded. |
| `results-recorded` | At least one experiment run is recorded. |

### Required Checks For `ready-for-pilot`

- At least one study exists.
- Scenario premise exists.
- At least two agents exist unless explicitly marked single-agent.
- Each agent has a role and goal.
- At least one measurement exists.
- Interaction protocol and `max_turns` are set.

### Required Checks For `ready-for-experiment`

- Study passes pilot checks.
- At least one treatment exists.
- Every treatment has at least two levels.
- Derived `condition_count` is computed.
- Measurement ids are unique and valid.

---

## Agent Interface

### `oneheart status`

`oneheart status` is the first command an agent should run. It succeeds both inside and
outside a project and returns:

```json
{
  "agent_brief": "Markdown operating rules...",
  "project_root": "/path/to/project",
  "project_exists": true,
  "state": {
    "phase": "drafting",
    "counts": {
      "studies": 1,
      "generated": 0,
      "runs": 0,
      "analyses": 0
    },
    "checklist": [
      "Add at least two agents.",
      "Define at least one outcome measurement.",
      "Set interaction protocol and max turns."
    ],
    "recommended_next_steps": [
      {
        "label": "Inspect the study",
        "command": "oneheart study show hiring_negotiation"
      }
    ]
  },
  "primary_doc": "workflow",
  "useful_commands": [
    "oneheart docs show workflow",
    "oneheart status",
    "oneheart validate hiring_negotiation"
  ],
  "guide": "Markdown guide"
}
```

The `agent_brief` must state:

- all canonical state lives under `.oneheart/`
- generated code is inspectable and not auto-run
- destructive operations require explicit user approval
- generated runners depend on a separately validated Concordia environment
- pilot runs should be reviewed before generating factorial experiments
- agents should prefer CLI mutations over hand-editing canonical JSON

---

## Command Surface

The CLI should stay narrow and composable. V1 command groups:

```text
oneheart init
oneheart doctor
oneheart status
oneheart validate [study]
oneheart status
oneheart docs ...
oneheart study ...
oneheart agent ...
oneheart treatment ...
oneheart measurement ...
oneheart codegen ...
oneheart run ...
oneheart export ...
```

### Global Flags

```text
--project <path>
--human
--quiet
--jsonl-progress
```

---

## Command Details

### `oneheart init`

Create a new project.

```bash
oneheart init negotiation_study --title "Negotiation Study"
```

Creates the project root and `.oneheart/` layout.

### `oneheart status`

Return project summary, study counts, inferred phase, environment summary, and recommended
next steps.

### `oneheart doctor`

Check whether the local Python environment can support generated Concordia runners.

```bash
oneheart doctor
```

Expected JSON payload:

```json
{
  "environment": {
    "status": "ok",
    "python_version": "3.11.9",
    "concordia": {
      "importable": true,
      "version": "unknown",
      "fork": "expected-parrot-compatible"
    },
    "checks": [
      {"name": "python_version", "status": "ok"},
      {"name": "concordia_import", "status": "ok"},
      {"name": "edsl_integration", "status": "ok"}
    ]
  }
}
```

If the environment is not usable, `doctor` should return a structured error or warning with
specific installation guidance.

### `oneheart validate [study]`

Validate one study or all studies. Returns structured errors with missing requirements.
By default this validates study structure only; with `--check-env`, it also validates the
runtime environment needed for generated artifacts.

### `oneheart study create`

Create a study shell.

```bash
oneheart study create hiring_negotiation \
  --title "Hiring Negotiation" \
  --description "Candidate and manager negotiate terms."
```

### `oneheart study set-interaction`

Set the shared simulation frame.

```bash
oneheart study set-interaction hiring_negotiation \
  --premise "Final-round negotiation at a startup." \
  --protocol ordered_dialogue \
  --max-turns 12 \
  --game-master dialogic
```

`protocol` v1 values:

- `ordered_dialogue`
- `random_dialogue`
- `gm_choice_dialogue`

### `oneheart study show`

Return the full study definition.

### `oneheart study list`

List studies and their validation state.

### `oneheart study set-default`

Set the default study id used when commands omit a study argument.

### `oneheart agent add`

Add an agent to a study.

```bash
oneheart agent add hiring_negotiation candidate \
  --name "Jordan" \
  --role candidate \
  --goal "Secure a higher salary without losing the offer." \
  --public-bio "Senior product manager candidate." \
  --private-context "Has another competing offer." \
  --prefab basic
```

### `oneheart agent update`

Update role, goal, prefab, model override, or text fields.

### `oneheart agent attribute set`

Attach a stable attribute to an agent.

```bash
oneheart agent attribute set hiring_negotiation candidate experience_years=8
```

### `oneheart treatment add`

Register an experimental factor.

```bash
oneheart treatment add hiring_negotiation competing_offer \
  --scope agent \
  --target candidate \
  --type binary \
  --levels true,false \
  --public false \
  --description "Whether the candidate privately has another offer."
```

### `oneheart treatment list`

List treatments and derived level counts.

### `oneheart measurement add`

Add an outcome or process measurement.

```bash
oneheart measurement add hiring_negotiation accepted_salary \
  --kind outcome \
  --response-type numeric \
  --agent game_master \
  --prompt "What salary was accepted at the end of the negotiation?"
```

### `oneheart measurement list`

List current measurements.

### `oneheart codegen pilot`

Generate pilot artifacts for one representative condition.

```bash
oneheart codegen pilot hiring_negotiation \
  --selector midpoint \
  --output-dir oneheart_jobs/hiring_negotiation
```

Expected outputs:

- `concordia_config.json`
- `run_pilot.py`
- `README.md`
- `manifest.json`

Before generation, the command should check environment status unless `--no-check-env` is
explicitly passed. If the environment is `missing` or `incompatible`, codegen should fail
with `ENVIRONMENT_INVALID` and a concrete install hint.

### `oneheart codegen experiment`

Generate a factorial experiment runner and condition grid.

```bash
oneheart codegen experiment hiring_negotiation \
  --output-dir oneheart_jobs/hiring_negotiation \
  --max-parallel 4
```

Expected outputs:

- `concordia_config.json`
- `conditions.csv`
- `run_experiment.py`
- `README.md`
- `manifest.json`

This command should perform the same environment checks as `codegen pilot`.

### `oneheart codegen promptpack`

Optional helper command that emits the concise prompt fragments or templates corresponding
to the current study definition. This exists only as an interoperability layer; the CLI
remains primary.

### `oneheart run record`

Record a completed pilot or experiment run after the user or agent executes generated code.

```bash
oneheart run record hiring_negotiation \
  --type pilot \
  --generated gen_20260425T181500Z_hiring_negotiation \
  --outputs outputs/simulation_log.json \
  --outputs outputs/transcript.html \
  --seed 42 \
  --model gpt-5.4
```

This command does not run Concordia. It records provenance and stores metadata under
`.oneheart/runs/`.

If `--infer-metadata` or similar future flags are added, environment checks may be skipped
unless the CLI needs Concordia imports to parse runtime outputs.

### `oneheart export outcomes`

Export recorded results into a flat CSV/JSON table for downstream analysis.

---

## Code Generation Contract

Code generation is the core value proposition. Generated files must be deterministic given
the study state and command flags.

### Inputs To Codegen

- study definition
- selected condition strategy
- model defaults and per-agent overrides
- output directory
- optional random seed
- optional execution settings such as `max_parallel`
- resolved environment check result

### Outputs From `codegen pilot`

`concordia_config.json` should include:

- study metadata
- selected condition values
- interaction protocol
- entity definitions
- measurement definitions
- model assignments

`run_pilot.py` should:

- load the generated config
- instantiate the corresponding Concordia entities and game master selection
- run exactly one condition
- save structured outputs to a local output directory
- emit a small summary on completion
- fail fast with a clear dependency message if required imports are missing at runtime

### Outputs From `codegen experiment`

`conditions.csv` should enumerate the Cartesian product of treatment levels with:

- `condition_id`
- one column per treatment
- optional derived labels

`run_experiment.py` should:

- load `concordia_config.json` and `conditions.csv`
- iterate across all conditions
- run one simulation per condition
- record condition metadata with each output
- support `--resume`
- support `--condition`, `--from`, `--to`
- support bounded parallelism
- fail fast with a clear dependency message if required imports are missing at runtime

### Manifest Requirements

Every generation writes a manifest like:

```json
{
  "generation_id": "gen_20260425T181500Z_hiring_negotiation",
  "study_id": "hiring_negotiation",
  "command": "oneheart codegen experiment hiring_negotiation --output-dir oneheart_jobs/hiring_negotiation",
  "created_at": "2026-04-25T18:15:00Z",
  "inputs": {
    "study_hash": "sha256:...",
    "condition_count": 8,
    "environment_status": "ok"
  },
  "files": [
    {"path": "concordia_config.json", "sha256": "sha256:..."},
    {"path": "conditions.csv", "sha256": "sha256:..."},
    {"path": "run_experiment.py", "sha256": "sha256:..."}
  ],
  "copied_to": "oneheart_jobs/hiring_negotiation"
}
```

---

## Concordia Mapping Rules

V1 should standardize a limited set of mappings rather than expose the whole Concordia API.

### Entity Prefabs

Supported CLI values:

- `minimal`
- `basic`
- `conversational`

Mapping is generator-owned and may evolve, but the generated config must make the resolved
Concordia prefab explicit.

### Interaction Protocols

| CLI Protocol | Intended Concordia Mapping |
| --- | --- |
| `ordered_dialogue` | dialogic game master with fixed speaking order |
| `random_dialogue` | dialogic game master with random speaking order |
| `gm_choice_dialogue` | dialogic game master chooses next speaker |

### Treatments

Treatments with `scope=agent` are injected into the target agent config.
Treatments with `scope=environment` are injected into shared scenario or game-master
context.
Treatments with `public=false` should be represented in private context only.

### Measurements

Measurements must map to explicit prompts or evaluator steps in generated code. They cannot
exist only as prose notes.

---

## Validation Rules

The validator should check:

- project exists and is well-formed
- environment status when `--check-env` is requested
- study ids are unique
- agent ids are unique within a study
- treatment ids are unique within a study
- measurement ids are unique within a study
- `max_turns >= 1`
- all agent-targeted treatments reference an existing agent
- all agent-targeted measurements reference an existing agent or `game_master`
- every treatment has valid levels for its declared type
- every study has at least one measurement before code generation
- factorial condition count is below a configurable warning threshold

Warnings should include:

- very large condition count
- no public treatments in a negotiation-heavy scenario
- all agents using the same model and prefab when heterogeneity may matter
- pilot selector ambiguity
- environment status is `unknown` and generated artifacts may not run as-is

### Environment Failure Behavior

When environment checks fail, the CLI should:

- return a structured error with `ENVIRONMENT_INVALID` for commands that require a runnable
  Concordia environment
- include the failed check names in `context`
- include a concrete installation or activation hint
- distinguish `missing` from `incompatible` so the recovery path is obvious

Example:

```json
{
  "command": "oneheart codegen pilot hiring_negotiation",
  "status": "error",
  "project_root": "/path/to/project",
  "data": {},
  "artifacts": {},
  "warnings": [],
  "errors": [
    {
      "code": "ENVIRONMENT_INVALID",
      "message": "Generated Concordia runners require an EDSL-compatible Concordia environment, but the current environment is missing required imports.",
      "context": {
        "environment_status": "missing",
        "failed_checks": ["concordia_import", "edsl_integration"]
      },
      "hint": "Activate the intended virtualenv and install the required Concordia fork before rerunning `oneheart codegen pilot hiring_negotiation`."
    }
  ],
  "next_steps": []
}
```

---

## Embedded Docs

The package should bundle docs and expose:

```bash
oneheart docs list
oneheart docs show <topic>
oneheart docs search <query>
```

Required doc topics:

- `overview`
- `getting-started`
- `workflow`
- `concordia-mapping`
- `environment`
- `codegen`
- `cli-reference`

---

## Suggested Tests

V1 should include focused scenario tests similar to `raiffa` and `bewley`.

### Project Tests

- `init` creates `.oneheart/` layout.
- project discovery walks upward from nested directories.
- `status` outside a project returns `NO_PROJECT`.
- `doctor` reports `missing` when Concordia is unavailable.
- `doctor` reports `ok` when required imports are available.

### Study CRUD Tests

- create study
- add agents
- add treatments
- add measurements
- validate incomplete vs complete studies

### Codegen Tests

- `codegen pilot` writes all expected files
- generated Python parses with `ast.parse`
- manifest records hashes
- `codegen experiment` writes correct factorial row count
- generated working copies are written under `oneheart_jobs/`
- codegen fails with `ENVIRONMENT_INVALID` when required runtime checks fail
- generated runners contain a fail-fast import message for missing dependencies

### Agent Interface Tests

- `agent-start` succeeds in and out of project
- `agent-start` returns phase, checklist, and guide
- docs commands return bundled markdown

---

## Example Happy Path

```bash
oneheart init negotiation_study --title "Negotiation Study"
cd negotiation_study

oneheart study create hiring_negotiation \
  --title "Hiring Negotiation" \
  --description "Candidate and hiring manager negotiate salary."

oneheart study set-interaction hiring_negotiation \
  --premise "Final round negotiation after a successful interview loop." \
  --protocol ordered_dialogue \
  --max-turns 12 \
  --game-master dialogic

oneheart agent add hiring_negotiation candidate \
  --name "Jordan" \
  --role candidate \
  --goal "Get the best salary possible without losing the offer." \
  --prefab basic

oneheart agent add hiring_negotiation manager \
  --name "Riley" \
  --role hiring_manager \
  --goal "Close the candidate within budget." \
  --prefab basic

oneheart treatment add hiring_negotiation competing_offer \
  --scope agent \
  --target candidate \
  --type binary \
  --levels true,false \
  --public false

oneheart measurement add hiring_negotiation accepted_salary \
  --kind outcome \
  --response-type numeric \
  --agent game_master \
  --prompt "What salary was accepted at the end?"

oneheart validate hiring_negotiation
oneheart codegen pilot hiring_negotiation --selector midpoint
python oneheart_jobs/hiring_negotiation/run_pilot.py
oneheart run record hiring_negotiation --type pilot --generated gen_...
oneheart codegen experiment hiring_negotiation --max-parallel 4
```

---

## Open Questions

- Should OneHeart support hand-authored study JSON import/export in v1, or only CLI-native
  mutation plus export?
- Should treatments support blocked or fractional designs in v1, or only full factorial?
- How opinionated should the Concordia mapping be around evaluator prompts and scoring?
- Should `run record` support parsing known Concordia output files to auto-extract metadata?
