# Agent Guide

This document is for coding agents using `oneheart`.

## First Command

Always start with:

```bash
oneheart status
```

That payload tells you:

- what the tool is for
- whether a project exists
- the current phase
- the checklist for that phase
- useful follow-up commands

## Preferred Mutation Pattern

Do not hand-edit canonical study files unless there is a very strong reason.

Prefer:

- `oneheart study ...`
- `oneheart agent ...`
- `oneheart treatment ...`
- `oneheart measurement ...`

## Before Codegen

Before running `oneheart codegen pilot`, check:

1. the study validates
2. the environment validates
3. the measurement questions are specific enough to extract from a transcript

## During Execution

Generated code is not sacred. If the working copy needs refinement for a specific study,
edit `oneheart_jobs/<study>/run_pilot.py`, not the provenance snapshot under
`.oneheart/generated/`.

## When To Stop And Ask

A coding agent should stop and ask the user when:

- the outcome variable is underspecified
- the treatment values are ambiguous
- the dialogue protocol choice affects interpretation materially
- the environment is missing and installation would change the machine state
