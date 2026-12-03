import ast
import csv
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from oneheart import experiments
from oneheart.errors import RunError, UserError
from oneheart.project import Project
from oneheart.runtime import atomic_json, execute_run, read_json
from test_cli import build_study, invoke


def generate(tmp_path, repetitions=2):
    project_root = build_study(tmp_path)
    result = invoke(['codegen', 'experiment', 'hiring_negotiation', '--repetitions', str(repetitions),
                     '--no-check-env'], project_root)
    return Project(project_root), Path(result['data']['manifest'])


def test_full_grid_and_repetitions(tmp_path):
    project, path = generate(tmp_path)
    manifest = read_json(path)
    assert manifest['condition_count'] == 2
    assert len(manifest['runs']) == 4
    assert len({r['id'] for r in manifest['runs']}) == 4
    assert {(r['condition']['competing_offer'], r['repetition']) for r in manifest['runs']} == {
        ('true', 1), ('true', 2), ('false', 1), ('false', 2)}
    for run in manifest['runs']:
        ast.parse((path.parent / run['job_dir'] / 'run_pilot.py').read_text())
    report = experiments.run_experiment(project, path)
    assert report['counts']['pending'] == 4
    assert report['executed'] is False
    assert not list(project.runs_dir.glob('*'))


def test_paid_execution_needs_explicit_flags(tmp_path, monkeypatch):
    project, path = generate(tmp_path)
    launch = Mock()
    monkeypatch.setattr(experiments, '_launch', launch)
    experiments.run_experiment(project, path)
    launch.assert_not_called()
    with pytest.raises(UserError, match='prompts'):
        experiments.run_experiment(project, path, execute=True)
    launch.assert_not_called()


def fake_launch(root, run, options):
    config = read_json(root / run['job_dir'] / 'concordia_config.json')
    log = Mock()
    log.to_json.return_value = '{}'
    directory = root / run['job_dir'] / ('smoke_outputs' if options.get('disable_language_model') else 'outputs')
    execute_run(config, experiments._settings(config, options), directory,
                simulate=lambda: log, render=lambda _: ('agreement', '<html/>'),
                measure=lambda *_: '85000', runner_hash=run['files']['run_pilot.py'])
    return experiments._run_status(root, run, options)


def test_failure_stops_new_work_and_resume_skips_completed(tmp_path, monkeypatch):
    project, path = generate(tmp_path)
    calls = []
    fail_once = True

    def launch(root, run, options):
        nonlocal fail_once
        calls.append(run['id'])
        if len(calls) == 2 and fail_once:
            fail_once = False
            return {'id': run['id'], 'status': 'failed'}
        return fake_launch(root, run, options)

    monkeypatch.setattr(experiments, '_launch', launch)
    result = experiments.run_experiment(project, path, execute=True, confirm_prompts=True)
    assert result['counts'] == {'complete': 1, 'failed': 1, 'pending': 2, 'running': 0, 'dry_run': 0}
    result = experiments.run_experiment(project, path, execute=True, confirm_prompts=True)
    assert result['complete']
    assert len(calls) == 5
    assert len(list(project.runs_dir.glob('*/meta.json'))) == 4
    export = invoke(['export', 'outcomes'], project.root)
    rows = list(csv.DictReader(Path(export['data']['path']).open()))
    assert len(rows) == 4
    assert all(float(row['value']) == 85000 for row in rows)
    assert {row['condition.competing_offer'] for row in rows} == {'true', 'false'}
    assert {row['repetition'] for row in rows} == {'1', '2'}


def test_generated_code_tampering_fails_before_launch(tmp_path, monkeypatch):
    project, path = generate(tmp_path)
    manifest = read_json(path)
    script = path.parent / manifest['runs'][0]['job_dir'] / 'run_pilot.py'
    script.write_text('raise RuntimeError("altered")')
    launch = Mock()
    monkeypatch.setattr(experiments, '_launch', launch)
    with pytest.raises(RunError, match='artifact'):
        experiments.run_experiment(project, path, execute=True, confirm_prompts=True)
    launch.assert_not_called()


def test_smoke_outputs_do_not_block_real_experiment(tmp_path, monkeypatch):
    project, path = generate(tmp_path, 1)
    monkeypatch.setattr(experiments, '_launch', fake_launch)
    smoke = experiments.run_experiment(project, path, execute=True, confirm_prompts=True,
                                       disable_language_model=True)
    assert smoke['counts']['dry_run'] == 2
    assert not smoke['complete']
    assert not list(project.runs_dir.glob('*'))
    real = experiments.run_experiment(project, path, execute=True, confirm_prompts=True)
    assert real['complete']


def test_missing_outputs_cannot_be_recorded(tmp_path):
    project = build_study(tmp_path)
    result = invoke(['run', 'record', 'hiring_negotiation', '--type', 'pilot', '--generated', 'unknown',
                     '--outputs', 'missing.json'], project, exit_code=6)
    assert result['errors'][0]['code'] == 'RUN_RECORD_FAILED'


def test_subprocess_failure_is_recorded_with_logs(tmp_path):
    job = tmp_path / 'job'
    job.mkdir()
    (job / 'run_pilot.py').write_text('import sys\nprint("failure detail", file=sys.stderr)\nsys.exit(2)\n')
    (job / 'concordia_config.json').write_text(json.dumps({'model_defaults': {'default_model': 'mock'}}))
    run = {'id': 'one', 'job_dir': 'job', 'condition': {}, 'repetition': 1}
    result = experiments._launch(tmp_path, run, {})
    assert result['status'] == 'failed'
    assert result['returncode'] == 2
    assert 'failure detail' in (Path(result['attempt_path']) / 'stderr.log').read_text()
    assert (Path(result['attempt_path']) / 'result.json').exists()


def test_pending_and_failed_runs_remain_in_export(tmp_path, monkeypatch):
    project, path = generate(tmp_path)
    monkeypatch.setattr(experiments, '_launch', lambda root, run, opts: {'id': run['id'], 'status': 'failed'})
    experiments.run_experiment(project, path, execute=True, confirm_prompts=True)
    result = invoke(['export', 'outcomes'], project.root)
    rows = list(csv.DictReader(Path(result['data']['path']).open()))
    assert len(rows) == 4
    assert [row['status'] for row in rows].count('failed') == 1
    assert [row['status'] for row in rows].count('pending') == 3
    assert all(row['value'] == '' for row in rows)


def test_experiment_concurrency_is_bounded(tmp_path, monkeypatch):
    import threading
    import time
    project, path = generate(tmp_path)
    lock = threading.Lock()
    active = peak = 0

    def launch(root, run, options):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        result = fake_launch(root, run, options)
        with lock:
            active -= 1
        return result

    monkeypatch.setattr(experiments, '_launch', launch)
    result = experiments.run_experiment(project, path, execute=True, confirm_prompts=True, workers=2)
    assert result['complete']
    assert peak == 2


def test_team_treatment_grid_preserves_private_assignments(tmp_path):
    root = build_study(tmp_path)
    invoke(['treatment', 'add', 'hiring_negotiation', 'team_skills', '--scope', 'team',
            '--type', 'categorical', '--levels', 'one_high,all_low', '--private'], root)
    invalid = invoke(['validate', 'hiring_negotiation'], root)
    assert invalid['data']['valid'] is False
    for level in ('one_high', 'all_low'):
        for agent in ('candidate', 'manager'):
            invoke(['treatment', 'level-set', 'hiring_negotiation', 'team_skills', level,
                    '--agent', agent, '--instruction', f'{agent} secret {level}'], root)
    result = invoke(['codegen', 'experiment', 'hiring_negotiation', '--repetitions', '2', '--no-check-env'], root)
    manifest = read_json(Path(result['data']['manifest']))
    assert len(manifest['runs']) == 8  # Existing binary treatment × two team levels × two reps.
    for run in manifest['runs']:
        config = read_json(Path(result['data']['manifest']).parent / run['job_dir'] / 'concordia_config.json')
        level = run['condition']['team_skills']
        assert 'team_skills' not in config['resolved_premise']
        for agent in config['resolved_agents']:
            other = 'manager' if agent['id'] == 'candidate' else 'candidate'
            assert f"{agent['id']} secret {level}" in agent['resolved_goal']
            assert f'{other} secret' not in agent['resolved_goal']
