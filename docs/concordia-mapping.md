# Concordia Mapping

`oneheart` does not expose the full Concordia API directly. It maps a smaller study-facing
model onto Concordia constructs.

## Current Mapping

### Agents

OneHeart agent prefabs map to Concordia entity prefabs:

- `minimal` -> `minimal__Entity`
- `basic` -> `basic__Entity`
- `conversational` -> `conversational__Entity`

Agent goal, private context, public bio, and stable attributes are folded into the generated
goal/context text used by the runner.

## Interaction Protocols

OneHeart protocols map to `dialogic__GameMaster` acting orders:

- `ordered_dialogue` -> `fixed`
- `random_dialogue` -> `random`
- `gm_choice_dialogue` -> `game_master_choice`

## Measurements

In the current implementation, the generated pilot runner:

1. runs the Concordia simulation
2. builds a transcript from the structured log
3. asks EDSL extraction prompts for each configured measurement

This is simpler than generating a full questionnaire game-master pipeline and is easier to
inspect and revise.

## Why The Mapping Is Opinionated

The point of `oneheart` is not to wrap every Concordia knob. The point is to give an agent a
stable way to specify common study structure and then generate real code from it.
