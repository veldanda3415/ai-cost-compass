# syntax=docker/dockerfile:1
# ai-cost-compass HTTP service: MCP streamable HTTP at /mcp plus /estimate, /compare,
# /options, /catalog and /healthz. Reads the bundled price snapshot only; no network at run time.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
# Dependencies first, so source edits do not invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra mcp
COPY README.md LICENSE ./
COPY src ./src
COPY rates/PRICE_CHANGELOG.md ./rates/PRICE_CHANGELOG.md
RUN uv sync --frozen --no-dev --no-editable --extra mcp

FROM python:3.12-slim AS runtime
RUN useradd --create-home --uid 10001 compass
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8080
USER compass
WORKDIR /home/compass
EXPOSE 8080
CMD ["ai-cost-compass-http"]
