# Scripts

Run the Windows validation helper from the repository root:

```cmd
scripts\py-validate.cmd
```

`py-validate.cmd` uses uv to run these steps in order:

1. Ruff lint checks.
2. Ruff formatting, which modifies files as needed.
3. Mypy type checks for `src` and `tests`.
4. Pytest.

The script continues after a failed step, so inspect each result; its final exit status does not summarize all checks. CI runs the checks separately and checks formatting without modifying files.
