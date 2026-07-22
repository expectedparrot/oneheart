# Getting Started

This is the shortest useful path through `oneheart`.

## 1. Create a Project

```bash
oneheart init negotiation_study --title "Negotiation Study"
cd negotiation_study
```

This creates:

- `.oneheart/` for canonical state and provenance
- `oneheart_jobs/` later, when code is generated

## 2. Create a Study

```bash
oneheart study create hiring_negotiation \
  --title "Hiring Negotiation" \
  --description "Candidate and manager negotiate salary."
```

## 3. Set the Interaction

```bash
oneheart study set-interaction hiring_negotiation \
  --premise "Final-round negotiation after a successful interview loop." \
  --protocol ordered_dialogue \
  --max-turns 12 \
  --game-master dialogic
```

## 4. Add Agents

```bash
oneheart agent add hiring_negotiation candidate \
  --name "Jordan" \
  --role candidate \
  --goal "Get the best salary possible." \
  --prefab basic

oneheart agent add hiring_negotiation manager \
  --name "Riley" \
  --role hiring_manager \
  --goal "Close the candidate within budget." \
  --prefab basic
```

## 5. Add Treatments and Measurements

```bash
oneheart treatment add hiring_negotiation competing_offer \
  --scope agent \
  --target candidate \
  --type binary \
  --levels true,false \
  --private

oneheart measurement add hiring_negotiation accepted_salary \
  --kind outcome \
  --response-type numeric \
  --agent game_master \
  --prompt "What salary was accepted at the end of the negotiation?"
```

## 6. Check the Runtime

```bash
oneheart doctor
```

If Concordia is missing, see `oneheart docs show environment`.

## 7. Validate the Study

```bash
oneheart validate hiring_negotiation --check-env
```

## 8. Generate the Pilot

```bash
oneheart codegen pilot hiring_negotiation
```

This writes:

- a provenance snapshot under `.oneheart/generated/...`
- a runnable working copy under `oneheart_jobs/hiring_negotiation/`

## 9. Run the Generated File

```bash
python oneheart_jobs/hiring_negotiation/run_pilot.py
```

If Concordia is only available as a source checkout:

```bash
python oneheart_jobs/hiring_negotiation/run_pilot.py \
  --concordia-src /Users/johnhorton/tools/ep/concordia
```

## 10. Record the Run

```bash
oneheart run record hiring_negotiation \
  --type pilot \
  --generated <generation_id> \
  --outputs oneheart_jobs/hiring_negotiation/outputs/pilot_summary.json
```
