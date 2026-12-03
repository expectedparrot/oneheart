from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from .errors import InvalidProject, NotFound, ProjectNotFound, RunError, UserError

DATA_DIR = ".oneheart"
SUBDIRS = ["studies", "generated", "runs", "analyses", "exports", "docs/overrides"]


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(value: str) -> str:
    safe = []
    for ch in value:
        if ch.isalnum() or ch == "_":
            safe.append(ch.lower())
        elif ch in {"-", " "}:
            safe.append("_")
    slug = "".join(safe).strip("_")
    if not slug or not (slug[0].isalpha() or slug[0] == "_"):
        raise UserError(
            "IDs must start with a letter or underscore and use only letters, digits, underscores, spaces, or hyphens.",
            {"value": value},
            "Use ids like `hiring_negotiation` or `candidate`.",
        )
    return slug


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class Project:
    def __init__(self, root: Path):
        self.root = root.resolve()

    @property
    def data_dir(self) -> Path:
        return self.root / DATA_DIR

    @property
    def project_file(self) -> Path:
        return self.data_dir / "project.json"

    @property
    def studies_dir(self) -> Path:
        return self.data_dir / "studies"

    @property
    def generated_dir(self) -> Path:
        return self.data_dir / "generated"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    def study_path(self, study_id: str) -> Path:
        return self.studies_dir / f"{study_id}.json"

    def load_project_meta(self) -> dict:
        return json.loads(self.project_file.read_text(encoding="utf-8"))

    def save_project_meta(self, payload: dict) -> None:
        self.project_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def load_default_study(self) -> str | None:
        return self.load_project_meta().get("default_study")

    def set_default_study(self, study_id: str) -> None:
        meta = self.load_project_meta()
        meta["default_study"] = study_id
        self.save_project_meta(meta)

    def study_ids(self) -> list[str]:
        return sorted(path.stem for path in self.studies_dir.glob("*.json"))

    def load_study(self, study_id: str) -> dict:
        path = self.study_path(study_id)
        if not path.exists():
            raise NotFound(
                f"Study '{study_id}' does not exist.",
                {"study": study_id},
                "Run `oneheart study list` to see available studies.",
            )
        return json.loads(path.read_text(encoding="utf-8"))

    def save_study(self, study: dict) -> None:
        self.study_path(study["id"]).write_text(json.dumps(study, indent=2) + "\n", encoding="utf-8")


def find_project(start: Path | None = None, override: Path | None = None, require: bool = True) -> Project | None:
    if override is not None:
        root = override.resolve()
        data_dir = root / DATA_DIR
        if not data_dir.exists():
            if require:
                raise ProjectNotFound(
                    f"No .oneheart directory found at {root}.",
                    {"path": str(root)},
                    "Run `oneheart init <project_name>` first.",
                )
            return None
        if not (data_dir / "project.json").exists():
            raise InvalidProject(
                f"Missing .oneheart/project.json under {root}.",
                {"path": str(root)},
                "Recreate the project or repair the metadata file.",
            )
        return Project(root)

    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        if (candidate / DATA_DIR / "project.json").exists():
            return Project(candidate)
    if require:
        raise ProjectNotFound(
            "No OneHeart project found.",
            {"cwd": str(current)},
            "Run `oneheart init <project_name>` or cd into an existing project.",
        )
    return None


def create_project(path: Path, title: str | None = None) -> Project:
    root = path.resolve()
    data_dir = root / DATA_DIR
    if data_dir.exists():
        raise UserError(
            f"OneHeart project already exists at {data_dir}.",
            {"path": str(data_dir)},
            "Choose a new directory or reuse the existing project.",
        )
    root.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir()
    for subdir in SUBDIRS:
        (data_dir / subdir).mkdir(parents=True, exist_ok=True)
    project = Project(root)
    project.save_project_meta(
        {
            "id": slugify(root.name),
            "title": title or root.name,
            "schema_version": 1,
            "created_at": utc_now(),
            "default_model": "gpt-5.4",
            "default_output_dir": "oneheart_jobs",
            "default_study": None,
        }
    )
    return project


def empty_study(study_id: str, title: str, description: str) -> dict:
    return {
        "id": study_id,
        "title": title,
        "description": description,
        "status": "draft",
        "interaction": {
            "premise": "",
            "protocol": None,
            "max_turns": None,
            "game_master": None,
        },
        "agents": [],
        "treatments": [],
        "measurements": [],
        "derived": {
            "condition_count": 1,
            "validation_state": "incomplete",
        },
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }


def update_derived(study: dict) -> dict:
    count = 1
    for treatment in study["treatments"]:
        count *= max(len(treatment.get("levels", [])), 1)
    study["derived"]["condition_count"] = count
    study["updated_at"] = utc_now()
    return study


def record_run(project: Project, payload: dict) -> Path:
    from .runtime import atomic_json, read_json
    from .outcomes import validate_summary

    run_id = slugify(payload["id"])
    run_dir = project.runs_dir / run_id
    if run_dir.exists():
        raise RunError(f"Run '{run_id}' already exists.", {"run": run_id},
                       "Use a different id or omit --id.")
    generated = Path(payload["generated_artifact_id"])
    source = project.generated_dir / generated
    if not source.is_dir():
        source = generated if generated.is_absolute() else project.root / generated
    manifest_path = source / 'manifest.json'
    if not manifest_path.is_file() or read_json(manifest_path).get('study_id') != payload['study_id']:
        raise RunError('Generated artifact does not match the recorded study.', {'generated': str(generated)})
    paths = [Path(value) if Path(value).is_absolute() else project.root / value
             for value in payload.get("output_paths", [])]
    if not paths or any(not path.is_file() for path in paths):
        raise RunError("Run outputs must exist before recording.",
                       {"paths": [str(path) for path in paths]})
    summary = None
    for path in paths:
        if path.suffix == '.json':
            candidate = read_json(path)
            if isinstance(candidate, dict) and 'measurements' in candidate:
                if summary is not None:
                    raise RunError('Record one simulation summary per run.')
                validate_summary(candidate, payload['study_id'])
                summary = candidate
    payload = {**payload, 'id': run_id, 'output_paths': [str(p.resolve()) for p in paths]}
    run_dir.mkdir(parents=True, exist_ok=False)
    if summary is not None:
        atomic_json(run_dir / 'summary.json', summary)
        payload.update(summary_path=str(run_dir / 'summary.json'),
                       status=summary.get('status', 'recorded'),
                       selected_condition=summary.get('selected_condition', {}),
                       repetition=summary.get('repetition'),
                       model=summary.get('model_name') or payload.get('model'))
    atomic_json(run_dir / 'meta.json', payload)
    return run_dir
