# Environment

Generated runners expect the Expected Parrot Concordia fork with EDSL support.

## Tested runtime installation

Use Python 3.12+ for simulation execution:

```bash
python -m pip install 'oneheart[runtime] @ git+https://github.com/expectedparrot/oneheart.git'
# From a OneHeart checkout:
python -m pip install -e '.[runtime]'
```

The runtime extra pins the Expected Parrot Concordia fork with the scalar-answer
fix and a compatible EDSL source revision. The older PyPI EDSL 1.0.8 pins an old
Typer version that breaks this CLI. Resolve OneHeart and the runtime together;
do not successively install incompatible package versions.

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

- install OneHeart with the `.[runtime]` extra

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

The OneHeart design CLI supports Python 3.11+, but the current Concordia runtime
requires Python 3.12+. `doctor` reports runtime readiness separately from the
ability to generate designs offline. Use the Expected Parrot fork with the EDSL
scalar-response fix; package presence alone does not verify adapter behavior.
