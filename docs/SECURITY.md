# Security notes

The runtime has no network, credential, external-input, or extension-loading
surface. Generated data and reporting artifacts remain inside explicit local
paths.

## Python 3.9 test-runner compatibility

The project keeps `pytest==8.4.2` solely so the requested local Python 3.9
verification remains executable. `PYSEC-2026-1845` affects pytest through
9.0.2 when its predictable shared `/tmp/pytest-of-{user}` directory is used on
multi-user Unix systems. The fixed pytest 9.0.3 release requires Python 3.10 or
newer.

`make test` and `make ci` therefore create `build/pytest-temp` with mode `0700`
and set `PYTEST_DEBUG_TEMPROOT` to that private repository-owned directory.
Supported verification commands must use those Make targets rather than a bare
pytest invocation. CI uses the same mitigation and has no untrusted local user.

This is a documented development-only exception, not a runtime dependency.
When Python 3.9 compatibility is removed, upgrade pytest to the fixed line and
remove the exception.
