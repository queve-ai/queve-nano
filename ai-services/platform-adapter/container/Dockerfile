# The AI services that are chosen, with the adapter inside their process, the sign-in and the frame of their pages, for a
# platform that is not queve (docs/design/platform-adapter.md, 6). Its context, the root of the repository:
#   docker build -f platform-adapter/container/Dockerfile --build-arg SERVICES=summary_now,summary_page,summary_queue,hello .
# The image brings the services of SERVICES, with their requirements and their pages; QUEVE_SERVICES chooses among them those
# that run, all by default.

# The builds of the pages: that of the frame and those of the services, as in portal/Dockerfile.
FROM node:24.22.3-trixie-slim@sha256:4d00acb4bcc42c454c4eb801526f7ad7f772ea3bd4fd168c5cc2e384abcbb9d4 AS node
FROM node AS frame
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
COPY frontend/ui-kit/package.json ./ui-kit/
RUN npm ci --no-audit --no-fund --loglevel=error
COPY frontend/ ./
RUN FRONTEND_OUT=/static/container npx vite build --config vite.container.config.ts --logLevel warn

FROM node AS pages
ARG SERVICES=summary_now,summary_page,summary_queue,hello
RUN --mount=type=bind,source=services,target=/tmp/services --mount=type=bind,source=frontend/ui-kit,target=/tmp/ui-kit \
    set -e; mkdir /static; \
    for name in $(echo "$SERVICES" | tr ',' ' '); do \
      [ -f "/tmp/services/$name/frontend/package.json" ] || continue; \
      mkdir -p "/build/$name"; cp -a "/tmp/services/$name/frontend/." "/build/$name/"; \
      rm -rf "/build/$name/ui-kit"; cp -a /tmp/ui-kit "/build/$name/ui-kit"; \
      (cd "/build/$name" && npm ci --no-audit --no-fund --loglevel=error && QUEVE_SERVICE_OUT="/static/$name" npx vite build --logLevel warn); \
    done

FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
ARG SERVICES=summary_now,summary_page,summary_queue,hello
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/services DJANGO_SETTINGS_MODULE=services_container.settings \
    QUEVE_SERVICES=${SERVICES} SERVICE_DB=/data/services.sqlite3 SERVICES_FILES=/files ADAPTER_DATA=/data/adapter TMPDIR=/data/tmp \
    MALLOC_ARENA_MAX=2
WORKDIR /app
COPY platform-adapter/requirements.txt adapter.txt
COPY platform-adapter/container/requirements.txt container.txt
COPY packages/queve-service-sdk/requirements-deployed.txt deployed.txt
RUN pip install --no-cache-dir -r adapter.txt -r container.txt -r deployed.txt \
    && useradd --system --uid 10022 services && install -d -o services -m 0700 /data && install -d -o services /chat
RUN --mount=type=bind,source=packages,target=/tmp/packages,rw \
    pip install --no-cache-dir --no-deps /tmp/packages/queve-common /tmp/packages/queve-service-sdk
# The style of queve, and the images of the place, which another one mounts on /files/branding.
COPY config/site/ /files/site/
COPY config/branding/ /files/branding/
COPY portal/static/portal.css /files/static/portal.css
RUN --mount=type=bind,source=services,target=/tmp/services set -e; mkdir /services; \
    for name in $(echo "$SERVICES" | tr ',' ' '); do \
      [ -f "/tmp/services/$name/queve-service.toml" ] || { echo "SERVICES: services/$name is not a service" >&2; exit 1; }; \
      cp -a "/tmp/services/$name" /services/; rm -rf "/services/$name/frontend" "/services/$name/tests"; \
      if [ -d "/services/$name/static" ]; then cp -a "/services/$name/static/." /files/static/; fi; \
      if [ -f "/services/$name/requirements.txt" ]; then pip install --no-cache-dir -r "/services/$name/requirements.txt"; fi; \
    done
COPY --from=frame /static/ /files/static/
COPY --from=pages /static/ /files/static/
COPY platform-adapter/adapter.py platform-adapter/catalogue.py platform-adapter/directory.py platform-adapter/identities.py \
     platform-adapter/reads.py platform-adapter/sources.py platform-adapter/vault.py ./
COPY platform-adapter/locale/ ./locale/
COPY platform-adapter/container/services_container/ ./services_container/
# What the chat is configured with (services_container/chat_setup.py), if it is one of the services.
COPY config/chat/librechat.yaml scripts/chat_template.py ./chat/
USER services
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
# One process: the adapter, the services, the queue of the jobs and the sessions share it. Each request that waits for a model holds a
# thread; with an arena of memory for each one (MALLOC_ARENA_MAX), what they free stays taken.
# TMPDIR: a large file that arrives waits in the volume, not in memory, without a name (queve_common.spool).
CMD ["sh", "-c", "mkdir -p -m 0700 /data/tmp && python -m django migrate --no-input && python -m django clearsessions && exec gunicorn services_container.wsgi:application --bind 0.0.0.0:8000 --no-control-socket --worker-tmp /dev/shm --worker-class services_container.server.Worker --threads 32 --timeout 630 --graceful-timeout 30 --keep-alive 150"]
