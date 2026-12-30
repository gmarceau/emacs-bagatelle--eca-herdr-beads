"""Smoke tests: hcs executes as a module and exposes its core globals."""

import os
from pathlib import Path
from types import ModuleType


def test_module_loads_as_hcs(hcs: ModuleType) -> None:
    """The script executes as a module named 'hcs' (its __main__ guard stays inert)."""
    assert hcs.__name__ == "hcs"


def test_home_is_isolated(tmp_path: Path) -> None:
    """HOME is patched to the test's tmp dir."""
    assert os.environ["HOME"] == str(tmp_path)


def test_no_state_dir(hcs: ModuleType) -> None:
    """hcs keeps no state of its own: the herdr tab (name, template, labels) is it."""
    assert not hasattr(hcs, "STATE_DIR")
