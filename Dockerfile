FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.15-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/nano
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY models ./models
COPY web ./web
COPY services ./services
COPY install ./install
RUN uv sync --frozen --no-dev --no-editable
# The Compose file and the script of this version, which `nano init` writes.
COPY queve-nano compose.release.yaml ./
COPY models/engines /opt/nano/share/queve-nano/engines
COPY models/nodes/sockguard /opt/nano/share/queve-nano/sockguard
COPY scripts/embed_configs.py ./scripts/
ARG RELEASE=edge
RUN mkdir -p /opt/nano/share/queve-nano \
  && python scripts/embed_configs.py "$RELEASE" > /opt/nano/share/queve-nano/compose.yaml \
  && install --mode 755 queve-nano /opt/nano/share/queve-nano/

FROM python:3.15-slim-trixie@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a
RUN useradd --system --uid 10001 nano && install --directory --owner nano /media /tunnel
COPY --from=build /opt/nano /opt/nano
# The tag of this image: `nano init` configures the Compose file with the same one.
ARG RELEASE=edge
ENV PATH=/opt/nano/bin:$PATH PYTHONUNBUFFERED=1 NANO_RELEASE=$RELEASE
USER 10001
ENTRYPOINT ["nano"]
EXPOSE 8000
CMD ["serve", "--host", "0.0.0.0"]
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --start-interval=1s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
