"""What the image has of its release: see the Dockerfile."""

import sys
from pathlib import Path

SHARE = Path(sys.prefix) / "share" / "queve-nano"
LLAMA_CPP_GPU = (
    "ghcr.io/ggml-org/llama.cpp:server-cuda-b13642"
    "@sha256:e9f4ea45636bff0fee09f1f922ad8fdf8a23ed89ceb473ef3621a133cde1912c"
)
