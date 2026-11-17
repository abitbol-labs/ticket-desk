# Scripts

Run the Windows validation helper from the repository root:

```cmd
scripts\py_validate.cmd
```

`py_validate.cmd` uses uv to run these steps in order:

1. Ruff lint checks.
2. Ruff formatting validation, without modifying files.
3. Mypy type checks for `src` and `tests`.
4. Pytest, including integration tests that automatically provision PostgreSQL through Docker Compose.

Docker must be running and host port 5433 must be available. To run only unit tests without Docker, use `uv run pytest -m "not integration" -q` from the repository root. The helper itself runs all tests.

The script stops at the first failed command and returns its nonzero exit code. It returns zero and prints `All checks passed.` only when every command succeeds. Like CI, it checks lint and formatting without modifying files.

To apply fixes intentionally, run these separately:

```sh
uv run ruff check --fix .
uv run ruff format .
```
