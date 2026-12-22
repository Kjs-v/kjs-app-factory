# API, worker and scheduler: one image, three commands
FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH KJS_FACE_MODELS_DIR=/app/models
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
# The files are checked against known checksums; the build stops when they differ
RUN python scripts/get_face_models.py && useradd --system --uid 10001 kjs && mkdir -p /app/var/files && chown -R kjs /app/var
USER kjs
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--no-access-log"]
