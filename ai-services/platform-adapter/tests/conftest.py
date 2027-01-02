"""Each file of tests in one process of pytest-xdist: those of a file share a container (and its database), which takes seconds to start."""

import pytest


def pytest_collection_modifyitems(config, items):
    if config.pluginmanager.hasplugin("xdist"):
        for item in items:
            item.add_marker(pytest.mark.xdist_group(item.path.stem))
