# Scripts

Run the Windows validation helper from the repository root:

```cmd
scripts\py_validate.cmd
```

`py_validate.cmd` uses uv to run these steps in order:

1. Ruff lint checks.
2. Ruff formatting, which modifies files as needed.
3. Mypy type checks for `src` and `tests`.
4. Pytest, including integration tests that automatically provision PostgreSQL through Docker Compose.

Docker must be running and host port 5433 must be available. To run only unit tests without Docker, use `uv run pytest -m "not integration" -q` from the repository root. The helper itself runs all tests.

The script continues after a failed step, so inspect each result; its final exit status does not summarize all checks. CI runs the checks separately and checks formatting without modifying files.
