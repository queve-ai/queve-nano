# One AI service of the SDK in a process of its own, against a platform that is not queve (docs/design/
# platform-adapter.md, 5; its settings, queve_service/deployed/settings.py). Its context, the folder of the service:
#   docker build -f platform-adapter/service.Dockerfile --build-arg SERVICE=summary_now --build-context \
#     common=packages/queve-common --build-context sdk=packages/queve-service-sdk services/summary_now
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app QUEVE_SERVICE=${SERVICE} SERVICE_DB=/data/service.sqlite3 \
    DJANGO_SETTINGS_MODULE=queve_service.deployed.settings
WORKDIR /app
RUN --mount=type=bind,from=common,target=/tmp/queve-common,rw --mount=type=bind,from=sdk,target=/tmp/queve-service-sdk,rw \
    pip install --no-cache-dir -r /tmp/queve-service-sdk/requirements-deployed.txt \
    && pip install --no-cache-dir --no-deps /tmp/queve-common /tmp/queve-service-sdk \
    && useradd --system --uid 10021 service && install -d -o service -m 0700 /data
COPY . /app/${SERVICE}/
USER service
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["sh", "-c", "python -m django migrate --no-input && exec gunicorn 'django.core.wsgi:get_wsgi_application()' --bind 0.0.0.0:8000 --no-control-socket --worker-tmp /dev/shm --worker-class gthread --threads 8 --timeout 630 --keep-alive 150"]
