from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

from . import __version__
from .codegen import export_outcomes, generate_pilot
from .transcript import PLACEHOLDER as CHAT_PLACEHOLDER
from .transcript import embed_chat, extract_turns_from_log, render_transcript_html
from .docs import DOCS, load_doc, search_docs
from .env import check_environment
from .errors import RunError, EnvironmentError, GenerationError, NotFound, OneHeartError, UserError, ValidationError
from .output import fail, finish
from .project import Project, create_project, empty_study, find_project, record_run, slugify, update_derived, utc_now
from .workflow import checklist_for_phase, infer_phase, validate_study
from .experiments import generate_experiment, run_experiment

app = typer.Typer(no_args_is_help=True, add_completion=False)
study_app = typer.Typer(no_args_is_help=True)
agent_app = typer.Typer(no_args_is_help=False)
treatment_app = typer.Typer(no_args_is_help=True)
measurement_app = typer.Typer(no_args_is_help=True)
docs_app = typer.Typer(no_args_is_help=True)
codegen_app = typer.Typer(no_args_is_help=True)
run_app = typer.Typer(no_args_is_help=True)
export_app = typer.Typer(no_args_is_help=True)
experiment_app = typer.Typer(no_args_is_help=True)


class CliContext:
    def __init__(self, project: Path | None, human: bool, quiet: bool, jsonl_progress: bool):
        self.project = project
        self.human = human
        self.quiet = quiet
        self.jsonl_progress = jsonl_progress


@app.callback()
def callback(
    ctx: typer.Context,
    project: Path | None = typer.Option(None, "--project", help="Override project root."),
    human: bool = typer.Option(False, "--human", help="Use human-readable output."),
    quiet: bool = typer.Option(False, "--quiet", help="Suppress successful human output."),
    jsonl_progress: bool = typer.Option(False, "--jsonl-progress", help="Reserved for future long-running commands."),
) -> None:
    ctx.obj = CliContext(project=project, human=human, quiet=quiet, jsonl_progress=jsonl_progress)


def ctx_opts(ctx: typer.Context) -> CliContext:
    return ctx.obj or CliContext(None, False, False, False)


def project_from_ctx(ctx: typer.Context, require: bool = True) -> Project | None:
    return find_project(override=ctx_opts(ctx).project, require=require)


def run_status_counts(project: Project) -> dict:
    counts = {}
    for path in project.runs_dir.glob("*/meta.json"):
        state = json.loads(path.read_text()).get("status", "recorded")
        counts[state] = counts.get(state, 0) + 1
    return counts


def command_name(ctx: typer.Context) -> str:
    root_name = ctx.find_root().info_name or "oneheart"
    suffix = ctx.command_path.replace(root_name, "", 1).strip()
    return "oneheart" + (f" {suffix}" if suffix else "")


def resolve_study_id(project: Project, study_id: str | None) -> str:
    if study_id:
        return slugify(study_id)
    default = project.load_default_study()
    if default:
        return default
    raise UserError("No study id provided and no default study is set.", {}, "Pass a study id or run `oneheart study set-default <study>`.")


@app.command("init")
def init_command(ctx: typer.Context, path: str, title: str | None = typer.Option(None, "--title")) -> None:
    command = command_name(ctx)
    try:
        project = create_project(Path(path), title=title)
        finish(
            command,
            project.root,
            data={"project_id": project.load_project_meta()["id"], "title": project.load_project_meta()["title"]},
            next_steps=[{"label": "Create a study", "command": f"oneheart --project {project.root} study create my_study --title \"My Study\" --description \"Describe the scenario.\""}],
            human=ctx_opts(ctx).human,
        )
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@app.command("doctor")
def doctor_command(ctx: typer.Context) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=False)
        finish(command, project.root if project else None, data={"environment": check_environment()}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@app.command("status")
def status_command(ctx: typer.Context) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=False)
        environment = check_environment()
        if project is None:
            phase = infer_phase(False, [], 0, 0)
            finish(
                command,
                None,
                data={"phase": phase, "counts": {"studies": 0, "generated": 0, "runs": 0}, "environment": environment},
                next_steps=[{"label": "Create a project", "command": "oneheart init my_project --title \"My Project\""}],
                human=ctx_opts(ctx).human,
            )
            return
        studies = [project.load_study(study_id) for study_id in project.study_ids()]
        phase = infer_phase(True, studies, len(list(project.generated_dir.glob("*"))), len(list(project.runs_dir.glob("*"))))
        finish(
            command,
            project.root,
            data={
                "phase": phase,
                "counts": {
                    "studies": len(studies),
                    "generated": len(list(project.generated_dir.glob("*"))),
                    "runs": len(list(project.runs_dir.glob("*"))),
                },
                "default_study": project.load_default_study(),
                "run_status_counts": run_status_counts(project),
                "environment": environment,
            },
            next_steps=[{"label": "See the workflow", "command": "oneheart docs show workflow"}],
            human=ctx_opts(ctx).human,
        )
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@app.command("validate")
def validate_command(
    ctx: typer.Context,
    study_id: str | None = typer.Argument(None),
    check_env: bool = typer.Option(False, "--check-env", help="Validate environment readiness too."),
) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        study_ids = [resolve_study_id(project, study_id)] if study_id or project.load_default_study() else project.study_ids()
        reports = []
        overall_issues = 0
        overall_warnings = 0
        for current in study_ids:
            study = project.load_study(current)
            study = update_derived(study)
            project.save_study(study)
            issues, warnings = validate_study(study, check_env=check_env)
            overall_issues += len(issues)
            overall_warnings += len(warnings)
            reports.append({"study_id": current, "issues": issues, "warnings": warnings, "valid": len(issues) == 0})
        finish(
            command,
            project.root,
            data={"valid": overall_issues == 0, "reports": reports, "issue_count": overall_issues, "warning_count": overall_warnings},
            human=ctx_opts(ctx).human,
        )
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


def _project_progress(project):
    studies = [project.load_study(sid) for sid in project.study_ids()] if project else []
    generated = len(list(project.generated_dir.glob("*"))) if project else 0
    runs = len(list(project.runs_dir.glob("*"))) if project else 0
    phase = infer_phase(project is not None, studies, generated, runs)
    return phase, {"studies": len(studies), "generated": generated, "runs": runs}


@app.command("agent-start")
def agent_start_command(
    ctx: typer.Context,
    include_guide: bool = typer.Option(True, "--include-guide/--no-guide"),
) -> None:
    """Return state-aware instructions for an agent driving OneHeart."""
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=False)
        phase, counts = _project_progress(project)
        payload = {
            "what_this_is": (
                "`oneheart` is a study-definition and code-generation CLI for "
                "Concordia-based social simulations."
            ),
            "project_exists": project is not None,
            "state": {
                "phase": phase,
                "counts": counts,
                "checklist": checklist_for_phase(phase),
                "run_status_counts": run_status_counts(project) if project else {},
            },
            "primary_doc": "workflow",
            "agent_guide": load_doc("agent-guide"),
            "learn_more": {
                "recommended_docs": [
                    "overview", "workflow", "getting-started", "study-design",
                    "environment", "codegen", "experiments", "agent-guide",
                ],
                "commands": ["oneheart docs list", "oneheart docs show workflow", "oneheart status"],
            },
        }
        if include_guide:
            payload["guide"] = load_doc("workflow")
        finish(command, project.root if project else None, data=payload, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


app.command("guide")(agent_start_command)


@app.command("next")
def next_command(ctx: typer.Context) -> None:
    """Show the checklist for the current project phase."""
    project = project_from_ctx(ctx, require=False)
    phase, _ = _project_progress(project)
    finish(command_name(ctx), project.root if project else None,
           data={"phase": phase, "checklist": checklist_for_phase(phase)},
           human=ctx_opts(ctx).human)


@docs_app.command("list")
def docs_list(ctx: typer.Context) -> None:
    command = command_name(ctx)
    try:
        finish(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, data={"topics": [{"topic": k, "title": v["title"], "summary": v["summary"]} for k, v in DOCS.items()]}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@docs_app.command("show")
def docs_show(ctx: typer.Context, topic: str) -> None:
    command = command_name(ctx)
    try:
        if topic not in DOCS:
            raise NotFound(f"No doc '{topic}'.", {"topic": topic}, "Run `oneheart docs list` to see available topics.")
        finish(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, data={"topic": topic, "title": DOCS[topic]["title"], "markdown": load_doc(topic)}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@docs_app.command("search")
def docs_search(ctx: typer.Context, query: str) -> None:
    command = command_name(ctx)
    try:
        finish(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, data={"query": query, "matches": search_docs(query)}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, None, exc, human=ctx_opts(ctx).human)


@study_app.command("create")
def study_create(ctx: typer.Context, study_id: str, title: str = typer.Option(..., "--title"), description: str = typer.Option(..., "--description")) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        sid = slugify(study_id)
        if project.study_path(sid).exists():
            raise UserError(f"Study '{sid}' already exists.", {"study": sid}, "Choose a different study id.")
        study = empty_study(sid, title, description)
        project.save_study(study)
        if project.load_default_study() is None:
            project.set_default_study(sid)
        finish(command, project.root, data={"study": study}, next_steps=[{"label": "Set interaction", "command": f"oneheart study set-interaction {sid} --premise \"...\" --protocol ordered_dialogue --max-turns 12 --game-master dialogic"}], human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@study_app.command("set-interaction")
def study_set_interaction(
    ctx: typer.Context,
    study_id: str,
    premise: str = typer.Option(..., "--premise"),
    protocol: str = typer.Option(..., "--protocol"),
    max_turns: int = typer.Option(..., "--max-turns"),
    game_master: str = typer.Option(..., "--game-master"),
) -> None:
    command = command_name(ctx)
    try:
        if protocol not in {"ordered_dialogue", "random_dialogue", "gm_choice_dialogue"}:
            raise UserError("Unsupported protocol.", {"protocol": protocol}, "Use ordered_dialogue, random_dialogue, or gm_choice_dialogue.")
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        study["interaction"] = {"premise": premise, "protocol": protocol, "max_turns": max_turns, "game_master": game_master}
        project.save_study(update_derived(study))
        finish(command, project.root, data={"study": study}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@study_app.command("show")
def study_show(ctx: typer.Context, study_id: str | None = typer.Argument(None)) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        finish(command, project.root, data={"study": study}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@study_app.command("list")
def study_list(ctx: typer.Context) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        studies = []
        for study_id in project.study_ids():
            study = project.load_study(study_id)
            issues, _ = validate_study(study)
            studies.append({"id": study_id, "title": study["title"], "valid": len(issues) == 0})
        finish(command, project.root, data={"studies": studies}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@study_app.command("set-default")
def study_set_default(ctx: typer.Context, study_id: str) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        sid = resolve_study_id(project, study_id)
        project.load_study(sid)
        project.set_default_study(sid)
        finish(command, project.root, data={"default_study": sid}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@agent_app.command("add")
def agent_add(
    ctx: typer.Context,
    study_id: str,
    agent_id: str,
    name: str = typer.Option(..., "--name"),
    role: str = typer.Option(..., "--role"),
    goal: str = typer.Option(..., "--goal"),
    public_bio: str = typer.Option("", "--public-bio"),
    private_context: str = typer.Option("", "--private-context"),
    prefab: str = typer.Option("basic", "--prefab"),
    model: str | None = typer.Option(None, "--model"),
) -> None:
    command = command_name(ctx)
    try:
        if prefab not in {"minimal", "basic", "conversational"}:
            raise UserError("Unsupported prefab.", {"prefab": prefab}, "Use minimal, basic, or conversational.")
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        aid = slugify(agent_id)
        if any(agent["id"] == aid for agent in study["agents"]):
            raise UserError(f"Agent '{aid}' already exists.", {"agent": aid}, "Use a new agent id.")
        study["agents"].append(
            {
                "id": aid,
                "name": name,
                "role": role,
                "goal": goal,
                "public_bio": public_bio,
                "private_context": private_context,
                "prefab": prefab,
                "model": model,
                "attributes": {},
            }
        )
        project.save_study(update_derived(study))
        finish(command, project.root, data={"study": study["id"], "agent_id": aid}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@agent_app.command("attribute-set")
def agent_attribute_set(ctx: typer.Context, study_id: str, agent_id: str, pair: str) -> None:
    command = command_name(ctx)
    try:
        if "=" not in pair:
            raise UserError("Attributes must use key=value syntax.", {"value": pair}, "Pass values like `experience_years=8`.")
        key, value = pair.split("=", 1)
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        for agent in study["agents"]:
            if agent["id"] == slugify(agent_id):
                agent["attributes"][key] = value
                project.save_study(update_derived(study))
                finish(command, project.root, data={"study": study["id"], "agent_id": agent["id"], "attributes": agent["attributes"]}, human=ctx_opts(ctx).human)
                return
        raise NotFound(f"Agent '{agent_id}' does not exist.", {"agent": agent_id}, "Run `oneheart study show <study>` to inspect current agents.")
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@treatment_app.command("add")
def treatment_add(
    ctx: typer.Context,
    study_id: str,
    treatment_id: str,
    scope: str = typer.Option(..., "--scope"),
    target: str | None = typer.Option(None, "--target"),
    type_: str = typer.Option(..., "--type"),
    levels: str = typer.Option(..., "--levels"),
    public: bool = typer.Option(True, "--public/--private"),
    description: str = typer.Option("", "--description"),
) -> None:
    command = command_name(ctx)
    try:
        if scope not in {"study", "agent", "environment", "team"}:
            raise UserError("Unsupported scope.", {"scope": scope}, "Use study, agent, team, or environment.")
        if type_ not in {"categorical", "ordinal", "binary", "numeric"}:
            raise UserError("Unsupported treatment type.", {"type": type_}, "Use categorical, ordinal, binary, or numeric.")
        parsed_levels = [item.strip() for item in levels.split(",") if item.strip()]
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        tid = slugify(treatment_id)
        if any(treatment["id"] == tid for treatment in study["treatments"]):
            raise UserError(f"Treatment '{tid}' already exists.", {"treatment": tid}, "Use a new treatment id.")
        if scope == "agent" and not any(agent["id"] == slugify(target or "") for agent in study["agents"]):
            raise UserError("Agent-scoped treatment target does not exist.", {"target": target}, "Add the agent first or choose an existing agent.")
        study["treatments"].append(
            {
                "id": tid,
                "label": tid,
                "scope": scope,
                "target": slugify(target) if target else None,
                "type": type_,
                "levels": parsed_levels,
                "public": public,
                "description": description,
                "level_instructions": {},
            }
        )
        project.save_study(update_derived(study))
        finish(command, project.root, data={"study": study["id"], "treatment_id": tid, "condition_count": study["derived"]["condition_count"]}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@treatment_app.command("level-set")
def treatment_level_set(
    ctx: typer.Context,
    study_id: str,
    treatment_id: str,
    level: str,
    instruction: str = typer.Option(..., "--instruction"),
    agent_id: str | None = typer.Option(None, "--agent", help="Target agent for a team treatment level."),
) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        tid = slugify(treatment_id)
        treatment = next((t for t in study["treatments"] if t["id"] == tid), None)
        if treatment is None:
            raise UserError(f"Treatment '{tid}' not found.", {"treatment": tid}, "Add the treatment with `oneheart treatment add` first.")
        if level not in treatment["levels"]:
            raise UserError(
                f"Level '{level}' is not declared for treatment '{tid}'.",
                {"treatment": tid, "level": level, "declared_levels": treatment["levels"]},
                "Use one of the declared levels, or recreate the treatment with the desired levels.",
            )
        if treatment["scope"] == "team":
            if not agent_id or slugify(agent_id) not in {a["id"] for a in study["agents"]}:
                raise UserError("Team treatments require an existing --agent.")
            treatment.setdefault("agent_level_instructions", {}).setdefault(level, {})[slugify(agent_id)] = instruction
        else:
            if agent_id:
                raise UserError("--agent on level-set is only supported for team treatments.")
            treatment.setdefault("level_instructions", {})[level] = instruction
        project.save_study(update_derived(study))
        finish(
            command,
            project.root,
            data={
                "study": study["id"],
                "treatment_id": tid,
                "level": level,
                "level_instructions": treatment.get("level_instructions", {}),
                "agent_level_instructions": treatment.get("agent_level_instructions", {}),
            },
            human=ctx_opts(ctx).human,
        )
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@measurement_app.command("add")
def measurement_add(
    ctx: typer.Context,
    study_id: str,
    measurement_id: str,
    kind: str = typer.Option(..., "--kind"),
    response_type: str = typer.Option(..., "--response-type"),
    agent: str = typer.Option(..., "--agent"),
    prompt: str = typer.Option(..., "--prompt"),
) -> None:
    command = command_name(ctx)
    try:
        if kind not in {"outcome", "process", "manipulation_check"}:
            raise UserError("Unsupported measurement kind.", {"kind": kind}, "Use outcome, process, or manipulation_check.")
        if response_type not in {"text", "categorical", "ordinal", "numeric", "boolean"}:
            raise UserError("Unsupported response type.", {"response_type": response_type}, "Use text, categorical, ordinal, numeric, or boolean.")
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        if agent != "game_master" and not any(item["id"] == slugify(agent) for item in study["agents"]):
            raise UserError("Measurement target does not exist.", {"agent": agent}, "Use `game_master` or an existing agent id.")
        mid = slugify(measurement_id)
        if any(measurement["id"] == mid for measurement in study["measurements"]):
            raise UserError(f"Measurement '{mid}' already exists.", {"measurement": mid}, "Use a new measurement id.")
        study["measurements"].append(
            {
                "id": mid,
                "kind": kind,
                "response_type": response_type,
                "agent": "game_master" if agent == "game_master" else slugify(agent),
                "prompt": prompt,
                "options": None,
                "aggregation": None,
            }
        )
        project.save_study(update_derived(study))
        finish(command, project.root, data={"study": study["id"], "measurement_id": mid}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@codegen_app.command("pilot")
def codegen_pilot(
    ctx: typer.Context,
    study_id: str | None = typer.Argument(None),
    selector: str = typer.Option("midpoint", "--selector"),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    check_env: bool = typer.Option(True, "--check-env/--no-check-env"),
) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        study = project.load_study(resolve_study_id(project, study_id))
        study = update_derived(study)
        project.save_study(study)
        issues, warnings = validate_study(study)
        if issues:
            raise ValidationError("Study is not ready for pilot code generation.", {"study": study["id"], "issues": issues}, "Run `oneheart validate` to inspect the missing requirements.")
        environment = check_environment()
        if not check_env:
            environment = {**environment, "status": "ok"}
        jobs_dir = output_dir or (project.root / project.load_project_meta()["default_output_dir"] / study["id"])
        result = generate_pilot(project, study, jobs_dir, selector, environment)
        finish(command, project.root, data=result, artifacts={"job_dir": result["output_dir"]}, warnings=warnings, next_steps=[{"label": "Run the pilot", "command": result["run_command"]}], human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@codegen_app.command("experiment")
def codegen_experiment(
    ctx: typer.Context,
    study_id: str | None = typer.Argument(None),
    repetitions: int = typer.Option(2, "--repetitions", min=1),
    output_dir: Path | None = typer.Option(None, "--output-dir"),
    max_runs: int = typer.Option(256, "--max-runs", min=1),
    check_env: bool = typer.Option(True, "--check-env/--no-check-env"),
) -> None:
    project = None
    try:
        project = project_from_ctx(ctx)
        study = project.load_study(resolve_study_id(project, study_id))
        issues, warnings = validate_study(study)
        if issues:
            raise ValidationError("Study is not ready for experiment generation.", {"issues": issues})
        environment = check_environment() if check_env else {"status": "ok"}
        target = output_dir or project.root / "oneheart_jobs" / (study["id"] + "_experiment")
        result = generate_experiment(project, study, target, repetitions, environment, max_runs)
        warnings.append({"code": "INDEPENDENCE_UNVERIFIED", "message": "Repetition IDs do not guarantee independent model calls; inspect cache/seed behavior."})
        finish(command_name(ctx), project.root, data=result, warnings=warnings, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command_name(ctx), project.root if project else None, exc, human=ctx_opts(ctx).human)


@experiment_app.command("run")
def experiment_run(
    ctx: typer.Context,
    manifest: Path,
    execute: bool = typer.Option(False, "--execute"),
    confirm_prompts: bool = typer.Option(False, "--confirm-prompts"),
    workers: int = typer.Option(1, "--workers", min=1, max=32),
    model: str | None = typer.Option(None, "--model"),
    service_name: str | None = typer.Option(None, "--service-name"),
    disable_remote_inference: bool = typer.Option(False, "--disable-remote-inference"),
    disable_language_model: bool = typer.Option(False, "--disable-language-model"),
    concordia_src: Path | None = typer.Option(None, "--concordia-src"),
    retry_failed_measurements: bool = typer.Option(False, "--retry-failed-measurements"),
) -> None:
    project = None
    try:
        project = project_from_ctx(ctx)
        result = run_experiment(
            project, manifest, execute=execute, confirm_prompts=confirm_prompts, workers=workers,
            model=model, service_name=service_name, disable_remote_inference=disable_remote_inference,
            disable_language_model=disable_language_model, concordia_src=concordia_src,
            retry_failed_measurements=retry_failed_measurements,
        )
        if execute and (result['counts']['failed'] or result['counts']['pending']):
            raise RunError("Experiment is incomplete; completed stages were preserved.", result,
                           "Inspect attempt logs, fix the failure, and rerun the same command to resume.")
        finish(command_name(ctx), project.root, data=result, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command_name(ctx), project.root if project else None, exc, human=ctx_opts(ctx).human)


@run_app.command("record")
def run_record(
    ctx: typer.Context,
    study_id: str,
    run_type: str = typer.Option(..., "--type"),
    generated: str = typer.Option(..., "--generated"),
    outputs: list[str] = typer.Option([], "--outputs"),
    seed: int | None = typer.Option(None, "--seed"),
    model: str | None = typer.Option(None, "--model"),
    run_id: str | None = typer.Option(None, "--id"),
) -> None:
    command = command_name(ctx)
    try:
        if run_type not in {"pilot", "experiment"}:
            raise UserError("Unsupported run type.", {"run_type": run_type}, "Use pilot or experiment.")
        project = project_from_ctx(ctx, require=True)
        sid = resolve_study_id(project, study_id)
        project.load_study(sid)
        payload = {
            "id": run_id or f"{run_type}_{utc_now().replace(':', '').replace('-', '')}",
            "study_id": sid,
            "run_type": run_type,
            "generated_artifact_id": generated,
            "executed_at": utc_now(),
            "seed": seed,
            "model": model,
            "condition_selector": None,
            "output_paths": outputs,
            "notes": None,
        }
        run_dir = record_run(project, payload)
        finish(command, project.root, data={"run_id": payload["id"], "run_dir": str(run_dir)}, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@export_app.command("outcomes")
def export_outcomes_command(ctx: typer.Context, output: Path = typer.Option(Path(".oneheart/exports/outcomes.csv"), "--output")) -> None:
    command = command_name(ctx)
    try:
        project = project_from_ctx(ctx, require=True)
        resolved = output if output.is_absolute() else project.root / output
        result = export_outcomes(project, resolved)
        finish(command, project.root, data=result, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_from_ctx(ctx, require=False).root if project_from_ctx(ctx, require=False) else None, exc, human=ctx_opts(ctx).human)


@export_app.command("chat-html")
def export_chat_html_command(
    ctx: typer.Context,
    log_path: Path = typer.Argument(..., help="Concordia simulation log JSON."),
    output: Path = typer.Option(
        None,
        "--output",
        "-o",
        help="Output HTML path. Defaults to <log>_chat.html alongside the log.",
    ),
    title: str = typer.Option(None, "--title", help="Optional title above the chat container."),
    left_speaker: str = typer.Option(
        None,
        "--left-speaker",
        help="Speaker whose bubbles render on the left. Defaults to the first speaker encountered.",
    ),
) -> None:
    """Render a Concordia simulation log as chat-bubble HTML for report embedding."""
    command = command_name(ctx)
    project = project_from_ctx(ctx, require=False)
    project_root = project.root if project else None
    try:
        if not log_path.exists():
            raise UserError(
                code="log_not_found",
                message=f"Log file not found: {log_path}",
                hint="Pass a path to the JSON output of simulation.play(return_structured_log=True).",
            )
        turns = extract_turns_from_log(str(log_path))
        if not turns:
            raise UserError(
                code="no_turns_found",
                message=f"No dialogue turns found in {log_path}",
                hint="Verify the log uses the Concordia structured-log format.",
            )
        if output is None:
            output = log_path.with_name(log_path.stem + "_chat.html")
        elif not output.is_absolute() and project_root is not None:
            output = project_root / output
        render_transcript_html(turns, str(output), left_speaker=left_speaker, title=title)
        result = {
            "log": str(log_path),
            "output": str(output),
            "n_turns": len(turns),
        }
        finish(command, project_root, data=result, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_root, exc, human=ctx_opts(ctx).human)


@export_app.command("embed-chat")
def export_embed_chat_command(
    ctx: typer.Context,
    chat_path: Path = typer.Argument(..., help="Chat HTML produced by `oneheart export chat-html`."),
    report_path: Path = typer.Argument(..., help="writeup/report.md to embed into."),
) -> None:
    """Splice rendered chat HTML into a report.md placeholder.

    Replaces every ``<!-- CHAT_TRANSCRIPT -->`` marker in *report_path*
    with the contents of *chat_path*. The replacement is in-place.
    """
    command = command_name(ctx)
    project = project_from_ctx(ctx, require=False)
    project_root = project.root if project else None
    try:
        if not chat_path.exists():
            raise UserError(
                code="chat_not_found",
                message=f"Chat HTML not found: {chat_path}",
                hint="Run `oneheart export chat-html` first.",
            )
        if not report_path.exists():
            raise UserError(
                code="report_not_found",
                message=f"Report file not found: {report_path}",
                hint="Pass the path to writeup/report.md.",
            )
        n = embed_chat(str(chat_path), str(report_path))
        if n == 0:
            raise UserError(
                code="no_placeholder",
                message=f"No '{CHAT_PLACEHOLDER}' marker found in {report_path}",
                hint=f"Add `{CHAT_PLACEHOLDER}` to report.md where the transcript should appear.",
            )
        result = {
            "chat": str(chat_path),
            "report": str(report_path),
            "replacements": n,
        }
        finish(command, project_root, data=result, human=ctx_opts(ctx).human)
    except Exception as exc:
        fail(command, project_root, exc, human=ctx_opts(ctx).human)


app.add_typer(docs_app, name="docs")
app.add_typer(study_app, name="study")
app.add_typer(agent_app, name="agent")
app.add_typer(treatment_app, name="treatment")
app.add_typer(measurement_app, name="measurement")
app.add_typer(codegen_app, name="codegen")
app.add_typer(run_app, name="run")
app.add_typer(export_app, name="export")
app.add_typer(experiment_app, name="experiment")


def main() -> None:
    try:
        app()
    except OneHeartError as exc:
        payload = {
            "command": "oneheart",
            "status": "error",
            "project_root": None,
            "data": {},
            "artifacts": {},
            "warnings": [],
            "errors": [
                {"code": exc.code, "message": exc.message, "context": exc.context, "hint": exc.hint}
            ],
            "next_steps": [],
        }
        typer.echo(json.dumps(payload, indent=2), err=True)
        sys.exit(exc.exit_code)


if __name__ == "__main__":
    main()
