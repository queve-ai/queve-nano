"""python -m queve_common.marking <order> (docs/design/content-marking.md):

    proxy                  the marking proxy of a GPU service (proxy.py), with its settings in the environment
    check <chain.pem>      whether the leaf of a chain may sign manifests of C2PA (certs.py): its problems, or nothing
    mark <file> <model>    mark a file in place, with the signer of the environment (by hand, to try it)
    read <file> [<anchors.pem>]   what its manifest says, checked against the anchors given
    find <file> [music]    whether it has the watermark of queve (watermark/), also cut or encoded again; the images of
                           the executors have the tools (exec-media). A PCM, 16 bits at 24 kHz, with the suffix .pcm
    tsa-double             the time-stamping authority of tests of cpu and sim (tsa_double.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    order, args = argv[0], argv[1:]
    if order == "proxy":
        from .proxy import main as proxy

        proxy()
        return 0
    if order == "tsa-double" and not args:
        from .tsa_double import main as authority

        authority()
        return 0
    if order == "check" and len(args) == 1:
        from .certs import leaf_problems, load_chain

        problems = leaf_problems(load_chain(Path(args[0]).read_bytes())[0])
        for problem in problems:
            print(f"{args[0]}: {problem}", file=sys.stderr)
        return 1 if problems else 0
    if order == "mark" and len(args) == 2:
        from . import Origin, mark_file

        print("marked" if mark_file(Path(args[0]), Origin(args[1])) else "as it was (off, unsupported or marked)")
        return 0
    if order == "read" and len(args) in (1, 2):
        from . import read

        anchors = Path(args[1]).read_text() if len(args) == 2 else None
        reading = read(Path(args[0]).read_bytes(), anchors=anchors)
        print(json.dumps({"state": reading.state, "queve": reading.ours, "created": reading.action,
                          "watermarked": reading.watermarked, "failures": reading.failures}, indent=1, ensure_ascii=False))
        return 0 if reading.state else 1
    if order == "find" and (len(args) == 1 or args[1:] == ["music"]):
        from . import mime_of, watermark

        path = Path(args[0])
        data, suffix = path.read_bytes(), path.suffix.lower()
        mime = "audio/pcm" if suffix == ".pcm" else mime_of(data) or ("audio/ogg" if data[:4] == b"OggS" else "audio/aac")
        found = watermark.find(data, mime, args[1] if len(args) == 2 else None, anywhere=True)
        print("watermarked by queve" if found else "without the watermark of queve")
        return 0 if found else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
