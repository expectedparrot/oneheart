---
name: oneheart
description: >
  Design and run multi-agent social simulations. Define the scenario,
  agents, treatments, and measurements; generate the runner code; track each
  run's provenance; render transcripts for the report. Use for richer
  dynamics than recipe:conduct-conversation-study — environmental context,
  complex agent cognition, and full causal experiments.
tags:
  - concordia
  - simulation
  - study-design
  - agents
  - code-generation
  - report
  - rendering
invoke: oneheart
examples:
  - Define a Concordia social simulation study incrementally through CLI commands.
  - Generate a pilot runner and config files for a structured simulation study.
  - Record simulation runs and export outcome summaries with provenance.
  - Render a simulation log as chat-bubble HTML and embed it in writeup/report.md.
---

# oneheart — is this the right method?

This file is a **fit check for the calling agent**. Read it to decide
whether a **multi-agent social simulation** is the right method for the
user's task. Implementation details (CLI shape, file layouts, code
generation) are out of scope here — those are in the README.

## What the method does

A Concordia-style multi-agent social simulation builds a small world
and runs it forward in time:

- **Scenario** — a premise, setting, and interaction protocol (who can
  speak when; how the game master arbitrates).
- **Agents** — entities with names, roles, goals, and persistent
  **memory** that accumulates across episodes. Cognition is rich: an
  agent reads its memory, plans, acts, observes consequences, and
  updates.
- **Treatments** — experimental variations *of the world*: different
  institutional rules, payoffs, available actions, information sets,
  agent populations.
- **Measurements** — what to extract from each run: dialogue acts,
  outcomes, decisions, attitudes, network structure.
- **Episodes** — the temporal loop. Many turns within an episode, often
  many episodes per run, often many runs per treatment.

The output is a corpus of **transcripts** plus structured outcome
records, analyzed as both qualitative narrative and quantitative
treatment contrasts.

This is heavier than a one-shot survey-style agent run
(`recipe:run-with-llm-agents`), which has no temporal dynamics and no
persistent state. It is also heavier than a conversation simulation
(`recipe:conduct-conversation-study`), which scripts a single dialogue
without a world model, memory across episodes, or institutional
treatments.

## Use this when

- The phenomenon of interest is **emergent group behavior** —
  cooperation, norm formation, escalation, coordination failure,
  diffusion — that only appears when multiple agents interact over
  time.
- Agents need **persistent memory** across episodes so behavior in
  later turns depends on earlier observations.
- Treatments are about **world structure** (institutions, rules,
  payoffs, information availability, population composition) rather
  than message wording.
- The deliverable is a **mixed qualitative + quantitative** read of
  run transcripts: narrative excerpts plus treatment contrasts.
- The user wants to **replicate a documented social phenomenon
  in silico** (a classic experiment, a historical episode, a
  hypothesized mechanism) and probe it under counterfactual
  conditions.

## Do not use when

- The user wants a **single response per agent** to a prompt,
  vignette, or survey item — no temporal dynamics, no memory. Use
  `recipe:run-with-llm-agents` instead.
- The user wants a **structured dialogue** (negotiation, debate,
  interview) without persistent state across episodes or institutional
  treatments. Use `recipe:conduct-conversation-study` instead.
- The user wants to **predict a real social outcome**. Multi-agent
  simulations are useful for **hypothesis generation and mechanism
  exploration**, not forecasting; the priors baked into LLM agents are
  not calibrated to real-world base rates.
- The manipulation is **a single text variant** (one wording vs.
  another). Spinning up a Concordia world for that is a sledgehammer
  on a thumbtack — use a survey-style or conversation-style recipe.
- The user wants to **fit parameters to data**. These simulations are
  not estimation tools.

## Choosing the granularity

Before dispatching, decide the size of the run:

| Choice | Lighter | Heavier |
|---|---|---|
| Episodes | One episode, demonstration | Many episodes, dynamics over time |
| Agent population | A handful, one type | Heterogeneous roles and prefabs |
| Simulated time | Minutes (one meeting) | Days or weeks of in-world time |
| Treatments | 2 conditions, pilot | Full factorial with replicates |
| Replicates per cell | 1–3 for a pilot | 20+ for quantitative contrasts |

Start small. A pilot — one treatment, a few agents, one episode — is
cheap and reveals whether the scenario actually produces the dynamic of
interest. Scale up only after the pilot earns it.

## Decision rule for the calling agent

Before dispatching to oneheart, confirm:

1. There are **multiple agents** interacting, not a single respondent.
2. Behavior is expected to **depend on memory** of prior turns or
   episodes.
3. The treatments are **structural** (world rules) or
   **compositional** (who is in the room), not just message wording.
4. The deliverable is **transcripts plus contrasts**, not a point
   estimate of a real-world quantity.

If all four are yes, oneheart is the right method. If any is no, pick
a lighter recipe and explain why — most often
`recipe:conduct-conversation-study` for scripted dialogues or
`recipe:run-with-llm-agents` for one-shot agent responses.
