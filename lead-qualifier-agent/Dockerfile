FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1
# llm-budget is a path dependency (../llm-budget); compose passes it as an extra build context.
COPY --from=llm-budget pyproject.toml /llm-budget/pyproject.toml
COPY --from=llm-budget llm_budget/ /llm-budget/llm_budget/
COPY pyproject.toml uv.lock ./
COPY qualifier ./qualifier
COPY prompts ./prompts
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && uv sync --frozen --no-dev \
    && useradd --uid 10001 --create-home demo \
    && mkdir -p /data/llm-budget && chown demo /data/llm-budget
USER demo
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
CMD ["/app/.venv/bin/uvicorn", "qualifier.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers"]
