# Environment

Generated runners expect the Expected Parrot Concordia fork with EDSL support.

## Expected Install Path

The original social-simulation skill referenced this install flow:

```bash
git clone git@github.com:expectedparrot/concordia.git
cd concordia
pip install -e ".[edsl]"
```

Optional extras:

```bash
pip install -e ".[edsl]" anthropic
pip install -e ".[edsl,dev,google,openai,amazon]"
```

## What `oneheart doctor` Checks

`oneheart doctor` currently checks:

- Python version
- whether `concordia` imports
- whether `edsl` imports

## Common Failure Modes

### `concordia` missing

Meaning: the generated runner cannot import Concordia.

Fix:

1. activate the intended environment
2. install the Expected Parrot Concordia fork

### `edsl` missing

Meaning: Concordia may exist, but the generated runner cannot use the EDSL-backed model path.

Fix:

- install Concordia with the `.[edsl]` extras

### Concordia only exists as source

If the package is not installed but you have a local checkout, pass:

```bash
python oneheart_jobs/<study>/run_pilot.py --concordia-src /path/to/concordia
```

## Recommended Agent Behavior

Before generating or running a pilot, a coding agent should:

1. run `oneheart doctor`
2. inspect `environment.status`
3. stop and surface the install commands if the environment is not ready
