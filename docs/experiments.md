# Resumable experiments

OneHeart owns the saved study, generated condition grid, execution status, and
measurement export. Concordia runs the conversations. Generating or inspecting
an experiment makes no inference calls. Running it requires explicit execution;
obtain the user's cost authorization before paid execution, honoring existing
approval for the same scope.

## Generate and inspect

After validating the pilot and its manipulation checks:

```bash
oneheart codegen experiment my_study --repetitions 2
oneheart experiment run oneheart_jobs/my_study_experiment/experiment.json
```

Generation crosses all treatment levels and creates one directory per condition
and repetition. Use `--no-check-env` to generate on a machine without Concordia.
The default generation limit is 256 total runs; review a larger grid before
increasing `--max-runs`. Existing experiment directories are never overwritten.

Read every generated `prompts.md` and inspect the condition grid before running.
Private traits belong on the targeted agent, not in the shared premise. Describe
treatments behaviorally and hold unrelated incentives fixed. A run of plausible
dialogue validates neither a treatment effect nor the underlying economic model.

## Correlated team treatments

A team composition is one treatment, not a full cross of independent agent traits:

```bash
oneheart treatment add my_study communication --scope team --type categorical \
  --levels all_low,one_high,two_high,all_high --private
oneheart treatment level-set my_study communication one_high --agent alex \
  --instruction "Explain your capabilities clearly and ask about others' constraints."
oneheart treatment level-set my_study communication one_high --agent jordan \
  --instruction "Keep explanations brief and answer clarification questions literally."
```

Supply an instruction for **every agent at every level**; validation rejects
incomplete team treatments. Each instruction goes only into the targeted agent's
context; team level names are retained in researcher-facing metadata, not the
shared premise. Use another team treatment for private productivity schedules.
Three productivity levels × four communication compositions × two repetitions
then generates 24 runs. Keep goals/incentives fixed, and rotate assignments if
identity or speaking order could confound the comparison.

## Execute and resume

```bash
oneheart experiment run oneheart_jobs/my_study_experiment/experiment.json \
  --execute --confirm-prompts --workers 4 --model <approved-model>
```

The command stays attached until its workers exit and writes
`experiment_status.json` as runs finish. Each worker has its own output directory,
OS-backed lock, and immutable stdout/stderr attempt logs. One failure stops new
scheduling; already running workers finish. No failed run is automatically
resubmitted. Reinvoke the same command after diagnosing the failure to resume.
A partially finished experiment returns a nonzero exit code and status counts.

Completed conversations are saved before rendering or extraction. Each extracted
response is checkpointed before validation; valid measurements are retained
individually. Resume uses those files and skips already completed stages, including
all inference for completed runs. Changed configs/model settings or corrupted
saved files stop execution. New designs need a new generation/output directory.
The generated files are checked against the saved manifest before a batch starts.

An invalid measurement response remains saved for inspection. Resume will validate
that saved response again without paying for a replacement. If re-extraction is
needed after diagnosis and is within the approved scope, explicitly pass
`--retry-failed-measurements`. This re-extracts only unfinished measurements and
keeps successful values and the original conversation. Attempts retain tracebacks,
raw responses, package versions, and runner/runtime hashes. An interrupted
conversation itself restarts; this is recovery between stages, not turn-level
Concordia checkpoint restoration.

## Smoke tests and repetitions

`--execute --confirm-prompts --disable-language-model` runs the real runner with
Concordia's no-LM backend. It requires the Concordia/EDSL runtime dependencies but
makes no model calls. Its outputs go to `smoke_outputs`, have status `dry_run`, and
never become measured observations or overwrite real experiment records.

Repetition IDs do **not** ensure independent model calls. Check the installed
adapter's seed support and EDSL caching, and compare transcripts before treating
repetitions as independent evidence. OneHeart records this limitation explicitly;
it does not silently inject irrelevant text into prompts to defeat caching.

## Export measurements

```bash
oneheart export outcomes --output writeup/outcomes.csv
```

Batch execution automatically records every planned run in `.oneheart/runs/`,
including failed and pending runs. Exports are long-form: one row per measurement
per run, with `measurement_id`, `value`, `response_type`, condition columns,
repetition, model, status, and source paths. Runs without measurements get a row
with a blank value, so failures do not disappear from the denominator. Numeric
zero and boolean false are valid values; missing/invalid answers are not imputed.

For a separately executed pilot, use `oneheart run record <study> --type pilot
--generated <generation-id> --outputs <path-to-pilot_summary.json>`. Output files
must exist. The summary is validated and copied into the durable run record.
Recording does not certify review or scientific validity. Custom production
functions, allocation constraints, and theoretical benchmarks still belong in
explicit study-specific scoring code; an LLM's extracted opinion is not a
mechanically computed output measure.
