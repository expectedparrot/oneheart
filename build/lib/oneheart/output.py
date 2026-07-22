from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import typer

from .errors import OneHeartError


def should_emit_json(human_flag: bool) -> bool:
    if human_flag:
        return False
    return os.getenv("ONEHEART_HUMAN_OUTPUT", "").lower() != "true"


def make_payload(
    command: str,
    status: str,
    project_root: Path | None,
    data: dict | None = None,
    artifacts: dict | None = None,
    warnings: list | None = None,
    errors: list | None = None,
    next_steps: list | None = None,
) -> dict[str, Any]:
    return {
        "command": command,
        "status": status,
        "project_root": str(project_root) if project_root else None,
        "data": data or {},
        "artifacts": artifacts or {},
        "warnings": warnings or [],
        "errors": errors or [],
        "next_steps": next_steps or [],
    }


def emit_json(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, indent=2, sort_keys=False))


def finish(
    command: str,
    project_root: Path | None,
    data: dict | None = None,
    artifacts: dict | None = None,
    warnings: list | None = None,
    next_steps: list | None = None,
    human: bool = False,
) -> None:
    if should_emit_json(human):
        emit_json(make_payload(command, "ok", project_root, data, artifacts, warnings, [], next_steps))
        return
    typer.echo(f"ok: {command}")
    if project_root:
        typer.echo(f"project: {project_root}")
    if data:
        for key, value in data.items():
            if isinstance(value, (str, int, float, bool)) or value is None:
                typer.echo(f"{key}: {value}")


def fail(command: str, project_root: Path | None, error: Exception, human: bool = False) -> None:
    if isinstance(error, OneHeartError):
        err = {
            "code": error.code,
            "message": error.message,
            "context": error.context,
            "hint": error.hint,
        }
        exit_code = error.exit_code
    else:
        err = {
            "code": "INTERNAL_ERROR",
            "message": str(error),
            "context": {},
            "hint": "Retry with `--human` for a concise diagnostic.",
        }
        exit_code = 1
    if should_emit_json(human):
        emit_json(make_payload(command, "error", project_root, errors=[err]))
    else:
        typer.echo(f"{err['code']}: {err['message']}", err=True)
        if err["hint"]:
            typer.echo(f"Hint: {err['hint']}", err=True)
    raise typer.Exit(exit_code)
