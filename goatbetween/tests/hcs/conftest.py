"""Fixtures for testing hcs (the module eca_herdr_goatbetween.hcs).

The ``hcs`` fixture executes the module afresh per test, so no test sees
another's changes to its globals. An autouse fixture then points ``$HOME``
at a temporary directory, so tests never touch the real ``~/.config``
(Herdr view, hc templates), and unsets ``$HC_TERMINAL_ID`` so a run inside
a herdr tab sees no caller address.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest


@pytest.fixture
def hcs() -> ModuleType:
    """A freshly executed hcs module per test, apart from the imported one,
    named 'hcs' so main() doesn't run."""
    found = importlib.util.find_spec("eca_herdr_goatbetween.hcs")
    assert found is not None and found.origin is not None
    spec = importlib.util.spec_from_file_location("hcs", found.origin)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def isolated_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate hcs from the real home and the caller's hc address: $HOME is
    tmp_path, and $HC_TERMINAL_ID is unset (tests that need it set it)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
