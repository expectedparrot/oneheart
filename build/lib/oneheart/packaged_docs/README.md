# oneheart

Design and run multi-agent social simulations. Define the scenario, agents, treatments, and measurements; generate the runner code; track each run's provenance; render transcripts for the report. Use for richer dynamics than `recipe:conduct-conversation-study` — environmental context, complex agent cognition, and full causal experiments.

## What it supports

- Local `.oneheart/` projects.
- Structured study definitions with interaction setup.
- Agent, treatment, and measurement definitions.
- Environment checks and study validation.
- Concordia pilot code generation.
- Run recording and outcome export.

## Core workflow

1. Initialize the project.
2. Create a study and define its interaction model.
3. Add agents, treatments, and measurements.
4. Validate the study and environment.
5. Generate a pilot runner.
6. Execute the generated code and record outputs.

## Key commands

```bash
oneheart init my_project --title "My Project"
oneheart --project my_project study create hiring_negotiation --title "Hiring Negotiation" --description "Candidate and manager negotiate."
oneheart --project my_project study set-interaction hiring_negotiation --premise "Final round negotiation." --protocol ordered_dialogue --max-turns 12 --game-master dialogic
oneheart --project my_project agent add hiring_negotiation candidate --name Jordan --role candidate --goal "Get the best salary possible." --prefab basic
oneheart --project my_project validate hiring_negotiation --check-env
oneheart --project my_project codegen pilot hiring_negotiation
oneheart --project my_project run record hiring_negotiation --from oneheart_jobs/hiring_negotiation
```
