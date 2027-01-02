"""The executor of «speech» for the deferred mode: its steps transcription.run and speech.run, over the base of
queve_common.executors (docs/design/speech-and-images.md, 5). In queve, the image of the executor of the media
(exec-media, worker/Dockerfile) brings it as executors.speech, and runs it with the cut of the audio of media
(transcription.split) and the join of the pieces of speech of the platform (speech.merge); its tests, alone
(queve_common.executors.testing)."""

from . import steps  # noqa: F401  (the steps register themselves on import)
