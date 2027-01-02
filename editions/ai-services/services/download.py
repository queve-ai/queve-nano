"""The model that writes the formulas of a document, which the image of docling does not have."""

import pathlib
import socket

REPOSITORY = "docling-project/CodeFormulaV2"
REVISION = "ecedbe111d15c2dc60bfd4a823cbe80127b58af4"
done = pathlib.Path("/models/.revision")
if not done.exists() or done.read_text() != REVISION:
    try:
        socket.create_connection(("huggingface.co", 443), timeout=3).close()  # said at once
        from huggingface_hub import snapshot_download

        snapshot_download(REPOSITORY, revision=REVISION, local_dir="/models")
        done.write_text(REVISION)
    except Exception as problem:  # the rest of the converter works without it
        print(f"Without the model of the formulas: {type(problem).__name__}")
