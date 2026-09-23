from __future__ import annotations

from .env import check_environment


def validate_study(study: dict, check_env: bool = False) -> tuple[list[dict], list[dict]]:
    issues: list[dict] = []
    warnings: list[dict] = []
    interaction = study.get("interaction", {})
    if not interaction.get("premise"):
        issues.append({"code": "MISSING_PREMISE", "message": "Study is missing an interaction premise."})
    if not interaction.get("protocol"):
        issues.append({"code": "MISSING_PROTOCOL", "message": "Study is missing an interaction protocol."})
    if not interaction.get("max_turns") or int(interaction.get("max_turns") or 0) < 1:
        issues.append({"code": "INVALID_MAX_TURNS", "message": "Study must set max_turns >= 1."})
    if len(study.get("agents", [])) < 2:
        issues.append({"code": "MISSING_AGENTS", "message": "Study must define at least two agents."})
    for agent in study.get("agents", []):
        if not agent.get("role"):
            issues.append({"code": "MISSING_AGENT_ROLE", "message": f"Agent '{agent['id']}' is missing a role."})
        if not agent.get("goal"):
            issues.append({"code": "MISSING_AGENT_GOAL", "message": f"Agent '{agent['id']}' is missing a goal."})
    if not study.get("measurements"):
        issues.append({"code": "MISSING_MEASUREMENT", "message": "Study must define at least one measurement."})
    for treatment in study.get("treatments", []):
        if len(treatment.get("levels", [])) < 2:
            issues.append({"code": "INVALID_TREATMENT_LEVELS", "message": f"Treatment '{treatment['id']}' must have at least two levels."})
        if treatment.get("scope") == "team":
            instructions = treatment.get("agent_level_instructions", {})
            missing = [f"{level}:{agent['id']}" for level in treatment.get("levels", [])
                       for agent in study["agents"] if not instructions.get(level, {}).get(agent['id'])]
            if missing:
                issues.append({"code": "INCOMPLETE_TEAM_TREATMENT", "message":
                               f"Team treatment '{treatment['id']}' needs an instruction for every level/agent: {', '.join(missing)}. Use treatment level-set --agent."})
            continue
        level_instructions = treatment.get("level_instructions") or {}
        missing = [level for level in treatment.get("levels", []) if not level_instructions.get(level)]
        if missing:
            warnings.append(
                {
                    "code": "MISSING_LEVEL_INSTRUCTION",
                    "message": (
                        f"Treatment '{treatment['id']}' has no behavioral instruction for "
                        f"level(s): {', '.join(missing)}. The agent will only see the bare "
                        "key=value, which usually fails to drive behavior. Use "
                        "`oneheart treatment level-set` to register an instruction per level."
                    ),
                }
            )
    dialogue_protocols = {"ordered_dialogue", "random_dialogue", "gm_choice_dialogue"}
    protocol = (interaction.get("protocol") or "").strip()
    if protocol in dialogue_protocols:
        non_conversational = [
            agent for agent in study.get("agents", [])
            if (agent.get("prefab") or "basic") != "conversational"
        ]
        if non_conversational:
            ids = ", ".join(agent["id"] for agent in non_conversational)
            warnings.append(
                {
                    "code": "PREFAB_DIALOGUE_MISMATCH",
                    "message": (
                        f"Study uses dialogue protocol '{protocol}' but agent(s) [{ids}] "
                        "use a non-conversational prefab. The dialogic game master prompts "
                        "the model in third-person narrative voice (e.g. 'Jordan is excited "
                        "to learn...'), so transcripts read as narration rather than "
                        "first-person dialogue. Consider re-creating these agents with "
                        "`--prefab conversational` for cleaner dialogue."
                    ),
                }
            )
    if study.get("derived", {}).get("condition_count", 1) > 32:
        warnings.append({"code": "LARGE_CONDITION_COUNT", "message": "Condition count is large for a pilot-first workflow."})
    if check_env:
        env = check_environment()
        if env["status"] != "ok":
            warnings.append({"code": "ENVIRONMENT_NOT_READY", "message": f"Environment status is {env['status']}."})
    return issues, warnings


def infer_phase(project_exists: bool, studies: list[dict], generated_count: int, run_count: int) -> str:
    if not project_exists:
        return "no-project"
    if not studies:
        return "empty-project"
    complete = [
        study for study in studies
        if not validate_study(study)[0]
    ]
    if not complete:
        return "drafting"
    if generated_count == 0:
        return "ready-for-pilot"
    if run_count == 0:
        return "pilot-generated"
    return "runs-recorded"


def checklist_for_phase(phase: str) -> list[str]:
    if phase == "no-project":
        return ["Create a OneHeart project."]
    if phase == "empty-project":
        return ["Create a study.", "Define the simulation interaction."]
    if phase == "drafting":
        return ["Add at least two agents.", "Define at least one measurement.", "Set interaction protocol and max turns."]
    if phase == "ready-for-pilot":
        return ["Run validate.", "Generate pilot artifacts.", "Inspect generated config and script."]
    if phase == "pilot-generated":
        return ["Run the pilot script.", "Record the run outputs."]
    return ["Review saved outputs and manipulation checks.", "Use codegen experiment to generate conditions and repetitions.", "Inspect experiment run without --execute before paid execution.", "Export measured outcomes after recording runs."]
