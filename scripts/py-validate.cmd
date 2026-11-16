@echo off

echo.
echo Lint check
echo ----------
uv run ruff check

echo.
echo Format check
echo ------------
uv run ruff format --check

echo.
echo Type check
echo ----------
uv run mypy src tests

echo.
echo Run tests
echo ---------
uv run python -m pytest -q