# P8: backend container image. Build context is the `backend/` directory.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# build-essential/curl: milvus-lite wheels and the health probe may need a toolchain.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

# Run the API as an unprivileged user; the entrypoint fixes volume ownership once.
RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid appuser --create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
# Keep the installer toolchain patched; it is not used at runtime but ships in the image.
RUN python -m pip install --no-cache-dir --upgrade "pip>=26.2"

COPY alembic.ini /app/alembic.ini
COPY app /app/app
COPY migrations /app/migrations

# Persistent state: SQLite, embedded Milvus Lite, uploads, backups.
RUN mkdir -p /app/data/uploads /app/data/backups \
    && chown -R appuser:appuser /app/data

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

# Apply migrations, then start the API. Migration failures are fatal (no silent partial state).
CMD ["sh", "-c", "python -m alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${APP_PORT:-8000} --no-server-header"]
