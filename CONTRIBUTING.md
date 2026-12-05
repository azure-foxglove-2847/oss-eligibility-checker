# Contributing

Thanks for taking a look at `oss-eligibility-checker`.

## Ground rules

- Keep the runtime dependency-free: only the Python standard library is allowed
  in `src/oss_checker/`.
- Never add code that guarantees or implies program approval. Reports must keep
  the measured / manual / unknown labels and the disclaimer.
- Keep GitHub API access isolated in `github_api.py`; criteria evaluation in
  `criteria.py` must stay pure so it is easy to test.
- Every GitHub API call in tests must be mocked. The test suite must not touch
  the network.

## Development setup

```bash
python3 -m pip install -e ".[test]"
python3 -m pytest -q
PYTHONPATH=src python3 -m oss_checker.cli --help
```

## Making changes

1. Add or update tests under `tests/` for any behaviour change.
2. Run the full test suite and make sure it passes.
3. Update `CHANGELOG.md` under `[Unreleased]`.
4. If you change encoded program criteria, update `docs/oss-programs.md` with
   the current source URL and verification date.

## Pull requests

- Keep changes focused and describe the user-visible behaviour.
- Include test output in the pull request description when relevant.
- Do not commit secrets, tokens, or generated credentials.
