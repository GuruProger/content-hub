# python:3.12-slim
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Run as a non-root user whose UID/GID matches the default Linux host user so that
# read-only bind mounts (e.g. JWT keys) stay readable without chmod on the host.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin app

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

WORKDIR /app/content-hub

# Only application sources are copied; .env and keys are never part of the image
# (they are provided through env vars and a read-only volume at runtime).
COPY --chown=app:app content-hub/alembic.ini ./
COPY --chown=app:app content-hub/alembic ./alembic
COPY --chown=app:app content-hub/api ./api
COPY --chown=app:app content-hub/core ./core
COPY --chown=app:app content-hub/crud ./crud
COPY --chown=app:app content-hub/scripts ./scripts
COPY --chown=app:app content-hub/utils ./utils
COPY --chown=app:app content-hub/main.py ./

COPY --chown=app:app --chmod=0755 entrypoint.sh /app/entrypoint.sh

USER app

EXPOSE 8000

# start-period covers entrypoint.sh waiting for the DB and applying migrations
# (MIGRATE_TIMEOUT_SECONDS defaults to 60s) before uvicorn starts listening.
HEALTHCHECK --interval=10s --timeout=5s --start-period=90s --retries=5 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/entrypoint.sh"]
