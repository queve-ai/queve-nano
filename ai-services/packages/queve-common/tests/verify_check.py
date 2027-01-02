"""The check of the public validator in its own process, as the service starts it, with the doubles of the tools of the
watermark (queve_common.marking.testing), and what a hostile file could make it do (test_verify.py): the name of the file
says it."""

import os
import subprocess
import sys
import time
from pathlib import Path

from queve_common.marking.testing import use_test_watermark
from queve_common.marking.verify import check

if __name__ == "__main__":
    way = os.environ.get("CONTENT_VERIFY_TEST_WAY", "")
    if way == "stuck":              # it says who signed, starts another process and never ends
        check.limit()
        check.say(manifest=check.manifest_of(Path(sys.argv[1]), sys.argv[2]))
        child = subprocess.Popen(["sleep", "300"])
        Path(os.environ["CONTENT_VERIFY_TEST_PID"]).write_text(str(child.pid))
        time.sleep(300)
    if way == "dies":
        os.kill(os.getpid(), 11)
    if way == "lies":               # what a process taken by a file could write
        print('{"manifest": {"state": "<b>", "signer": "x"}, "watermark": "<script>"}\nnot json\n[1]\n' + "a" * 200_000)
        sys.exit(0)
    use_test_watermark(Path(os.environ["WATERMARK_DIR"]))
    sys.exit(check.main(sys.argv[1:]))
