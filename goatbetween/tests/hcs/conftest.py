"""Fixtures for testing hcs (the module eca_herdr_goatbetween.hcs).

The ``hcs`` fixture executes the module afresh per test, so no test sees
another's changes to its globals. An autouse fixture then points ``$HOME``
at a temporary directory, so tests never touch the real ``~/.config``
(Herdr view, hc templates), and unsets ``$HC_TERMINAL_ID`` so a run inside
a herdr tab sees no caller address.

The ``launches`` and ``finishes`` fixtures stub hcs.launch and hcs.finish to
record main's calls; ``launch_env`` answers what a launch asks the outside.
"""

import importlib.util
from collections.abc import Collection, Iterable
from pathlib import Path
from types import ModuleType

import pytest

from eca_herdr_goatbetween import bd, herdr
from tests.support import FinishCall, LaunchCall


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


@pytest.fixture
def launches(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> list[LaunchCall]:
    """hcs.launch stubbed to start nothing; the calls main makes to it, in order."""
    calls: list[LaunchCall] = []

    def launch(beads: list[str], cwd: str, given: dict[str, str], on: str | None = None,
               name: str | None = None, *, settings: object) -> None:
        calls.append(LaunchCall(list(beads), cwd, given, on, name))

    monkeypatch.setattr(hcs, "launch", launch)
    return calls


@pytest.fixture
def finishes(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> list[FinishCall]:
    """hcs.finish stubbed to close nothing; the calls main makes to it, in order."""
    calls: list[FinishCall] = []

    def finish(terminals: Iterable[str], force: bool = False,
               optional: Collection[str] = (), layout_timeout: float = 30) -> None:
        calls.append(FinishCall(list(terminals), force, set(optional)))

    monkeypatch.setattr(hcs, "finish", finish)
    return calls


@pytest.fixture
def launch_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """What a launch asks the outside, answered without anyone: the caller is
    t9, bd shows each bead with its id alone and claims anything, and every
    herdr tab goes to space s1. A test replaces what it looks at."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    monkeypatch.setattr(bd, "read_bead", lambda cwd, bead: bd.Bead(id=bead))
    monkeypatch.setattr(bd, "claim", lambda cwd, bead, timeout: None)
    monkeypatch.setattr(herdr, "space", lambda cwd, on, timeout: "s1")
