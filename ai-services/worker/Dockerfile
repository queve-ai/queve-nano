# The executors of the jobs of the services, one image each from this context. They know no queue: the container of the services
# (platform-adapter/container) gives each one its parts.
# - exec-media: transcription, speech and the montages of video and music. ffmpeg cuts the audio of transcriptions,
#   joins the audio of speech and mixes the clips of video; the font is for the visible mark "Generado con IA" of the
#   videos. The cut and the montages are the executor of the service media (services/media/executor: the build context
#   "media"), and the join of the speech, which the audio of a notebook uses too, of the platform (executors/audio).
#   The steps that ask an engine of speech (transcription.run, speech.run) are the executor of its GPU service
#   (gpu-services/speech/executor: the build context "speech"), brought into this image as executors.speech: one image
#   of the executors of the media per node, not one container more per GPU service
#   (docs/backlog/independent-services.md, 13.9);
# - exec-documents: the conversions, the PDF and the references of the documents (the clients of docling, the OCR
#   service, Gotenberg and GROBID: the executor of the service of low level gpu-services/conversion, the build context
#   "conversion", brought as executors.conversion) and the summaries and the formats of «Documentos», with pandoc for
#   the Word and the LaTeX (the executor of the service documents, services/documents/executor: the build context
#   "documents");
# - exec-calls: the calls to the models and the services, one or many (the deferred calls and the Batch API of the core:
#   call.model, call.service, batch.run, batch.service), and the clips and the songs of the models of video and music,
#   (video.run, music.run: the executors of their GPU services, the build contexts "video" and "music").
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --system --uid 10002 --create-home worker \
 && mkdir -p /work && chown worker /work
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# The package that the pieces share: packages/queve-common, the build context "common"
# (docs/design/software-architecture.md, 2.6).
RUN --mount=type=bind,from=common,target=/tmp/queve-common,rw pip install --no-cache-dir /tmp/queve-common

# The base of every executor: its HTTP server (queve_common.executors, in the package installed above) and the
# self-test (executors/server.py, executors/base.py).
FROM base AS executor
COPY executors/__init__.py executors/__main__.py executors/base.py executors/server.py executors/

# The tools of the watermarks of what queve generates (docs/design/content-marking.md, 3.2), for the executors that mark:
# the weights of TrustMark and AudioSeal, each from its publisher by its sum, those of AudioSeal turned into ONNX (this
# stage only follows weights.py, not the rest of the package)...
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS watermark-weights
RUN --mount=type=bind,from=common,source=requirements-watermark-build.txt,target=/tmp/requirements.txt \
    pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt
RUN --mount=type=bind,from=common,source=queve_common/marking/watermark/weights.py,target=/tmp/weights.py \
    python /tmp/weights.py /opt/watermark

# ... and audiowmark, that of the music, built from the sources of its release 0.6.5. It is GPL-3 or later: queve runs it
# as a program apart, and its sources and its licence go with it in the image.
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS audiowmark
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make pkg-config zstd libfftw3-dev libsndfile1-dev libgcrypt20-dev \
      libzita-resampler-dev libmpg123-dev \
 && rm -rf /var/lib/apt/lists/*
ADD --checksum=sha256:12dd0232e47f29521c91d9d642183b3ca4145be61d353c4dc6d1c6cd7c388a4b \
    https://github.com/swesterfeld/audiowmark/releases/download/0.6.5/audiowmark-0.6.5.tar.zst /src/
RUN cd /src && tar --zstd -xf audiowmark-0.6.5.tar.zst && cd audiowmark-0.6.5 && ./configure && make -j4 \
 && strip src/audiowmark && install -D src/audiowmark /opt/watermark/audiowmark \
 && install -D -m 644 COPYING /opt/watermark/audiowmark-source/COPYING \
 && install -m 644 ../audiowmark-0.6.5.tar.zst /opt/watermark/audiowmark-source/

# What the executors that mark have besides those of the others: the signature (c2pa-python), the watermarks, with their
# dependencies by their sums, and the libraries of audiowmark.
FROM executor AS executor-marking
RUN apt-get update \
 && apt-get install -y --no-install-recommends libfftw3-single3 libsndfile1 libgcrypt20 libzita-resampler1 libmpg123-0t64 \
 && rm -rf /var/lib/apt/lists/*
RUN --mount=type=bind,from=common,source=requirements-marking.txt,target=/tmp/marking.txt \
    --mount=type=bind,from=common,source=requirements-watermark.txt,target=/tmp/watermark.txt \
    pip install --no-cache-dir --require-hashes -r /tmp/marking.txt -r /tmp/watermark.txt
COPY --from=watermark-weights /opt/watermark /opt/watermark
COPY --from=audiowmark /opt/watermark /opt/watermark
ENV WATERMARK_TOOLS="image image-check speech speech-check music"

# The public validator of what is generated with AI, the service content-verify (docs/design/content-marking.md, 6.2): not an
# executor, but the same tools and libraries as those that mark (queve_common.marking.verify, in the package), and so the
# same layers. It gets files of anyone: the limits of its container are in compose.yaml.
FROM executor-marking AS content-verify
USER worker
ENTRYPOINT ["python", "-m", "queve_common.marking.verify"]

FROM executor-marking AS exec-media
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY executors/audio executors/audio
COPY --from=media . executors/media
COPY --from=speech . executors/speech
USER worker
ENTRYPOINT ["python", "-m", "executors", "media", "speech", "audio"]

FROM executor AS exec-documents
RUN apt-get update \
 && apt-get install -y --no-install-recommends pandoc \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pypdfium2==5.15.2
COPY --from=documents . executors/documents
COPY --from=conversion . executors/conversion
USER worker
ENTRYPOINT ["python", "-m", "executors", "documents", "conversion"]

# It marks what the models generate (video.run, music.run, and the images and the audio of the calls and the batches of a
# node; docs/design/content-marking.md, 2.2 and 2.4).
FROM executor-marking AS exec-calls
COPY executors/calls executors/calls
COPY --from=video . executors/video
COPY --from=music . executors/music
USER worker
ENTRYPOINT ["python", "-m", "executors", "calls", "video", "music"]

# Unit tests of the executors (no network), with the real tools of the watermarks (test_watermark_tools.py).
FROM executor-marking AS test
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core pandoc \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pytest==9.2.0 pypdfium2==5.15.2
COPY executors executors
COPY --from=media . executors/media
COPY --from=documents . executors/documents
COPY --from=video . executors/video
COPY --from=music . executors/music
COPY --from=speech . executors/speech
COPY --from=conversion . executors/conversion
COPY tests tests
USER worker
ENTRYPOINT []
CMD ["pytest", "-q", "-p", "no:cacheprovider", "tests"]
