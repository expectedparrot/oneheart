from __future__ import annotations

import importlib.util
import platform
import sys


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def check_environment() -> dict:
    python_ok = sys.version_info >= (3, 11)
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
        "git clone git@github.com:expectedparrot/concordia.git",
        "cd concordia",
        "pip install -e \".[edsl]\"",
    ]
    return {
        "status": status,
        "python_version": platform.python_version(),
        "expected_runtime": "Expected Parrot Concordia fork with EDSL extras",
        "concordia": {
            "importable": concordia_ok,
            "version": "unknown",
            "fork": "unknown" if not concordia_ok else "unverified",
        },
        "checks": checks,
        "install_commands": install_commands,
        "install_hint": "Install Concordia from the Expected Parrot fork with `pip install -e \".[edsl]\"`.",
    }
