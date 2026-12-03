from __future__ import annotations

import ast
import csv
import json
import os
from pathlib import Path

from typer.testing import CliRunner

from oneheart import cli as cli_module
from oneheart.cli import app

runner = CliRunner()


def invoke(args: list[str], cwd: Path, exit_code: int = 0) -> dict:
    previous = Path.cwd()
    os.chdir(cwd)
    try:
        result = runner.invoke(app, args)
    finally:
        os.chdir(previous)
    assert result.exit_code == exit_code, result.output
    return json.loads(result.output)


def build_study(tmp_path: Path) -> Path:
    invoke(["init", "studyproj", "--title", "Study Project"], tmp_path)
    project = tmp_path / "studyproj"
    invoke(["study", "create", "hiring_negotiation", "--title", "Hiring Negotiation", "--description", "Candidate and manager negotiate."], project)
    invoke(["study", "set-interaction", "hiring_negotiation", "--premise", "Final round negotiation.", "--protocol", "ordered_dialogue", "--max-turns", "12", "--game-master", "dialogic"], project)
    invoke(["agent", "add", "hiring_negotiation", "candidate", "--name", "Jordan", "--role", "candidate", "--goal", "Get the best salary possible.", "--prefab", "basic"], project)
    invoke(["agent", "add", "hiring_negotiation", "manager", "--name", "Riley", "--role", "manager", "--goal", "Close the candidate within budget.", "--prefab", "basic"], project)
    invoke(["treatment", "add", "hiring_negotiation", "competing_offer", "--scope", "agent", "--target", "candidate", "--type", "binary", "--levels", "true,false", "--private"], project)
    invoke(["measurement", "add", "hiring_negotiation", "accepted_salary", "--kind", "outcome", "--response-type", "numeric", "--agent", "game_master", "--prompt", "What salary was accepted?"], project)
    return project


def test_agent_start_without_project() -> None:
    payload = invoke(["agent-start"], Path.cwd())
    assert payload["status"] == "ok"
    assert payload["data"]["state"]["phase"] == "no-project"
    assert payload["data"]["primary_doc"] == "workflow"
    assert "study-definition and code-generation CLI" in payload["data"]["what_this_is"]
    assert "overview" in payload["data"]["learn_more"]["recommended_docs"]


def test_doctor_reports_missing_runtime() -> None:
    payload = invoke(["doctor"], Path.cwd())
    assert payload["status"] == "ok"
    assert payload["data"]["environment"]["status"] in {"missing", "incompatible", "ok"}


def test_status_and_validate_happy_path(tmp_path: Path) -> None:
    project = build_study(tmp_path)
    status = invoke(["status"], project)
    assert status["data"]["counts"]["studies"] == 1
    report = invoke(["validate", "hiring_negotiation"], project)
    assert report["data"]["valid"] is True


def test_docs_list_and_show(tmp_path: Path) -> None:
    build_study(tmp_path)
    project = tmp_path / "studyproj"
    listed = invoke(["docs", "list"], project)
    topics = {topic["topic"] for topic in listed["data"]["topics"]}
    assert {"overview", "workflow", "codegen", "environment", "study-design", "agent-guide", "experiments"}.issubset(topics)
    shown = invoke(["docs", "show", "workflow"], project)
    assert "workflow" in shown["data"]["topic"]


def test_codegen_pilot_writes_files(tmp_path: Path, monkeypatch) -> None:
    project = build_study(tmp_path)
    monkeypatch.setattr(cli_module, "check_environment", lambda: {
        "status": "ok",
        "python_version": "3.11.0",
        "concordia": {"importable": True, "version": "unknown", "fork": "unverified"},
        "checks": [
            {"name": "python_version", "status": "ok"},
            {"name": "concordia_import", "status": "ok"},
            {"name": "edsl_integration", "status": "ok"},
        ],
    })
    payload = invoke(["codegen", "pilot", "hiring_negotiation"], project)
    assert payload["status"] == "ok"
    job_dir = Path(payload["artifacts"]["job_dir"])
    assert (job_dir / "run_pilot.py").exists()
    assert (job_dir / "concordia_config.json").exists()
    assert (job_dir / "manifest.json").exists()
    script = (job_dir / "run_pilot.py").read_text(encoding="utf-8")
    ast.parse(script)
    assert "from concordia.prefabs.simulation import generic as simulation" in script
    assert "EdslLanguageModel" in script
    assert "sim.play()" in script
    assert "--concordia-src" in script
    manifest = json.loads((job_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["inputs"]["environment_status"] == "ok"
    config = json.loads((job_dir / "concordia_config.json").read_text(encoding="utf-8"))
    assert config["resolved_agents"][0]["resolved_goal"]
    assert config["resolved_premise"]


def test_codegen_pilot_fails_when_environment_missing(tmp_path: Path, monkeypatch) -> None:
    project = build_study(tmp_path)
    monkeypatch.setattr(cli_module, "check_environment", lambda: {
        "status": "missing",
        "python_version": "3.11.0",
        "concordia": {"importable": False, "version": "unknown", "fork": "unknown"},
        "checks": [
            {"name": "python_version", "status": "ok"},
            {"name": "concordia_import", "status": "missing"},
            {"name": "edsl_integration", "status": "missing"},
        ],
    })
    payload = invoke(["codegen", "pilot", "hiring_negotiation"], project, exit_code=2)
    assert payload["errors"][0]["code"] == "ENVIRONMENT_INVALID"


def test_run_record_and_export(tmp_path: Path, monkeypatch) -> None:
    project = build_study(tmp_path)
    monkeypatch.setattr(cli_module, "check_environment", lambda: {
        "status": "ok",
        "python_version": "3.11.0",
        "concordia": {"importable": True, "version": "unknown", "fork": "unverified"},
        "checks": [
            {"name": "python_version", "status": "ok"},
            {"name": "concordia_import", "status": "ok"},
            {"name": "edsl_integration", "status": "ok"},
        ],
    })
    generated = invoke(["codegen", "pilot", "hiring_negotiation"], project)["data"]["generation_id"]
    (project / "outputs").mkdir()
    (project / "outputs/pilot_summary.json").write_text(json.dumps({
        "study_id": "hiring_negotiation", "status": "complete", "selected_condition": {"competing_offer": "true"},
        "measurements": [{"id": "accepted_salary", "response_type": "numeric", "value": 85000}],
    }))
    recorded = invoke(["run", "record", "hiring_negotiation", "--type", "pilot", "--generated", generated, "--outputs", "outputs/pilot_summary.json", "--seed", "42", "--model", "gpt-5.4"], project)
    assert recorded["data"]["run_id"].startswith("pilot_")
    exported = invoke(["export", "outcomes"], project)
    csv_path = Path(exported["data"]["path"])
    assert csv_path.exists()
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert len(rows) == 1
    assert rows[0]["study_id"] == "hiring_negotiation"

    assert rows[0]["measurement_id"] == "accepted_salary"
    assert float(rows[0]["value"]) == 85000
    assert rows[0]["condition.competing_offer"] == "true"
