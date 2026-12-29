"""Fixtures for testing the extensionless ``hcs`` script (skills/eca-herdr/hcs at the repo root).

The script has no ``.py`` suffix, so it can't be imported the normal way;
``SourceFileLoader`` executes it as a fresh module per test instead. An
autouse fixture then points ``$HOME`` at a temporary directory, so tests never
touch the real ``~/.config`` (Herdr view, hc templates), and unsets
``$HC_TERMINAL_ID`` so a run inside a Herdr tab sees no caller address.
"""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType

import pytest

from tests.support import HCS


@pytest.fixture
def hcs() -> ModuleType:
    """A freshly executed hcs module per test, named 'hcs' so main() doesn't run."""
    loader = SourceFileLoader("hcs", str(HCS))
    spec = importlib.util.spec_from_loader("hcs", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    cached = sys.dont_write_bytecode  # don't drop __pycache__/ beside the script
    sys.dont_write_bytecode = True
    try:
        loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = cached
    return module


@pytest.fixture(autouse=True)
def isolated_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate hcs from the real home and the caller's hc address: $HOME is
    tmp_path, and $HC_TERMINAL_ID is unset (tests that need it set it)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
