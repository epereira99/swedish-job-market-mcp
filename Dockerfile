# The hosted MCP server (Cloud Run). The data file is not in the image: it is downloaded at startup, pinned by
# SE_JOBMARKET_DATA_VERSION (see src/se_jobmarket_mcp/data.py), so a data refresh needs no new image.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev && useradd --create-home app
USER app
CMD ["/app/.venv/bin/se-jobmarket-mcp", "--http"]
