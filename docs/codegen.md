# Codegen

`oneheart codegen pilot` is the core handoff from structured study definition to runnable
simulation code.

## What It Writes

For a study like `hiring_negotiation`, it writes:

- `.oneheart/generated/<generation_id>/...` for immutable provenance
- `oneheart_jobs/hiring_negotiation/...` for a runnable working copy

The generated job contains:

- `concordia_config.json`
- `run_pilot.py`
- `prompts.md` — the **exact** prompt text the runner will inject into the simulation
- `README.md`
- `manifest.json`

## Reviewing prompts before running

`prompts.md` is regenerated on every `codegen pilot` call and shows, for the selected
condition: the resolved premise, each agent's full system prompt, every applied
treatment with its level-specific instruction, and every measurement prompt.

The runner refuses to start until you have explicitly confirmed those prompts. There
are two ways to confirm:

```bash
# one-shot confirmation (per run)
python oneheart_jobs/<study>/run_pilot.py --confirm-prompts

# durable confirmation (skip the gate on subsequent runs of the same generation)
touch oneheart_jobs/<study>/prompts.acknowledged
python oneheart_jobs/<study>/run_pilot.py
```

The sentinel file is removed automatically on the next `codegen pilot` so you re-confirm
whenever the prompts change.

## What `run_pilot.py` Does

The generated runner:

1. checks that prompts have been confirmed (`--confirm-prompts` or sentinel)
2. loads the generated config
3. resolves Concordia imports
4. runs a one-shot model preflight (fails fast if EP / provider keys / network are bad)
5. builds real Concordia entities and a game master
6. runs `sim.play()`
7. writes a structured log as JSON and HTML
8. writes a plain-text transcript
9. extracts and checkpoints each configured measurement using EDSL, validating its declared type
10. writes `pilot_summary.json` and a completion checkpoint

Rerunning the same generated pilot resumes incomplete stages. A failed extraction
does not rerun the saved conversation. See `oneheart docs show experiments` for
recovery, explicit re-extraction, and batch execution.

## Why The Generated File Matters

The generated file is meant to be inspected.

That is intentional:

- the user can see exactly what will run
- the coding agent can patch it if needed
- the provenance snapshot stays intact even if the working copy is edited

## Typical Commands

```bash
oneheart codegen pilot hiring_negotiation
# review prompts.md, then:
python oneheart_jobs/hiring_negotiation/run_pilot.py --confirm-prompts
```

Or, if Concordia is only available as a source checkout:

```bash
python oneheart_jobs/hiring_negotiation/run_pilot.py \
  --confirm-prompts \
  --concordia-src /Users/johnhorton/tools/ep/concordia
```

Other useful flags on `run_pilot.py`:

- `--disable-language-model` — run the structure with Concordia's no-LM backend (fast, no API spend, no real measurements).
- `--model <name>` / `--service-name <provider>` — override the EDSL model.
- `--disable-remote-inference` — bypass Expected Parrot remote inference and call the underlying provider directly.
- `--output-dir <path>` — write run artifacts somewhere other than `./outputs`.
