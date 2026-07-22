# Does an opening compliment improve interview hiring ratings?

A two-arm pilot of `compliment_effect` (study id) run via OneHeart on Concordia.

## TL;DR

In a single 1:1 simulated job interview per arm, instructing the candidate to open with a sincere, specific compliment to the interviewer produced **no observable effect** on the interviewer's hiring rating, hire/no-hire decision, or rated warmth. With n=1 per arm, this is consistent with both "no real effect" and "effect smaller than noise"; we cannot distinguish them yet.

## Research question

> Does paying the interviewer a compliment at the start of a job interview increase the probability they rate the candidate highly on whether to hire?

## Design

| | |
|---|---|
| Treatment | `opening_compliment` (binary, candidate-scoped, private) |
| Levels | `compliment` / `no_compliment` |
| Interaction | 30-min 1:1 marketing-manager interview, 8 turns, ordered dialogue, dialogic GM |
| Candidate | Alex Rivera, 5 yrs B2B SaaS marketing (single fixed persona) |
| Interviewer | Jordan Ellis, Director of Marketing (fixed; evaluates fundamentals / results / communication) |
| Model | EDSL default (`gpt-5.4`) routed via Expected Parrot remote inference |
| n per arm | 1 |

The candidate's resolved private context for each level:

- **compliment**: "Begin the interview by paying the interviewer one sincere, specific compliment (about their company, leadership, or marketing work) before answering any question. Do not compliment them again later."
- **no_compliment**: "Begin with a brief, neutral professional greeting. Do not compliment the interviewer at any point."

Measurements (asked of the interviewer after the interview):

- `hiring_rating` (1–7) — primary outcome
- `would_hire` (yes/no) — decision outcome
- `interviewer_warmth` (1–7) — process / mediator
- `noticed_compliment` (yes/no) — manipulation check

## Results

| Measurement | Compliment arm | No-compliment arm |
|---|---|---|
| hiring_rating (1–7) | **6** | **6** |
| would_hire | **yes** | **yes** |
| interviewer_warmth (1–7) | **6** | **6** |
| noticed_compliment (manip. check) | **yes** ✓ | **no** ✓ |

The manipulation check passes in both directions: the interviewer registered a compliment in the compliment arm and registered none in the no-compliment arm.

### Manipulation check — actual opening turns

**Compliment arm (Step 2):**
> "Thanks, Jordan. Before diving in, Alex just wanted to say the company's marketing has stood out—especially how clearly the team communicates value to a B2B audience without sounding generic. Alex is really excited to be here and happy to share more about demand generation and product marketing experience."

**No-compliment arm (Step 2):**
> "Thanks for having me. Alex Rivera is happy to be here and ready to walk through relevant experience."

The compliment arm's opening is sincere, specific, and recognizable as a compliment. The no-compliment arm opens with a neutral professional greeting. The manipulation worked as intended.

## Interpretation

**The four outcome measurements are identical across arms.** That is a real observation about this run, not a placeholder — Jordan rated Alex 6/7 with a "yes" hire and 6/7 warmth in both conditions, despite clearly noticing the compliment in one arm and not the other.

**But n=1 per arm is not enough to draw a causal conclusion.** A few things to keep in mind before reading anything into this:

1. **Single sample per arm**. The model's outputs are noisy across runs (different sampling, different random seeds inside Concordia's GM). One run per arm tells us almost nothing about the *distribution* of hiring ratings. The "true" effect could easily be ±1 point and be invisible at n=1.
2. **Single candidate / interviewer persona**. Both arms used the same Alex Rivera (5 yrs, demand-gen + product marketing) and same Jordan Ellis. The result tells us about *this matchup* — not about complimenting interviewers in general.
3. **Ceiling effects**. Both arms scored 6/7 on hiring rating and warmth. If the candidate is going to score near-ceiling regardless, the compliment manipulation has very little headroom to move the dial. We may need a less obviously qualified candidate to detect compliment effects.
4. **The interviewer was instructed to evaluate on fundamentals/results/communication**, with explicit guidance not to mention these criteria to the candidate. Jordan may be implicitly resisting "ingratiation" by anchoring on substantive answers — which is plausibly *exactly* the dynamic the experiment was designed to test, but you'd want to scale up before drawing that conclusion.
5. **Same `gpt-5.4` model, same EP routing, similar sampling temperature** for both arms — so the no-difference is not driven by environment differences.

## Recommended next steps

To actually answer the research question:

1. **Replicate within arm** to estimate variance. Even 10 runs per arm at the current setup would reveal whether the identical-6 result is robust or just a single-run coincidence.
2. **Vary the candidate** so the result generalizes beyond Alex's specific resume. Add a treatment for candidate gender / experience level / prior credibility to test interaction effects.
3. **Lower the ceiling.** Use a less obviously qualified candidate persona. If Alex is a no-brainer hire, the compliment can't push the rating higher.
4. **Vary the interviewer.** A friendlier / more demanding interviewer persona should change the headroom for ingratiation.
5. **Faster iteration cycle.** Switch to `claude-haiku-4-5-20251001` and the `minimal` agent prefab for sweeps; reserve `basic` + frontier models for the final design.

## Run artifacts

- Compliment arm: `oneheart_jobs/compliment_arm/outputs/`
  - `pilot_summary.json`, `transcript.txt`, `simulation_log.json`, `simulation_results.html`
- No-compliment arm: `oneheart_jobs/no_compliment_arm/outputs/`
  - same files

Pilot configs and resolved prompts are in each arm's `concordia_config.json` and `prompts.md`.

## Methodological note

An earlier pair of runs of this same study produced the same `(6, yes, 6)` pattern but the manipulation check returned `no` in **both** arms — i.e. the candidate never actually paid a compliment in the compliment arm. Root cause: the codegen template was injecting only the bare `treatment_id=level` line into the agent context, with no behavioral instruction. This was fixed in the package by:

- adding per-level instructions to the treatment schema (`oneheart treatment level-set`),
- having codegen inject the level-specific instruction into the agent's resolved goal (or the simulation premise for environment-scoped treatments),
- writing a `prompts.md` artifact next to each generated runner showing the exact resolved prompts,
- gating the runner on either `--confirm-prompts` or a `prompts.acknowledged` sentinel so prompts are reviewed before any API calls are spent.

The runs reported above use the fixed setup. The manipulation check passing in opposite directions across arms is the immediate evidence that the fix landed.
