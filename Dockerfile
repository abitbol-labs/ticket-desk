FROM python:3.14-slim

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src/ticket_desk/__init__.py ./src/ticket_desk/__init__.py
COPY src/ticket_desk/types.py ./src/ticket_desk/types.py
COPY src/ticket_desk/api/ ./src/ticket_desk/api/
COPY alembic.ini ./
COPY migrations/ ./migrations/

RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"

CMD ["uvicorn", "ticket_desk.api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
