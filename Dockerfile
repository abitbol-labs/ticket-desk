FROM python:3.14-slim

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY . .

RUN uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"

CMD ["uvicorn", "ticket_desk.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]