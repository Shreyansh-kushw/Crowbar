# syntax=docker/dockerfile:1

FROM python:3.14-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev


FROM python:3.14-slim-bookworm AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 1000 crowbar \
    && useradd --system --uid 1000 --gid crowbar --create-home crowbar \
    && mkdir -p /var/lib/crowbar/workspaces \
    && chown -R crowbar:crowbar /var/lib/crowbar

WORKDIR /app

COPY --from=builder --chown=crowbar:crowbar /app/.venv /app/.venv
COPY --from=builder --chown=crowbar:crowbar /app/src /app/src
COPY --from=builder --chown=crowbar:crowbar /app/pyproject.toml /app/pyproject.toml
COPY --chown=crowbar:crowbar alembic.ini ./alembic.ini
COPY --chown=crowbar:crowbar alembic ./alembic

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    CROWBAR_WORKSPACE_DIR=/var/lib/crowbar/workspaces

USER crowbar

EXPOSE 8000

CMD ["uvicorn", "crowbar.main:app", "--host", "0.0.0.0", "--port", "8000"]
