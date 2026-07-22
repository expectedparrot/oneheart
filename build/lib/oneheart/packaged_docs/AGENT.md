# oneheart Agent Guide

`oneheart` manages study definition and generated artifacts for Concordia
simulation studies.

## Operating rules

- Run `oneheart agent-start` first.
- Parse JSON output by default; use `--human` only for terminal inspection.
- Canonical state lives under `.oneheart/`.
- Prefer CLI mutations over hand-editing study JSON.
- Generated code is inspectable and must be run explicitly.
- Review pilot runs before producing larger studies.
- Destructive operations require explicit user approval.

## Workflow shape

1. Initialize the project.
2. Create and define a study.
3. Add agents, treatments, and measurements.
4. Validate the study and environment.
5. Generate a pilot runner.
6. Run the generated code externally and record outcomes.

## Start commands

- `oneheart agent-start`
- `oneheart status`
- `oneheart validate --check-env`
- `oneheart doctor`
- `oneheart docs show workflow`

For the full reference, run `oneheart readme`.
