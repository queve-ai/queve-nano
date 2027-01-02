"""The tests of the documents run twice (scripts/service-dev.sh test): alone, in the standalone mode of the SDK, on the
double of queve (the fixture queve, with the world of alone.py), and installed in queve, with its Governance and its
Distribution (the world of in_queve.py, which imports the portal). What both share is in common.py: a test file is
written once against those names. Each file runs only in one pass: alone, unless it looks at what queve puts around the
service (IN_QUEVE: the real Governance, its jobs, its audit, its models), and then only installed."""

import importlib.util
from pathlib import Path

INSTALLED = importlib.util.find_spec("projects") is not None

# The files that need queve itself, and why (docs/service-development-guide.md, 8: test_experts_api.py,
# test_context_callers.py and test_addresses.py run alone now, but their tests marked in_queve; the rules of a batch
# without the queue, test_batch_rules.py).
IN_QUEVE: dict[str, str] = {
    "test_chat_window.py": "the jobs of the chat window in the real queue (with those of test_batch.py)",
    "test_services.py": "the catalog of the services of queve (projects.services)",
    "test_served.py": "the models served by the door with the keys of queve and their usage",
    "test_member_experts.py": "the members that enter and leave the real Governance, with its events",
    "test_part_sequences.py": "the sequences of the parts in the real queue (jobs/tests/sequences.py)",
    "test_restore_check.py": "the command restore_census of the portal and its keys of the data",
    "test_assistants.py": "the quota and the usage of queve (projects.quota, usage) and its service cards",
    "test_batch.py": "the batches in the real queue of queve: its parts, workers, notices, storage and prices",
    "test_batch_openapi.py": "a batch by the API of the jobs of queve, against its OpenAPI, in the real queue",
    "test_e2e_command.py": "the command documents_e2e with the command e2e_project of the Governance",
}

from .common import *  # noqa: E402, F403 (its fixtures and its helpers, which the tests import from here)

if INSTALLED:
    from .in_queve import *  # noqa: F403
else:
    from .alone import *  # noqa: F403


def pytest_configure(config):
    config.addinivalue_line("markers", "in_queve(why): a test of a file alone that needs queve itself: it runs only "
                                       "installed (docs/service-development-guide.md, 8)")


def pytest_ignore_collect(collection_path, config):
    # Installed, every file is collected: the files of IN_QUEVE, and the tests marked in_queve of the others.
    if INSTALLED or collection_path.suffix != ".py" or not collection_path.name.startswith("test_"):
        return None
    return True if collection_path.name in IN_QUEVE else None


HERE = Path(__file__).parent


def pytest_collection_modifyitems(config, items):
    # Only those of this folder: the hook sees every item, also the checks of queve of the installed pass.
    def needs_queve(item) -> bool:
        return item.path.name in IN_QUEVE or item.get_closest_marker("in_queve") is not None

    keep = [item for item in items if item.path.parent != HERE or needs_queve(item) == INSTALLED]
    if len(keep) != len(items):
        config.hook.pytest_deselected(items=[item for item in items if item not in keep])
        items[:] = keep
