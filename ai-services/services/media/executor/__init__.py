"""The executor of media (docs/design/video-audio.md, 3.5; docs/service-development-guide.md, 12): the steps of its jobs
that no engine does, over the base of queve_common.executors, without anything of worker/ nor of the other executors:

- steps    transcription.split, the audio of a transcription cut in its silences;
- montage  video.split and music.split, the review of a request with an LLM, and video.merge and music.merge, the
           montage with ffmpeg and its marks of synthetic content.

The image exec-media brings it as executors.media (worker/Dockerfile, the build context "media"), with speech.merge of the
platform (worker/executors/audio) and the executor of gpu-services/speech. Importing it registers its steps."""

from . import montage, steps  # noqa: F401
