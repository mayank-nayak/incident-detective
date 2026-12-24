FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

WORKDIR /app/api

# Dependencies first, so changing your code does not reinstall them.
COPY api/pyproject.toml api/uv.lock api/README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY api/src ./src
RUN uv sync --frozen --no-dev

# Railway sets PORT itself. 8000 is only for running the image locally.
ENV PORT=8000 PATH="/app/api/.venv/bin:$PATH"
CMD ["python", "-m", "shop.run", "--host", "0.0.0.0"]
