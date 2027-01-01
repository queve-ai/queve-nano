"""The executor of «music» for the deferred mode: its step music.run, over the base of queve_common.executors
(docs/design/video-audio.md, 4). In queve, the image of the executor of the calls (exec-calls, worker/Dockerfile)
brings it as executors.music: the core orders its parts, alone (/v1/music) or in the montages of media
(docs/design/video-audio.md, 3.5); its tests, alone (queve_common.executors.testing)."""

from . import steps  # noqa: F401  (the steps register themselves on import)
