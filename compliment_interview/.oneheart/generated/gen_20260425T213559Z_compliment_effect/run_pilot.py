from __future__ import annotations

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
        "Prompts have not been confirmed. Review the resolved prompts before running:\n"
        f"  open {prompts_path}\n"
        "Then either rerun with --confirm-prompts, or create the sentinel:\n"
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
    return "\n".join(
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
            "You are extracting a study measurement from a Concordia simulation transcript.\n"
            f"Measurement id: {measurement['id']}\n"
            f"Measurement kind: {measurement['kind']}\n"
            f"Response type: {measurement['response_type']}\n"
            f"Target agent: {measurement['agent']}\n"
            f"Instruction: {measurement['prompt']}\n\n"
            "Return only the answer, with no explanation.\n\n"
            "Transcript:\n"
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

    json_path.write_text(log.to_json() + "\n", encoding="utf-8")
    html_path.write_text(log.to_html(title=f"OneHeart Pilot: {config['study_id']}"), encoding="utf-8")
    transcript_path.write_text(transcript + "\n", encoding="utf-8")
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
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "summary_path": str(summary_path), "measurement_count": len(measurements)}, indent=2))


if __name__ == "__main__":
    main()
