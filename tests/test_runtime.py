from unittest.mock import Mock

from filelock import FileLock, Timeout
import pytest

from oneheart.errors import RunError
from oneheart.runtime import execute_run, load_checkpoint, measurement_value


@pytest.fixture
def config():
    return {'study_id': 'teamwork', 'selected_condition': {'communication': 'low'},
            'measurements': [{'id': 'output', 'response_type': 'numeric'},
                             {'id': 'agreement', 'response_type': 'boolean'}]}


@pytest.fixture
def settings():
    return {'model': 'test-model', 'service_name': None, 'disable_language_model': False}


@pytest.fixture
def callbacks():
    log = Mock()
    log.to_json.return_value = '{"turns": ["Alex agreed"]}'
    return dict(simulate=Mock(return_value=log), render=Mock(return_value=('Alex agreed', '<html/>')),
                measure=Mock(side_effect=[0, False]), runner_hash='test-hash')


def test_resume_failed_measurement_without_repeating_paid_stages(tmp_path, config, settings, callbacks):
    callbacks['measure'].side_effect = [0, RuntimeError('Temporary extraction failure')]
    with pytest.raises(RuntimeError):
        execute_run(config, settings, tmp_path, **callbacks)
    state = load_checkpoint(tmp_path)
    assert state['status'] == 'failed'
    assert state['stage'] == 'measurement:agreement'
    assert state['measurements'][0]['value'] == 0
    assert (tmp_path / 'simulation_log.json').exists()
    assert 'Temporary extraction failure' in state['attempts'][0]['traceback']
    callbacks['measure'].side_effect = [False]
    summary = execute_run(config, settings, tmp_path, **callbacks)
    assert summary['status'] == 'complete'
    assert summary['measurements'][1]['value'] is False
    assert callbacks['simulate'].call_count == callbacks['render'].call_count == 1
    assert callbacks['measure'].call_count == 3
    again = execute_run(config, settings, tmp_path, **callbacks)
    assert again == summary
    assert callbacks['measure'].call_count == 3


def test_resume_render_failure_keeps_log(tmp_path, config, settings, callbacks):
    callbacks['render'].side_effect = RuntimeError('Renderer failed')
    with pytest.raises(RuntimeError):
        execute_run(config, settings, tmp_path, **callbacks)
    assert (tmp_path / 'simulation_log.json').exists()
    callbacks['render'].side_effect = None
    execute_run(config, settings, tmp_path, **callbacks)
    callbacks['simulate'].assert_called_once()


def test_changed_config_refuses_to_reuse_outputs(tmp_path, config, settings, callbacks):
    execute_run(config, settings, tmp_path, **callbacks)
    with pytest.raises(RunError, match='different configuration'):
        execute_run({**config, 'selected_condition': {'communication': 'high'}}, settings, tmp_path, **callbacks)
    callbacks['simulate'].assert_called_once()


def test_corrupted_log_refuses_to_resume(tmp_path, config, settings, callbacks):
    execute_run(config, settings, tmp_path, **callbacks)
    (tmp_path / 'simulation_log.json').write_text('corrupted')
    with pytest.raises(RunError, match='missing or changed'):
        execute_run(config, settings, tmp_path, **callbacks)
    callbacks['simulate'].assert_called_once()


def test_duplicate_worker_cannot_run(tmp_path, config, settings, callbacks):
    with FileLock(str(tmp_path / '.run.lock')):
        with pytest.raises(Timeout):
            execute_run(config, settings, tmp_path, **callbacks)
    callbacks['simulate'].assert_not_called()


def test_smoke_run_never_extracts_or_claims_observations(tmp_path, config, settings, callbacks):
    summary = execute_run(config, {**settings, 'disable_language_model': True}, tmp_path, **callbacks)
    assert summary['status'] == 'dry_run'
    assert summary['measurements'] == []
    callbacks['measure'].assert_not_called()


@pytest.mark.parametrize('value', [None, True, [], {}, 'unknown', 'nan', 'inf'])
def test_invalid_numeric_measurement(value):
    with pytest.raises((ValueError, TypeError)):
        measurement_value({'id': 'value', 'response_type': 'numeric'}, value)


@pytest.mark.parametrize('value', [None, 0, 1, 'yes', [], ''])
def test_invalid_boolean_measurement(value):
    with pytest.raises(ValueError):
        measurement_value({'id': 'value', 'response_type': 'boolean'}, value)


def test_generated_pilot_resumes_through_real_runtime(tmp_path, monkeypatch, capsys):
    import json
    import sys
    import types
    from oneheart.codegen import _script_template

    script = tmp_path / 'run_pilot.py'
    script.write_text(_script_template())
    config = {'study_id': 'demo', 'selected_condition': {}, 'model_defaults': {'default_model': 'mock'},
              'measurements': [{'id': 'answer', 'response_type': 'numeric'}]}
    (tmp_path / 'concordia_config.json').write_text(json.dumps(config))
    (tmp_path / 'prompts.md').write_text('Reviewed prompts')
    namespace = {'__file__': str(script), '__name__': 'generated_pilot'}
    exec(compile(script.read_text(), str(script), 'exec'), namespace)
    namespace['_require_runtime'] = Mock()
    namespace['_preflight_model'] = Mock()
    log = Mock()
    log.to_json.return_value = '{}'
    log.to_html.return_value = '<html/>'
    simulation = Mock()
    simulation.play.return_value = log
    namespace['_build_simulation'] = Mock(return_value=simulation)
    namespace['_build_transcript'] = Mock(return_value='Agreed on zero.')
    namespace['_extract_measurements'] = Mock(side_effect=RuntimeError('Extraction failed'))
    fake_logging = types.ModuleType('concordia.utils.structured_logging')
    fake_logging.SimulationLog = Mock()
    fake_logging.SimulationLog.from_json.return_value = log
    monkeypatch.setitem(sys.modules, 'concordia.utils.structured_logging', fake_logging)
    monkeypatch.setattr(sys, 'argv', [str(script), '--confirm-prompts'])
    with pytest.raises(RuntimeError, match='Extraction failed'):
        namespace['main']()
    assert (tmp_path / 'outputs' / 'simulation_log.json').exists()
    namespace['_extract_measurements'].side_effect = None
    namespace['_extract_measurements'].return_value = [{'value': 0}]
    namespace['main']()
    namespace['main']()
    simulation.play.assert_called_once()
    namespace['_preflight_model'].assert_called_once()
    summary = __import__('json').loads((tmp_path / 'outputs' / 'pilot_summary.json').read_text())
    assert summary['measurements'][0]['value'] == 0


def test_invalid_extraction_is_saved_and_only_retried_explicitly(tmp_path, config, settings, callbacks):
    callbacks['measure'].side_effect = ['not numeric']
    with pytest.raises(ValueError):
        execute_run(config, settings, tmp_path, **callbacks)
    assert load_checkpoint(tmp_path)['raw_measurements']['output'] == 'not numeric'
    with pytest.raises(ValueError):
        execute_run(config, settings, tmp_path, **callbacks)
    callbacks['measure'].assert_called_once()
    callbacks['measure'].side_effect = [0, False]
    execute_run(config, settings, tmp_path, retry_failed_measurements=True, **callbacks)
    callbacks['simulate'].assert_called_once()
    assert callbacks['measure'].call_count == 3
