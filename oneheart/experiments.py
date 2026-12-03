"""Generate and execute finite experiment grids with explicit paid execution."""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import product
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from filelock import FileLock

from .codegen import generate_pilot
from .errors import GenerationError, RunError, UserError
from .project import Project, utc_now
from .runtime import atomic_json, digest, fingerprint, load_checkpoint, read_json


def generate_experiment(project: Project, study: dict, output_dir: Path,
                        repetitions: int, environment: dict, max_runs: int = 256) -> dict:
    treatments = study.get('treatments', [])
    if repetitions < 1 or max_runs < 1:
        raise UserError('Repetitions and max-runs must be positive.')
    count = repetitions
    for treatment in treatments:
        count *= len(treatment['levels'])
    if count > max_runs:
        raise UserError('Experiment exceeds the generation limit.', {'runs': count},
                        'Review the grid and increase --max-runs deliberately.')
    if environment['status'] != 'ok':
        raise GenerationError('Concordia environment is not ready.', environment,
                              'Run oneheart doctor, or generate offline with --no-check-env.')
    directory = output_dir.resolve()
    if directory.exists() and any(directory.iterdir()):
        raise GenerationError('Experiment output directory must be empty.', {'path': str(directory)})
    directory.mkdir(parents=True, exist_ok=True)
    experiment_id = f'exp_{uuid4().hex}'
    manifest = {'schema_version': 1, 'experiment_id': experiment_id,
                'study_id': study['id'], 'created_at': utc_now(),
                'repetitions': repetitions, 'condition_count': count // repetitions,
                'independence': 'unverified; repetition IDs do not bypass model caches', 'runs': []}
    for cell, levels in enumerate(product(*(t['levels'] for t in treatments)), 1):
        condition = dict(zip((t['id'] for t in treatments), levels))
        for repetition in range(1, repetitions + 1):
            short_id = f'c{cell:03d}_r{repetition:03d}'
            run_id = f'{experiment_id}_{short_id}'
            job = directory / short_id
            generated = generate_pilot(project, study, job, 'explicit', environment,
                                       condition=condition, run_id=run_id, repetition=repetition)
            manifest['runs'].append({
                'id': run_id, 'job_dir': short_id, 'condition': condition,
                'repetition': repetition, 'generation_id': generated['generation_id'],
                'files': {name: digest((job / name).read_bytes()) for name in
                          ('run_pilot.py', 'concordia_config.json', 'prompts.md')},
            })
    snapshot = project.generated_dir / experiment_id
    snapshot.mkdir()
    atomic_json(snapshot / 'study.json', study)
    atomic_json(snapshot / 'experiment.json', manifest)
    atomic_json(directory / 'experiment.json', manifest)
    return {'experiment_id': experiment_id, 'manifest': str(directory / 'experiment.json'),
            'conditions': manifest['condition_count'], 'repetitions': repetitions, 'runs': count}


def _load_manifest(project: Project, path: Path) -> dict:
    manifest = read_json(path)
    experiment_id = manifest.get('experiment_id', '')
    if not experiment_id.startswith('exp_') or not experiment_id[4:].isalnum():
        raise RunError('Invalid experiment ID.')
    snapshot = project.generated_dir / experiment_id / 'experiment.json'
    if not snapshot.is_file() or read_json(snapshot) != manifest:
        raise RunError('Experiment manifest differs from its saved generation.', {'path': str(path)})
    for run in manifest['runs']:
        job = path.parent / run['job_dir']
        for name, checksum in run['files'].items():
            artifact = job / name
            if not artifact.is_file() or digest(artifact.read_bytes()) != checksum:
                raise RunError('Generated experiment artifact is missing or changed.',
                               {'path': str(artifact)}, 'Regenerate changed experiments into a new directory.')
    return manifest


def _settings(config: dict, options: dict) -> dict:
    return {
        'model': options.get('model') or config['model_defaults']['default_model'],
        'service_name': options.get('service_name'),
        'disable_remote_inference': options.get('disable_remote_inference', False),
        'disable_language_model': options.get('disable_language_model', False),
        'concordia_src': str(Path(options['concordia_src']).resolve()) if options.get('concordia_src') else None,
    }


def _run_status(root: Path, run: dict, options: dict) -> dict:
    job = root / run['job_dir']
    config = read_json(job / 'concordia_config.json')
    output = job / ('smoke_outputs' if options.get('disable_language_model') else 'outputs')
    state = load_checkpoint(output, fingerprint(config, _settings(config, options)))
    status = 'pending' if state is None else state['status']
    attempts = list((job / 'attempts').glob('*/result.json'))
    latest = read_json(max(attempts, key=lambda p: p.stat().st_mtime_ns)) if attempts else {}
    if state is None and latest.get('status') == 'failed':
        status = 'failed'
    # An interrupted process may leave a running checkpoint; execution can resume it.
    return {'id': run['id'], 'status': status, 'stage': state['stage'] if state else None,
            'condition': run['condition'], 'repetition': run['repetition'],
            'summary_path': str(output / 'pilot_summary.json'),
            'attempt_path': latest.get('attempt_path')}


def _launch(root: Path, run: dict, options: dict) -> dict:
    job = root / run['job_dir']
    attempt_dir = job / 'attempts' / uuid4().hex
    attempt_dir.mkdir(parents=True)
    command = [sys.executable, str(job / 'run_pilot.py'), '--confirm-prompts',
               '--output-dir', str(job / ('smoke_outputs' if options.get('disable_language_model') else 'outputs'))]
    for key in ('model', 'service_name', 'concordia_src'):
        if options.get(key):
            command.extend(['--' + key.replace('_', '-'), str(options[key])])
    for key in ('disable_remote_inference', 'disable_language_model', 'retry_failed_measurements'):
        if options.get(key):
            command.append('--' + key.replace('_', '-'))
    try:
        with (attempt_dir / 'stdout.log').open('w') as out, (attempt_dir / 'stderr.log').open('w') as err:
            result = subprocess.run(command, stdout=out, stderr=err, check=False)
        row = _run_status(root, run, options)
        if result.returncode or row['status'] not in {'complete', 'dry_run'}:
            row.update(status='failed', returncode=result.returncode)
    except Exception as exc:
        row = {'id': run['id'], 'status': 'failed', 'error': str(exc),
               'condition': run['condition'], 'repetition': run['repetition']}
    row['attempt_path'] = str(attempt_dir)
    atomic_json(attempt_dir / 'result.json', row)
    return row


def run_experiment(project: Project, path: Path, *, execute: bool = False,
                   confirm_prompts: bool = False, workers: int = 1, **options) -> dict:
    path = path.resolve()
    if not 1 <= workers <= 32:
        raise UserError('Workers must be between 1 and 32.')
    manifest = _load_manifest(project, path)
    if execute and not confirm_prompts:
        raise UserError('Review all generated prompts before execution.', {},
                        'After review and cost authorization, pass --execute --confirm-prompts.')
    with FileLock(str(path.parent / '.experiment.lock'), timeout=0):
        rows = {r['id']: _run_status(path.parent, r, options) for r in manifest['runs']}

        def report() -> dict:
            counts = {name: 0 for name in ('complete', 'dry_run', 'failed', 'running', 'pending')}
            for row in rows.values():
                counts[row['status']] += 1
            return {'experiment_id': manifest['experiment_id'], 'executed': execute,
                    'counts': counts, 'runs': list(rows.values()),
                    'complete': counts['complete'] == len(rows),
                    'independence': manifest['independence']}

        if not execute:
            return report()
        pending = iter(r for r in manifest['runs'] if rows[r['id']]['status'] not in {'complete', 'dry_run'})
        stopped = False

        def persist() -> None:
            atomic_json(path.parent / 'experiment_status.json', report())
            if options.get('disable_language_model'):
                return  # Smoke runs never replace actual experimental observations.
            for run in manifest['runs']:
                row = rows[run['id']]
                config = read_json(path.parent / run['job_dir'] / 'concordia_config.json')
                summary = path.parent / run['job_dir'] / 'outputs' / 'pilot_summary.json'
                metadata = {
                    'id': run['id'], 'study_id': manifest['study_id'], 'run_type': 'experiment',
                    'generated_artifact_id': run['generation_id'], 'experiment_id': manifest['experiment_id'],
                    'status': row['status'], 'repetition': run['repetition'],
                    'selected_condition': run['condition'], 'model': _settings(config, options)['model'],
                    'seed': None, 'output_paths': [str(summary)] if summary.exists() else [],
                    'summary_path': str(summary) if summary.exists() else None,
                }
                # The parent is the single writer of project run records.
                atomic_json(project.runs_dir / run['id'] / 'meta.json', metadata)

        persist()
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {}

            def schedule() -> None:
                while not stopped and len(futures) < workers:
                    run = next(pending, None)
                    if run is None:
                        break
                    rows[run['id']]['status'] = 'running'
                    futures[executor.submit(_launch, path.parent, run, options)] = run

            schedule()
            persist()
            while futures:
                done, _ = wait(futures, return_when=FIRST_COMPLETED)
                for future in done:
                    run = futures.pop(future)
                    row = future.result()
                    rows[run['id']] = row
                    if row['status'] == 'failed':
                        stopped = True
                persist()
                schedule()
                persist()
        return report()
