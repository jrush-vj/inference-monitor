# Contributing

Thanks for helping. Bug reports, ideas, engine adapters and documentation fixes are all welcome.

## Set up

```bash
git clone https://github.com/jrush-vj/inference-monitor && cd inference-monitor
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The tests need no GPU and no running engine: they use recorded engine output (`tests/fixtures`) and small fake servers.
`imon --once --size 184x52` draws one frame, and `NO_COLOR=1` makes it plain text you can paste into an issue.

## Before you open a pull request

- Run `pytest`. New behaviour comes with a test.
- Keep a change to one thing. Small pull requests get reviewed faster.
- Update the docs (`README.md`, `docs/`) and `CHANGELOG.md` when users can see the change.
- Do not commit keys, addresses, model paths or other machine-specific details. The `.gitignore` covers `config.toml` and key files.
- Fixtures should come from a real run of the engine, with private details removed.

## Adding an engine

An engine adapter is a class in `src/inference_monitor/engines/` with two parts:

1. `detect(cfg)`: return an adapter instance if the engine is running (look at ports, processes, or `[engine] url`), otherwise `None`.
2. `sample()`: return a dictionary shaped like `base.blank_state()`, or `None` if the engine stopped answering.

Fill in only what the engine can tell you; the panels skip fields that are empty. Register the adapter in `engines/__init__.py`, add a fixture
and a test in `tests/test_engines.py`, and describe the engine in the README's *Supported* table.

## Reporting a bug

Run `imon doctor` and include its output, your Python version, the engine and its version, and, if the problem is visual, the terminal size
and a frame from `NO_COLOR=1 imon --once`. Please remove any API keys.

## Security

Please do not report security problems in public issues. See [SECURITY.md](SECURITY.md).

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
