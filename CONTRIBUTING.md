# Contributing

Start with the [local setup](README.md#quickstart). In your active virtual environment:

```sh
python -m pip install -r requirements-dev.txt
pre-commit install
pre-commit run --all-files
python -m pytest --cov --cov-report=term-missing
```

Use a fresh `BOOKING_DB` when trying the browser demo so you don't overwrite or use up existing inventory. Never commit `.env`, call records, model caches, or audio from a real person.

For flow changes, add a state-machine test that does not need a microphone. Add an API test for changes to persistence, revision handling, or user-visible responses. Include test output and note any manual browser or voice checks in the pull request.

Keep real-world integrations and deployments separate from the fictional booking demo. If you find a security issue, see [SECURITY.md](SECURITY.md) before posting details.
