# Contributing

Open an issue to report a reproducible discrepancy. Include the Python version,
the command, the seed and scenario, and the exact check ID or output that
differs. Use the repository's synthetic inputs. Keep real journals, budgets,
customer records, credentials, and other private data out of issues and pull
requests.

Set up the environment using the [README](README.md#quickstart-and-demo).
Run `make ci PYTHON=.venv/bin/python` before opening a pull request. It checks
lint, tests, and whether a fresh demo matches the committed release artifacts.
Use the Make target so tests use the project-owned temporary directory described
in [the security notes](docs/SECURITY.md).

In the pull request, describe the accounting rule or user-facing behavior that
changes. Include the expected result and the verification you ran. If a change
intentionally affects release outputs, explain which artifacts changed and why.
