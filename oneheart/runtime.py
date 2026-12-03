"""Durable stages shared by generated pilots and experiment runners."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import tempfile
import traceback
from uuid import uuid4

from filelock import FileLock

from .errors import RunError
from .project import utc_now


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_json(path: Path, value: dict) -> None:
    atomic_text(path, json.dumps(value, indent=2, allow_nan=False) + '\n')


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def fingerprint(config: dict, settings: dict) -> str:
    return digest(json.dumps([config, settings], sort_keys=True).encode())


def load_checkpoint(directory: Path, expected_fingerprint: str | None = None) -> dict | None:
    path = directory / 'checkpoint.json'
    if not path.exists():
        return None
    state = read_json(path)
    if expected_fingerprint is not None and state['fingerprint'] != expected_fingerprint:
        raise RunError('Saved run has different configuration or model settings.',
                       {'path': str(path)}, 'Use a new output directory for changed runs.')
    for name, checksum in state.get('artifacts', {}).items():
        artifact = directory / name
        if not artifact.is_file() or digest(artifact.read_bytes()) != checksum:
            raise RunError('Saved run artifact is missing or changed.',
                           {'path': str(artifact)}, 'Recover the original artifact before resuming.')
    return state


def measurement_value(spec: dict, value):
    """Validate extraction types; missing values never become zero or False."""
    kind = spec['response_type']
    if value is None:
        raise ValueError(f"Missing measurement: {spec['id']}")
    if kind == 'numeric':
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError(f"Invalid numeric measurement: {spec['id']}")
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f"Non-finite measurement: {spec['id']}")
    elif kind == 'boolean':
        if isinstance(value, str) and value.strip().lower() in {'true', 'false'}:
            value = value.strip().lower() == 'true'
        if not isinstance(value, bool):
            raise ValueError(f"Invalid boolean measurement: {spec['id']}")
    elif kind in {'text', 'categorical', 'ordinal'}:
        if not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"Invalid text measurement: {spec['id']}")
        value = str(value)
        if not value.strip():
            raise ValueError(f"Empty measurement: {spec['id']}")
        if spec.get('options') and value not in spec['options']:
            raise ValueError(f"Unknown measurement option: {spec['id']}")
    else:
        raise ValueError(f'Unsupported response type: {kind}')
    return value


def package_versions() -> dict:
    versions = {}
    for name in ('oneheart', 'gdm-concordia', 'edsl'):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def execute_run(config: dict, settings: dict, directory: Path, *, simulate, render,
                measure, runner_hash: str, retry_failed_measurements: bool = False) -> dict:
    """Resume stages under an OS-backed lock. Callbacks may invoke paid inference."""
    directory.mkdir(parents=True, exist_ok=True)
    with FileLock(str(directory / '.run.lock'), timeout=0):
        run_fingerprint = fingerprint(config, settings)
        state = load_checkpoint(directory, run_fingerprint)
        if state is None:
            # Do not overwrite outputs from an old runner that has no checkpoint.
            if any(directory.glob('simulation_*')) or (directory / 'pilot_summary.json').exists():
                raise RunError('Uncheckpointed outputs already exist.', {'path': str(directory)},
                               'Keep those outputs and choose a new directory.')
            state = {'schema_version': 1, 'fingerprint': run_fingerprint,
                     'status': 'pending', 'stage': 'simulation', 'artifacts': {},
                     'measurements': [], 'raw_measurements': {}, 'attempts': [], 'settings': settings}
        if state['status'] in {'complete', 'dry_run'}:
            return read_json(directory / 'pilot_summary.json')
        attempt = {'id': uuid4().hex, 'started_at': utc_now(),
                   'runner_sha256': runner_hash, 'runtime_sha256': digest(Path(__file__).read_bytes()),
                   'versions': package_versions(), 'retry_failed_measurements': retry_failed_measurements}
        state['attempts'].append(attempt)
        state['status'] = 'running'
        atomic_json(directory / 'checkpoint.json', state)

        def save(name: str, text: str) -> None:
            atomic_text(directory / name, text)
            state['artifacts'][name] = digest((directory / name).read_bytes())
            atomic_json(directory / 'checkpoint.json', state)

        def stage(name: str) -> None:
            state['stage'] = name
            atomic_json(directory / 'checkpoint.json', state)

        try:
            if 'simulation_log.json' not in state['artifacts']:
                stage('simulation')
                log = simulate()
                save('simulation_log.json', log.to_json() + '\n')
            if not {'transcript.txt', 'simulation_results.html'} <= state['artifacts'].keys():
                stage('transcript')
                transcript, html = render((directory / 'simulation_log.json').read_text())
                save('transcript.txt', transcript + '\n')
                save('simulation_results.html', html)
            transcript = (directory / 'transcript.txt').read_text()
            if not settings['disable_language_model']:
                for spec in config.get('measurements', []):
                    if any(item['id'] == spec['id'] for item in state['measurements']):
                        continue
                    stage(f"measurement:{spec['id']}")
                    raw_values = state.setdefault('raw_measurements', {})
                    if spec['id'] not in raw_values or retry_failed_measurements:
                        raw = measure(spec, transcript)
                        try:
                            json.dumps(raw, allow_nan=False)
                        except (TypeError, ValueError):
                            raw = {'invalid_response_repr': repr(raw)}
                        # Keep the paid response even if type validation fails.
                        raw_values[spec['id']] = raw
                        attempt.setdefault('extractions', {})[spec['id']] = raw
                        atomic_json(directory / 'checkpoint.json', state)
                    value = measurement_value(spec, raw_values[spec['id']])
                    raw = raw_values[spec['id']]
                    state['measurements'].append({**spec, 'value': value, 'raw_value': raw})
                    atomic_json(directory / 'checkpoint.json', state)
            stage('summary')
            status = 'dry_run' if settings['disable_language_model'] else 'complete'
            summary = {
                'schema_version': 1, 'study_id': config['study_id'],
                'run_id': config.get('run_id'), 'repetition': config.get('repetition'),
                'selected_condition': config['selected_condition'],
                'fingerprint': run_fingerprint, 'status': status,
                'model_name': settings['model'], 'service_name': settings['service_name'],
                'independence': 'unverified; inspect backend seed and cache behavior',
                'output_dir': str(directory.resolve()),
                'log_json': str((directory / 'simulation_log.json').resolve()),
                'log_html': str((directory / 'simulation_results.html').resolve()),
                'transcript': str((directory / 'transcript.txt').resolve()),
                'measurements': state['measurements'], 'attempts': state['attempts'],
            }
            attempt['finished_at'] = utc_now()
            attempt['status'] = status
            save('pilot_summary.json', json.dumps(summary, indent=2, allow_nan=False) + '\n')
            state['status'] = status
            state['stage'] = 'done'
            atomic_json(directory / 'checkpoint.json', state)
            return summary
        except Exception as exc:
            attempt.update(finished_at=utc_now(), status='failed', stage=state['stage'],
                           error_type=type(exc).__name__, error=str(exc), traceback=traceback.format_exc())
            state['status'] = 'failed'
            atomic_json(directory / 'checkpoint.json', state)
            raise
