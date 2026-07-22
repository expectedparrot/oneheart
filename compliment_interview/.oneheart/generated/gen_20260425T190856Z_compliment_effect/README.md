# OneHeart Pilot Job

Study: `compliment_effect`

This directory contains generated pilot artifacts. The runner expects an EDSL-compatible
Concordia environment with importable `concordia` and `edsl` packages.

The original social-simulation skill expected the Expected Parrot Concordia fork:

```bash
git clone git@github.com:expectedparrot/concordia.git
cd concordia
pip install -e ".[edsl]"
```

If Concordia is not installed as a package but you have a local checkout, you can point the
runner at it with `--concordia-src /path/to/concordia`.

Run:

```bash
python run_pilot.py

# or, if Concordia only exists as a source checkout
python run_pilot.py --concordia-src /path/to/concordia
```
