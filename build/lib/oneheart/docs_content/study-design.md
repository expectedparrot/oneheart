# Study Design

This document explains the conceptual model behind `oneheart`.

## The Four Core Pieces

Every OneHeart study is built from four things:

1. interaction frame
2. agents
3. treatments
4. measurements

If one of those is missing, the study is usually underspecified.

## Interaction Frame

The interaction frame defines:

- the scenario premise
- the dialogue protocol
- the maximum number of turns
- the game-master style

This is the shared world that all agents inhabit.

## Agents

Agents are the focal participants in the simulation.

For each agent, define:

- name
- role
- goal
- prefab
- public bio
- private context
- stable attributes

Practical rule: if you cannot describe what the agent wants and what information it starts
with, the study is not ready.

## Treatments

Treatments are exogenous variables that define the experimental conditions.

Examples:

- whether a candidate has a competing offer
- whether budget pressure is high or low
- whether a piece of information is public or private

Good treatment design means:

- the values are explicit
- the scope is explicit
- the values are behaviorally meaningful
- the factorial space is not accidentally enormous

### Per-level behavioral instructions (required for the manipulation to land)

The level *names* you declare with `--levels` (e.g. `compliment,no_compliment`) are
labels — they have no behavioral meaning to an agent on their own. Codegen used to
inject them as bare `key=value` lines, and agents reliably ignored them.

For every level, you must register an explicit behavioral instruction that tells the
target agent (or the environment) what to do under that level:

```bash
oneheart treatment level-set <study> <treatment> compliment \
    --instruction "Open the interview by paying the interviewer a sincere, \
specific compliment about their work or company before answering any question..."

oneheart treatment level-set <study> <treatment> no_compliment \
    --instruction "Open with a normal professional greeting. Do not pay any \
compliments at any point in the interview..."
```

Codegen injects these instructions into the agent's resolved system prompt (for
`agent`-scoped treatments) or the simulation premise (for `environment`/`study`
scope). If a level has no instruction, codegen falls back to the bare `key=value`
plus the treatment description — and `prompts.md` will flag this so you notice
before running.

Practical rule: write each level's instruction as if it were a stage direction in
a script. Be specific about *what the agent should do differently* under this level.

## Measurements

Measurements are what you want to extract after the run.

Examples:

- accepted salary
- whether agreement was reached
- whether one side made a concession
- whether trust was expressed

Good measurements are:

- specific
- answerable from the transcript or simulation context
- typed sensibly (`numeric`, `ordinal`, `boolean`, etc.)

## Choosing Prefabs

Use:

- `conversational` for any dialogue-style interaction (`ordered_dialogue`,
  `random_dialogue`, `gm_choice_dialogue`). The dialogic game master prompts the
  model in third-person narrative voice when paired with `basic` or `minimal`,
  which makes transcripts read like narration ("Jordan is excited to learn...")
  rather than spoken dialogue. `oneheart validate` warns when this mismatch is
  present.
- `basic` for non-dialogue studies where you want full agent reflection and
  associative memory (planning, decision-making, scenarios where agents reason
  before producing observable actions).
- `minimal` when speed and cost matter more than richness — sweeps and
  parameter searches.

## Choosing Protocols

Use:

- `ordered_dialogue` for clear alternation and cheaper pilots
- `random_dialogue` when speaker order can vary
- `gm_choice_dialogue` when conversational flow should be more organic

## Design Questions To Ask Early

Before building the study, answer:

1. What outcome actually matters?
2. What variable do you want to manipulate?
3. Which agent knows what, and when?
4. What would count as a successful pilot?
5. What in the transcript would tell you the treatment worked?
