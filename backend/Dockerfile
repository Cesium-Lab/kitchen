# syntax=docker/dockerfile:1
# Cesium Kitchen API image. Also used for the one-shot `migrate` job and CLI commands.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock .python-version ./
# Production dependencies only, exactly as locked.
RUN uv sync --locked --no-dev --no-install-project

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH" TZ=UTC
RUN groupadd --system --gid 10001 kitchen \
    && useradd --system --uid 10001 --gid kitchen --no-create-home --shell /usr/sbin/nologin kitchen
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
USER kitchen:kitchen
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/ready', timeout=4).status == 200 else 1)"]
# Trusted proxy addresses come from FORWARDED_ALLOW_IPS (read by uvicorn; default 127.0.0.1).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--proxy-headers"]
