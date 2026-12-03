# CLI Reference

Current command groups:

- `oneheart init`
- `oneheart doctor`
- `oneheart status`
- `oneheart validate`
- `oneheart docs list`
- `oneheart docs show <topic>`
- `oneheart docs search <query>`
- `oneheart study create`
- `oneheart study set-interaction`
- `oneheart study show`
- `oneheart study list`
- `oneheart study set-default`
- `oneheart agent add`
- `oneheart agent attribute-set`
- `oneheart treatment add`
- `oneheart treatment level-set`
- `oneheart measurement add`
- `oneheart codegen pilot`
- `oneheart codegen experiment`
- `oneheart experiment run`
- `oneheart run record`
- `oneheart export outcomes`

## Notes

- JSON is the default output mode.
- Use `--human` for concise human-readable output.
- Use `--project <path>` to target a specific project root.

## `oneheart treatment level-set`

Register a behavioral instruction for a single level of an existing treatment.

```bash
oneheart treatment level-set <study_id> <treatment_id> <level> \
    --instruction "<exact behavioral instruction injected into the agent / premise>"
```

- The `<level>` must already be declared on the treatment (via `--levels` on
  `treatment add`).
- For `agent`-scoped treatments the instruction is injected into the target
  agent's resolved system prompt under the line
  `Context (private|public): <instruction>`.
- For `environment` / `study` scope it is injected into the simulation premise.
- Without an instruction, codegen falls back to bare `key=value` and
  `prompts.md` flags the missing instruction with a warning.

## Generated runner flags (`run_pilot.py`)

- `--confirm-prompts` — confirm you have reviewed `prompts.md`. Required unless
  a sibling `prompts.acknowledged` sentinel file exists.
- `--model <name>` / `--service-name <provider>` — override the default EDSL model.
- `--disable-remote-inference` — bypass Expected Parrot remote inference.
- `--disable-language-model` — run with Concordia's no-LM backend (no real measurements).
- `--concordia-src <path>` — point the runner at a local Concordia checkout if
  the package is not installed.
- `--output-dir <path>` — write run artifacts elsewhere.

See `oneheart docs show experiments` for generation limits, resume semantics, and
`--execute --confirm-prompts --workers N`. Generated runners also accept
`--retry-failed-measurements` to explicitly replace invalid saved extractions.

Team treatments use `--scope team` and `treatment level-set --agent <id>`.
Every agent/level pair must have an instruction. Team-level names are kept in
researcher metadata; each agent receives only its assigned context.
