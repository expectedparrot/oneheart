from __future__ import annotations

import re
from pathlib import Path
from importlib import resources

DOCS: dict[str, dict[str, str]] = {
    "experiments": {"title": "Resumable Experiments", "summary": "Condition grids, repetitions, recovery, and measured outcomes.", "file": "experiments.md"},
    "overview": {"title": "Overview", "summary": "What oneheart is, when to use it, and what it does not do.", "file": "overview.md"},
    "getting-started": {"title": "Getting Started", "summary": "Initialize a project, define a study, and generate a first pilot.", "file": "getting-started.md"},
    "workflow": {"title": "Workflow", "summary": "How to move from project bootstrapping to pilot execution and review.", "file": "workflow.md"},
    "study-design": {"title": "Study Design", "summary": "How to think about agents, treatments, measurements, and protocols.", "file": "study-design.md"},
    "concordia-mapping": {"title": "Concordia Mapping", "summary": "How oneheart maps its study model onto Concordia prefabs and simulation config.", "file": "concordia-mapping.md"},
    "environment": {"title": "Environment", "summary": "How to install the Expected Parrot Concordia fork and verify the runtime.", "file": "environment.md"},
    "codegen": {"title": "Codegen", "summary": "What `codegen pilot` writes, how to run it, and what outputs to expect.", "file": "codegen.md"},
    "agent-guide": {"title": "Agent Guide", "summary": "How coding agents should use oneheart safely and effectively.", "file": "agent-guide.md"},
    "cli-reference": {"title": "CLI Reference", "summary": "Command reference for the current oneheart implementation.", "file": "cli-reference.md"},
}


def _repo_docs_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "docs"


def load_doc(topic: str) -> str:
    meta = DOCS[topic]
    repo_file = _repo_docs_dir() / meta["file"]
    if repo_file.exists():
        return repo_file.read_text(encoding="utf-8")
    base = resources.files("oneheart").joinpath("docs_content")
    return base.joinpath(meta["file"]).read_text(encoding="utf-8")


def search_docs(query: str) -> list[dict]:
    terms = re.findall(r"[A-Za-z0-9_-]+", query.lower())
    if not terms:
        return []
    matches = []
    for topic, meta in DOCS.items():
        text = load_doc(topic)
        haystack = f"{topic} {meta['title']} {meta['summary']} {text}".lower()
        score = sum(haystack.count(term) for term in terms)
        if score <= 0:
            continue
        snippet = ""
        for term in terms:
            idx = haystack.find(term)
            if idx >= 0:
                snippet = text[max(0, idx - 80): idx + 200].strip()
                break
        matches.append({**meta, "topic": topic, "score": score, "snippet": snippet})
    return sorted(matches, key=lambda item: item["score"], reverse=True)
