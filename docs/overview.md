# OneHeart Overview

`oneheart` is a JSON-first CLI for structuring Concordia simulation studies so a coding
agent can work through them incrementally instead of relying on one giant prompt.

## What It Is

`oneheart` is a study-definition and code-generation tool. It helps you:

- initialize a simulation-study project
- define the scenario frame
- register agents, treatments, and measurements
- validate the study structure
- check whether the local Concordia runtime is usable
- generate pilots and full condition grids as inspectable Python code
- explicitly execute batches with checkpoints and bounded concurrency
- record runs and export measured outcomes with conditions and status

## What It Is Not

`oneheart` is not:

- a replacement for Concordia itself
- a GUI or notebook workflow
- a hidden agent that silently runs expensive simulations
- a full front-end for every Concordia API surface

The contract is: define the study with the CLI, generate code, inspect or edit the generated
runner, run it explicitly, then record the outputs.

## Core Idea

Instead of storing your study as scattered notes and prompts, `oneheart` stores canonical
state in `.oneheart/`. That gives a coding agent something reliable to read and update.

Generated artifacts then become derived outputs:

- `.oneheart/studies/` contains the canonical study definitions
- `.oneheart/generated/` contains immutable provenance snapshots of generated jobs
- `oneheart_jobs/` contains working copies meant to be run or edited

## Best Use Case

Use `oneheart` when you want a coding agent to help you set up a structured social simulation
study and generate runnable Concordia files from that structure.

It is especially useful when:

- you want an auditable setup process
- you expect to revise the study over multiple turns
- you want pilot-first workflows before larger experiments
- you want reproducible code generation rather than ad hoc prompt rewriting

## Learn More

Start here:

1. `oneheart status`
2. `oneheart docs show getting-started`
3. `oneheart docs show study-design`
4. `oneheart docs show environment`
5. `oneheart docs show codegen`
