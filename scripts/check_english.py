#!/usr/bin/env python3
"""Fail if a tracked text file looks like Spanish instead of English.

A line fails if it has a letter or mark that English does not use, or several
common Spanish words. Test data (tests/**/data/) and the translations of the
interface are excluded.
"""

import re
import subprocess
import sys
from pathlib import Path

LETTERS = re.compile("[\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1\u00bf\u00a1]", re.IGNORECASE)
# At most three words per line, so that this file passes its own check.
WORDS = frozenset(
    """
    al como con
    cuando de del
    desde donde el
    en entre es
    esta este hasta
    la las lo
    los para pero
    por que se
    sin sobre son
    su sus un
    una y
    """.split()  # noqa: SIM905
)
MIN_WORDS = 4
EXCLUDED = re.compile(
    r"tests/(.*/)?data/|editions/(web-admin/python/nano_web|models-api/caddy)/locale/"
    # The AI services: the translations; the tests, that read the interface in Spanish; and below,
    # what the models are asked, that was measured in Spanish, and what reads documents in Spanish.
    r"|ai-services/(.*/)?(locale|tests?)/|ai-services/.*\.test\.tsx?$"
    r"|ai-services/docker/chat/translations-es\.json$"
    r"|ai-services/services/documents/(notebook_prompts|prompts|service|textproc|notebooks|probes)\.py$"
    r"|ai-services/services/documents/(processor|views_chat|agent|analysis|bibliography|repeals)\.py$"
    r"|ai-services/services/documents/(api/schema|batch/(result|document|order))\.py$"
    r"|ai-services/services/(agentplugins/platform|media/(executor/montage|conf|create))\.py$"
    r"|ai-services/packages/queve-common/queve_common/(figures|(model_doubles|calibration)/\w+)\.py$"
    r"|ai-services/packages/queve-service-sdk/queve_service/model_contract\.py$"
    r"|ai-services/gpu-services/conversion/executor/(figures|convert|pages)\.py$"
    r"|ai-services/(config/chat/librechat\.yaml|frontend/ui-kit/src/credits\.json)$"
    r"|ai-services/frontend/src/container/LanguageSelect\.tsx$"
    r"|ai-services/services/documents/frontend/src/notebook/materials\.tsx$"
)


def is_spanish(line: str) -> bool:
    words = set(re.findall(r"[a-z]+", line.lower()))
    return bool(LETTERS.search(line)) or len(words & WORDS) >= MIN_WORDS


def main() -> int:
    names = sys.argv[1:]
    if not names:
        listing = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True)
        names = [name for name in listing.stdout.decode().split("\0") if name]
    problems = []
    for name in names:
        path = Path(name)
        if EXCLUDED.match(name) or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # a binary file
        problems += [
            f"{name}:{number}: not in English"
            for number, line in enumerate(text.splitlines(), start=1)
            if is_spanish(line)
        ]
    print("\n".join(problems) or "Everything is in English.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
