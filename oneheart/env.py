from __future__ import annotations

import importlib.util
import importlib.metadata
import platform
import sys


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def check_environment() -> dict:
    python_ok = sys.version_info >= (3, 12)
    concordia_ok = _module_available("concordia")
    edsl_ok = _module_available("edsl")
    status = "ok"
    if not concordia_ok or not edsl_ok:
        status = "missing"
    if not python_ok:
        status = "incompatible"
    checks = [
        {"name": "python_version", "status": "ok" if python_ok else "incompatible"},
        {"name": "concordia_import", "status": "ok" if concordia_ok else "missing"},
        {"name": "edsl_integration", "status": "ok" if edsl_ok else "missing"},
    ]
    install_commands = [
        "python -m pip install 'oneheart[runtime] @ git+https://github.com/expectedparrot/oneheart.git'",
    ]
    return {
        "status": status,
        "python_version": platform.python_version(),
        "expected_runtime": "Expected Parrot Concordia fork with EDSL extras",
        "concordia": {
            "importable": concordia_ok,
            "version": _version("gdm-concordia"),
            "fork": "unknown" if not concordia_ok else "unverified",
        },
        "checks": checks,
        "versions": {name: _version(name) for name in ("oneheart", "edsl", "gdm-concordia", "typer")},
        "install_commands": install_commands,
        "install_hint": "Use Python 3.12+ and install OneHeart with the runtime extra.",
    }
