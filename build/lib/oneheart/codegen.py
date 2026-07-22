from __future__ import annotations

import csv
import json
from pathlib import Path

from .errors import EnvironmentError, GenerationError
from .project import Project, sha256_text, utc_now


def _selected_condition(study: dict, selector: str) -> dict:
    condition = {}
    for treatment in study.get("treatments", []):
        levels = treatment.get("levels", [])
        if not levels:
            continue
        if selector == "first":
            value = levels[0]
        else:
            value = levels[len(levels) // 2]
        condition[treatment["id"]] = value
    return condition


def _resolved_agent_payload(study: dict, selected_condition: dict) -> list[dict]:
    resolved = []
    treatment_map = {item["id"]: item for item in study.get("treatments", [])}
    for agent in study.get("agents", []):
        context_lines = [
            f"Role: {agent['role']}",
            f"Primary objective: {agent['goal']}",
        ]
        if agent.get("public_bio"):
            context_lines.append(f"Public bio: {agent['public_bio']}")
        if agent.get("private_context"):
            context_lines.append(f"Private context: {agent['private_context']}")
        if agent.get("attributes"):
            attrs = ", ".join(f"{key}={value}" for key, value in sorted(agent["attributes"].items()))
            context_lines.append(f"Stable attributes: {attrs}")
        applied = []
        for treatment_id, value in selected_condition.items():
            treatment = treatment_map.get(treatment_id)
            if treatment is None:
                continue
            if treatment.get("scope") == "agent" and treatment.get("target") == agent["id"]:
                visibility = "public" if treatment.get("public", True) else "private"
                instruction = (treatment.get("level_instructions") or {}).get(value)
                if instruction:
                    context_lines.append(
                        f"Experimental treatment ({visibility}) — {treatment_id}={value}: {instruction}"
                    )
                else:
                    fallback = treatment.get("description") or "(no behavioral description provided)"
                    context_lines.append(
                        f"Experimental treatment ({visibility}): {treatment_id}={value}. {fallback}"
                    )
                applied.append(
                    {
                        "treatment_id": treatment_id,
                        "value": value,
                        "public": treatment.get("public", True),
                        "instruction": instruction,
                    }
                )
        resolved.append(
            {
                "id": agent["id"],
                "name": agent["name"],
                "prefab": agent["prefab"],
                "model": agent.get("model"),
                "resolved_goal": "\n".join(context_lines),
                "applied_treatments": applied,
            }
        )
    return resolved


def _render_prompts_markdown(study: dict, selected: dict, resolved_agents: list[dict], resolved_premise: str) -> str:
    lines: list[str] = []
    lines.append(f"# Prompts for `{study['id']}` — review before running\n")
    lines.append(
        "This file shows the **exact** text the runner will inject into the simulation. "
        "Review it carefully. The runner refuses to start unless you pass `--confirm-prompts` "
        "or create a sibling `prompts.acknowledged` file in the same directory.\n"
    )
    lines.append("## Selected condition\n")
    lines.append("```json")
    lines.append(json.dumps(selected, indent=2))
    lines.append("```\n")
    interaction = study.get("interaction", {})
    lines.append("## Interaction\n")
    lines.append(f"- Protocol: `{interaction.get('protocol')}`")
    lines.append(f"- Game master: `{interaction.get('game_master')}`")
    lines.append(f"- Max turns: `{interaction.get('max_turns')}`\n")
    lines.append("### Resolved premise\n")
    lines.append("```text")
    lines.append(resolved_premise)
    lines.append("```\n")
    lines.append("## Agents (resolved system prompts)\n")
    for agent in resolved_agents:
        lines.append(f"### `{agent['id']}` — {agent['name']} (prefab: `{agent['prefab']}`)\n")
        if agent.get("applied_treatments"):
            lines.append("Applied treatments:\n")
            for t in agent["applied_treatments"]:
                visibility = "public" if t.get("public", True) else "private"
                lines.append(f"- `{t['treatment_id']}` = `{t['value']}` ({visibility})")
                if t.get("instruction"):
                    lines.append(f"  - Instruction: {t['instruction']}")
                else:
                    lines.append("  - **Warning: no per-level instruction set.** The agent only sees the bare key=value.")
            lines.append("")
        lines.append("Resolved goal (full text passed to the agent):\n")
        lines.append("```text")
        lines.append(agent["resolved_goal"])
        lines.append("```\n")
    lines.append("## Measurements (extracted post-simulation)\n")
    for m in study.get("measurements", []):
        lines.append(
            f"### `{m['id']}` — asked of `{m['agent']}` "
            f"(kind: {m['kind']}, response_type: {m['response_type']})\n"
        )
        lines.append("```text")
        lines.append(m["prompt"])
        lines.append("```\n")
    return "\n".join(lines) + "\n"


def _resolved_premise(study: dict, selected_condition: dict) -> str:
    lines = [study["interaction"]["premise"]]
    for treatment in study.get("treatments", []):
        if treatment["id"] not in selected_condition:
            continue
        value = selected_condition[treatment["id"]]
        if treatment.get("scope") in {"environment", "study"}:
            instruction = (treatment.get("level_instructions") or {}).get(value)
            if instruction:
                lines.append(f"Experimental condition — {treatment['id']}={value}: {instruction}")
            else:
                fallback = treatment.get("description", "")
                lines.append(f"Experimental condition: {treatment['id']}={value}. {fallback}".strip())
    return "\n".join(line for line in lines if line)


def _script_template() -> str:
    return """from __future__ import annotations

import argparse
import json
import hashlib
import sys
from pathlib import Path


def _install_concordia_src(path_value: str | None) -> None:
    if not path_value:
        return
    candidate = Path(path_value).expanduser().resolve()
    if candidate.is_dir() and (candidate / "concordia").exists():
        if str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))


def _require_runtime(concordia_src: str | None) -> None:
    _install_concordia_src(concordia_src)
    try:
        import concordia  # noqa: F401
        import edsl  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "Missing Concordia runtime dependency: generated runners require an EDSL-compatible "
            "Concordia environment. Activate the intended environment, install the required "
            "packages, or pass --concordia-src <checkout> if Concordia is only available as source."
        ) from exc


def _require_prompts_confirmed(prompts_path: Path, confirm_prompts: bool) -> None:
    if confirm_prompts:
        return
    sentinel = prompts_path.with_name("prompts.acknowledged")
    if sentinel.exists():
        return
    raise SystemExit(
        "Prompts have not been confirmed. Review the resolved prompts before running:\\n"
        f"  open {prompts_path}\\n"
        "Then either rerun with --confirm-prompts, or create the sentinel:\\n"
        f"  touch {sentinel}"
    )


def _preflight_model(model_name: str, service_name: str | None, disable_remote_inference: bool) -> None:
    from edsl import Model, QuestionFreeText
    from edsl.coop.coop import Coop

    if not disable_remote_inference:
        coop = Coop()
        if not coop.api_key:
            raise SystemExit(
                "Model preflight failed: EXPECTED_PARROT_API_KEY is not configured. "
                "This runner is set up to route all model calls through Expected Parrot remote inference. "
                "Set the key (e.g. via `edsl auth login` or EXPECTED_PARROT_API_KEY) and retry."
            )

    edsl_model = Model(model_name, service_name=service_name) if service_name else Model(model_name)
    try:
        result = QuestionFreeText(
            question_name="oneheart_preflight",
            question_text="Reply with the single word: ok",
        ).by(edsl_model).run(disable_remote_inference=disable_remote_inference)
        answer = result.select("answer.oneheart_preflight").first()
    except Exception as exc:
        raise SystemExit(
            f"Model preflight failed for model={model_name!r} service={service_name!r}: {exc}. "
            "Check Expected Parrot API key, network access to api.expectedparrot.com, and remote inference status."
        ) from exc
    if not answer:
        raise SystemExit(
            f"Model preflight failed: model={model_name!r} service={service_name!r} returned no answer. "
            "This usually means Expected Parrot remote inference is unreachable or the model is misconfigured. "
            "Pass --disable-language-model to validate the runner without an LM."
        )


def _simple_embedder(text: str):
    import numpy as np

    digest = hashlib.sha256(text.encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big", signed=False)
    rng = np.random.default_rng(seed)
    return rng.standard_normal(128)


def _load_config() -> dict:
    config_path = Path(__file__).with_name("concordia_config.json")
    return json.loads(config_path.read_text(encoding="utf-8"))


def _prefab_key(name: str) -> str:
    mapping = {
        "minimal": "minimal__Entity",
        "basic": "basic__Entity",
        "conversational": "conversational__Entity",
    }
    try:
        return mapping[name]
    except KeyError as exc:
        raise SystemExit(f"Unsupported oneheart prefab in config: {name}") from exc


def _acting_order(protocol: str) -> str:
    mapping = {
        "ordered_dialogue": "fixed",
        "random_dialogue": "random",
        "gm_choice_dialogue": "game_master_choice",
    }
    try:
        return mapping[protocol]
    except KeyError as exc:
        raise SystemExit(f"Unsupported oneheart interaction protocol: {protocol}") from exc


def _build_simulation(config: dict, args):
    from concordia.contrib.language_models.edsl.edsl_model import EdslLanguageModel
    from concordia.language_model import no_language_model
    from concordia.prefabs import entity as entity_prefabs
    from concordia.prefabs import game_master as game_master_prefabs
    from concordia.prefabs.simulation import generic as simulation
    from concordia.typing import prefab as prefab_lib
    from concordia.utils import helper_functions

    prefabs = {
        **helper_functions.get_package_classes(entity_prefabs),
        **helper_functions.get_package_classes(game_master_prefabs),
    }
    if args.disable_language_model:
        model = no_language_model.NoLanguageModel()
    else:
        model = EdslLanguageModel(
            model_name=args.model,
            service_name=args.service_name,
            disable_remote_inference=args.disable_remote_inference,
        )

    instances = []
    for agent in config["resolved_agents"]:
        instances.append(
            prefab_lib.InstanceConfig(
                prefab=_prefab_key(agent["prefab"]),
                role=prefab_lib.Role.ENTITY,
                params={
                    "name": agent["name"],
                    "goal": agent["resolved_goal"],
                },
            )
        )

    gm_name = config["interaction"].get("game_master") or config["interaction"].get("game_master_name") or "conversation rules"
    instances.append(
        prefab_lib.InstanceConfig(
            prefab="dialogic__GameMaster",
            role=prefab_lib.Role.GAME_MASTER,
            params={
                "name": gm_name,
                "next_game_master_name": gm_name,
                "acting_order": _acting_order(config["interaction"]["protocol"]),
                "can_terminate_simulation": True,
            },
        )
    )

    sim_config = prefab_lib.Config(
        default_premise=config["resolved_premise"],
        default_max_steps=config["interaction"]["max_turns"],
        prefabs=prefabs,
        instances=instances,
    )
    sim = simulation.Simulation(
        config=sim_config,
        model=model,
        embedder=_simple_embedder,
    )
    return sim


def _build_transcript(log, config: dict) -> str:
    from concordia.utils.structured_logging import AIAgentLogInterface

    interface = AIAgentLogInterface(log)
    turns = []
    for agent in config["resolved_agents"]:
        for item in interface.get_entity_actions(agent["name"]):
            turns.append({"step": item["step"], "speaker": agent["name"], "action": str(item["action"]).strip()})
    turns.sort(key=lambda item: (item["step"], item["speaker"]))
    return "\\n".join(
        f"Step {item['step']} | {item['speaker']}: {item['action']}"
        for item in turns
        if item["action"]
    )


def _extract_measurements(config: dict, transcript: str, model_name: str, service_name: str | None, disable_remote_inference: bool) -> list[dict]:
    from edsl import Model, QuestionFreeText

    edsl_model = Model(model_name, service_name=service_name) if service_name else Model(model_name)
    results = []
    for measurement in config.get("measurements", []):
        prompt = (
            "You are extracting a study measurement from a Concordia simulation transcript.\\n"
            f"Measurement id: {measurement['id']}\\n"
            f"Measurement kind: {measurement['kind']}\\n"
            f"Response type: {measurement['response_type']}\\n"
            f"Target agent: {measurement['agent']}\\n"
            f"Instruction: {measurement['prompt']}\\n\\n"
            "Return only the answer, with no explanation.\\n\\n"
            "Transcript:\\n"
            f"{transcript}"
        )
        question = QuestionFreeText(question_name=measurement["id"], question_text=prompt)
        result = question.by(edsl_model).run(disable_remote_inference=disable_remote_inference)
        answer = result.select(f"answer.{measurement['id']}").first()
        results.append(
            {
                "id": measurement["id"],
                "kind": measurement["kind"],
                "response_type": measurement["response_type"],
                "agent": measurement["agent"],
                "prompt": measurement["prompt"],
                "value": answer,
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a OneHeart-generated Concordia pilot.")
    parser.add_argument("--model", default=None, help="EDSL model name override.")
    parser.add_argument("--service-name", default=None, help="Optional EDSL service name override.")
    parser.add_argument("--disable-remote-inference", action="store_true", help="Disable EDSL remote inference.")
    parser.add_argument("--disable-language-model", action="store_true", help="Use Concordia's no-language-model backend for testing.")
    parser.add_argument("--concordia-src", default=None, help="Path to a Concordia checkout if the package is not installed.")
    parser.add_argument("--output-dir", default=None, help="Directory for run outputs. Defaults to ./outputs next to this script.")
    parser.add_argument(
        "--confirm-prompts",
        action="store_true",
        help="Confirm you have reviewed prompts.md. Otherwise the runner refuses to start unless a sibling prompts.acknowledged sentinel exists.",
    )
    args = parser.parse_args()

    prompts_path = Path(__file__).with_name("prompts.md")
    _require_prompts_confirmed(prompts_path, args.confirm_prompts)
    _require_runtime(args.concordia_src)
    config = _load_config()
    model_name = args.model or config["model_defaults"]["default_model"]
    if not args.disable_language_model:
        _preflight_model(
            model_name=model_name,
            service_name=args.service_name,
            disable_remote_inference=args.disable_remote_inference,
        )
    sim = _build_simulation(config, argparse.Namespace(**{
        "model": model_name,
        "service_name": args.service_name,
        "disable_remote_inference": args.disable_remote_inference,
        "disable_language_model": args.disable_language_model,
    }))

    output_dir = Path(args.output_dir) if args.output_dir else Path(__file__).with_name("outputs")
    output_dir.mkdir(parents=True, exist_ok=True)

    log = sim.play()
    transcript = _build_transcript(log, config)
    measurements = []
    if not args.disable_language_model and config.get("measurements"):
        measurements = _extract_measurements(
            config,
            transcript,
            model_name=model_name,
            service_name=args.service_name,
            disable_remote_inference=args.disable_remote_inference,
        )

    json_path = output_dir / "simulation_log.json"
    html_path = output_dir / "simulation_results.html"
    transcript_path = output_dir / "transcript.txt"
    summary_path = output_dir / "pilot_summary.json"

    json_path.write_text(log.to_json() + "\\n", encoding="utf-8")
    html_path.write_text(log.to_html(title=f"OneHeart Pilot: {config['study_id']}"), encoding="utf-8")
    transcript_path.write_text(transcript + "\\n", encoding="utf-8")
    summary = {
        "study_id": config["study_id"],
        "selected_condition": config["selected_condition"],
        "model_name": model_name,
        "service_name": args.service_name,
        "output_dir": str(output_dir),
        "log_json": str(json_path),
        "log_html": str(html_path),
        "transcript": str(transcript_path),
        "measurements": measurements,
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "summary_path": str(summary_path), "measurement_count": len(measurements)}, indent=2))


if __name__ == "__main__":
    main()
"""


def generate_pilot(project: Project, study: dict, output_dir: Path, selector: str, environment: dict) -> dict:
    if environment["status"] != "ok":
        raise EnvironmentError(
            "Generated Concordia runners require an EDSL-compatible Concordia environment, but the current environment is not ready.",
            {
                "environment_status": environment["status"],
                "failed_checks": [check["name"] for check in environment["checks"] if check["status"] != "ok"],
            },
            "Run `oneheart doctor` and install or activate the required Concordia environment before rerunning codegen.",
        )

    generation_id = f"gen_{utc_now().replace(':', '').replace('-', '')}_{study['id']}"
    generated_root = project.generated_dir / generation_id
    generated_root.mkdir(parents=True, exist_ok=False)
    output_dir.mkdir(parents=True, exist_ok=True)

    selected = _selected_condition(study, selector)
    resolved_agents = _resolved_agent_payload(study, selected)
    resolved_premise = _resolved_premise(study, selected)
    config = {
        "study_id": study["id"],
        "title": study["title"],
        "description": study["description"],
        "interaction": study["interaction"],
        "resolved_premise": resolved_premise,
        "resolved_agents": resolved_agents,
        "measurements": study["measurements"],
        "selected_condition": selected,
        "model_defaults": {"default_model": project.load_project_meta()["default_model"]},
    }
    config_text = json.dumps(config, indent=2) + "\n"
    script_text = _script_template()

    readme_text = f"""# OneHeart Pilot Job

Study: `{study['id']}`

This directory contains generated pilot artifacts. The runner expects an EDSL-compatible
Concordia environment with importable `concordia` and `edsl` packages.

The original social-simulation skill expected the Expected Parrot Concordia fork:

```bash
git clone git@github.com:expectedparrot/concordia.git
cd concordia
pip install -e ".[edsl]"
```

If Concordia is not installed as a package but you have a local checkout, you can point the
runner at it with `--concordia-src /path/to/concordia`.

Run:

```bash
python run_pilot.py

# or, if Concordia only exists as a source checkout
python run_pilot.py --concordia-src /path/to/concordia
```
"""

    prompts_text = _render_prompts_markdown(study, selected, resolved_agents, resolved_premise)

    files = {
        "concordia_config.json": config_text,
        "run_pilot.py": script_text,
        "README.md": readme_text,
        "prompts.md": prompts_text,
    }
    for name, text in files.items():
        (generated_root / name).write_text(text, encoding="utf-8")
        (output_dir / name).write_text(text, encoding="utf-8")
    sentinel = output_dir / "prompts.acknowledged"
    if sentinel.exists():
        sentinel.unlink()

    manifest = {
        "generation_id": generation_id,
        "study_id": study["id"],
        "command": f"oneheart codegen pilot {study['id']} --selector {selector} --output-dir {output_dir}",
        "created_at": utc_now(),
        "inputs": {
            "study_hash": sha256_text(json.dumps(study, sort_keys=True)),
            "condition_count": study.get("derived", {}).get("condition_count", 1),
            "environment_status": environment["status"],
        },
        "files": [{"path": name, "sha256": sha256_text(text)} for name, text in files.items()],
        "copied_to": str(output_dir.relative_to(project.root)),
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    (generated_root / "manifest.json").write_text(manifest_text, encoding="utf-8")
    (output_dir / "manifest.json").write_text(manifest_text, encoding="utf-8")
    return {
        "generation_id": generation_id,
        "generated_root": str(generated_root),
        "output_dir": str(output_dir),
        "run_command": f"python {output_dir / 'run_pilot.py'}",
        "selected_condition": selected,
    }


def export_outcomes(project: Project, output_path: Path) -> dict:
    rows = []
    for run_dir in sorted(project.runs_dir.glob("*")):
        meta_file = run_dir / "meta.json"
        if not meta_file.exists():
            continue
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        row = {
            "run_id": meta["id"],
            "study_id": meta["study_id"],
            "run_type": meta["run_type"],
            "model": meta.get("model"),
            "seed": meta.get("seed"),
            "generated_artifact_id": meta.get("generated_artifact_id"),
        }
        for idx, value in enumerate(meta.get("output_paths", []), start=1):
            row[f"output_{idx}"] = value
        rows.append(row)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = sorted({key for row in rows for key in row.keys()}) if rows else ["run_id", "study_id", "run_type"]
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return {"path": str(output_path), "rows": len(rows)}
