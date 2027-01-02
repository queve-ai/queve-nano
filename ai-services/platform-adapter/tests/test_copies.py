"""The orders of the copy of the services on another platform (docs/development/ai-services/README.md)."""
import re
from pathlib import Path

import yaml

REPOSITORY = Path(__file__).resolve().parents[2]
DESIGN = REPOSITORY.parent / "docs/development/ai-services/README.md"


def test_the_copy_does_not_stay_in_the_log_of_docker():
    """Docker writes in its log what a container started with `run` gives: the whole copy, readable, on the disk of Docker."""
    section = DESIGN.read_text().split("### Copies, without queve-nano")[1].split("\n## ")[0]
    orders = [line for line in section.splitlines() if " tar " in line and "-cf -" in line]
    assert len(orders) == 3
    assert re.search(r'^K="\$C -f platform-adapter/container/copy\.yaml"$', section, re.M)
    changes = yaml.safe_load((REPOSITORY / "platform-adapter/container/copy.yaml").read_text())["services"]
    for order in orders:
        service = re.search(r"-T (?:--entrypoint tar )?(\w+) ", order)[1]
        assert order.startswith("$K run "), order
        assert changes[service] == {"logging": {"driver": "none"}}
