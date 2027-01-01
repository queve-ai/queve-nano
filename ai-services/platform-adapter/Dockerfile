# The adapter: a platform for the AI services without queve (docs/design/platform-adapter.md).
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10020 adapter \
    && install -d -o adapter -m 0700 /data
# The packages that the pieces share and the SDK of the services, the build contexts "common" and "sdk".
RUN --mount=type=bind,from=common,target=/tmp/queve-common,rw --mount=type=bind,from=sdk,target=/tmp/queve-service-sdk,rw \
    pip install --no-cache-dir --no-deps /tmp/queve-common /tmp/queve-service-sdk
COPY adapter.py catalogue.py directory.py identities.py reads.py server.py sources.py vault.py ./
COPY locale/ ./locale/
USER adapter
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
# Without the socket of control of gunicorn, and its file of life out of /tmp, as queve's.
CMD ["gunicorn", "server:make()", "--bind", "0.0.0.0:8000", "--no-control-socket", "--worker-tmp", "/dev/shm", "--worker-class", "gthread", "--threads", "32", "--timeout", "630", "--keep-alive", "150"]

# Unit tests, without network: docker run --rm --network none <image>. Those of the contract and of the whole path need
# the repository: scripts/test.sh quick adapter.
FROM runtime AS test
USER root
RUN pip install --no-cache-dir pytest==9.2.0 Django==5.2.20
COPY pytest.ini env.example ./
COPY tests/behind.py tests/running.py tests/test_adapter.py tests/test_sources.py ./tests/
USER adapter
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
