@echo off

echo.
echo Lint check
echo ----------
uv run ruff check .
if errorlevel 1 exit /b %errorlevel%

echo.
echo Format check
echo ------------
uv run ruff format --check .
if errorlevel 1 exit /b %errorlevel%

echo.
echo Type check
echo ----------
uv run mypy src tests
if errorlevel 1 exit /b %errorlevel%

echo.
echo Run tests
echo ---------
uv run python -m pytest -q
if errorlevel 1 exit /b %errorlevel%

echo.
echo All checks passed.
exit /b 0
