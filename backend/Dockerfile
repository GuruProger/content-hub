FROM python:3.12-slim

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
COPY --chown=app:app content-hub/fake_data.py ./
COPY --chown=app:app content-hub/pyrightconfig.json ./

COPY --chown=app:app --chmod=0755 entrypoint.sh /app/entrypoint.sh

USER app

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import os, sys, urllib.request; port = os.environ.get('BACKEND_PORT', '8000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/entrypoint.sh"]
