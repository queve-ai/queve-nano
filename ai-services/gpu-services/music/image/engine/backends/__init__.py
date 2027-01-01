"""The backends of the engine of music: each one loads one model and turns a checked request into a file
(docs/design/video-audio.md, 3.3). They run in the child process of the runner (queve_common.engines.runner), never
in the HTTP server, so that a cancellation can stop them at once.

A backend has:
  task: "music";
  __init__(settings): loads the model (it may take minutes);
  generate(request, out_dir, progress) -> dict: writes the file to out_dir and returns
      {"file": <name>, "seconds": <duration>, ...}; progress(x) with x from 0 to 1.
It raises EngineError for an outcome that a retry would not fix ("invalid", "nan"); any other exception is a failure
the worker may retry (a lack of memory is reported as "oom").
"""
