"""Validated measurement exports, retaining failed and pending runs."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from .errors import RunError
from .project import Project
from .runtime import atomic_text, load_checkpoint, measurement_value, read_json


def validate_summary(summary: dict, study_id: str) -> None:
    if summary.get('study_id') != study_id or not isinstance(summary.get('measurements'), list):
        raise RunError('Summary does not match the recorded study.', {'study_id': study_id})
    ids = set()
    for item in summary['measurements']:
        if item['id'] in ids:
            raise RunError('Duplicate measurement ID.', {'id': item['id']})
        ids.add(item['id'])
        measurement_value(item, item.get('value'))


def export_outcomes(project: Project, output_path: Path) -> dict:
    rows = []
    for meta_path in sorted(project.runs_dir.glob('*/meta.json')):
        meta = read_json(meta_path)
        base = {key: meta.get(key) for key in
                ('study_id', 'run_type', 'model', 'seed', 'generated_artifact_id', 'repetition')}
        base.update(run_id=meta['id'], status=meta.get('status', 'recorded'))
        for key, value in meta.get('selected_condition', {}).items():
            base[f'condition.{key}'] = value
        for idx, value in enumerate(meta.get('output_paths', []), 1):
            base[f'output_{idx}'] = value
        summary = None
        if meta.get('summary_path'):
            path = Path(meta['summary_path'])
            if not path.is_absolute():
                path = project.root / path
            if (path.parent / 'checkpoint.json').exists():
                state = load_checkpoint(path.parent)
                if state['status'] not in {'complete', 'dry_run'}:
                    raise RunError('Summary checkpoint is not complete.', {'path': str(path)})
            summary = read_json(path)
            validate_summary(summary, meta['study_id'])
            for key, value in summary.get('selected_condition', {}).items():
                base[f'condition.{key}'] = value
        if summary and summary['measurements']:
            for item in summary['measurements']:
                value = measurement_value(item, item['value'])
                row = {**base, 'measurement_id': item['id'], 'kind': item.get('kind'),
                       'response_type': item['response_type'], 'agent': item.get('agent'),
                       'value': value}
                if 'raw_value' in item:
                    row['raw_value'] = json.dumps(item['raw_value'], ensure_ascii=False)
                rows.append(row)
        else:
            rows.append({**base, 'measurement_id': '', 'value': ''})
    columns = sorted({key for row in rows for key in row}) if rows else ['run_id', 'study_id', 'status', 'measurement_id', 'value']
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    atomic_text(output_path, stream.getvalue())
    return {'path': str(output_path), 'rows': len(rows),
            'runs': len({row['run_id'] for row in rows})}
