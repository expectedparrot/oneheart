"""Optional integration smoke: real Concordia, no language-model calls."""
import importlib.util
from pathlib import Path

import pytest

from oneheart.runtime import read_json
from test_cli import build_study, invoke

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec('concordia') is None or importlib.util.find_spec('edsl') is None,
    reason='Install OneHeart runtime extra for the offline Concordia integration test.',
)


def test_real_concordia_smoke_and_resume(tmp_path):
    root = build_study(tmp_path)
    invoke(['study', 'set-interaction', 'hiring_negotiation', '--premise', 'Discuss a contract.',
            '--protocol', 'ordered_dialogue', '--max-turns', '2', '--game-master', 'dialogic'], root)
    generated = invoke(['codegen', 'experiment', 'hiring_negotiation', '--repetitions', '1'], root)
    manifest = Path(generated['data']['manifest'])
    args = ['experiment', 'run', str(manifest), '--execute', '--confirm-prompts',
            '--disable-language-model', '--workers', '2']
    result = invoke(args, root)
    assert result['data']['counts']['dry_run'] == 2
    assert result['data']['complete'] is False
    for run in read_json(manifest)['runs']:
        summary = read_json(manifest.parent / run['job_dir'] / 'smoke_outputs/pilot_summary.json')
        assert summary['measurements'] == []
        assert len(summary['attempts']) == 1
    invoke(args, root)
    for run in read_json(manifest)['runs']:
        summary = read_json(manifest.parent / run['job_dir'] / 'smoke_outputs/pilot_summary.json')
        assert len(summary['attempts']) == 1
    assert not list((root / '.oneheart/runs').glob('*'))
