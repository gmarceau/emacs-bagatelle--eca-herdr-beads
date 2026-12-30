"""Fixtures shared by every layer of the goatbetween's tests."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path  # pytest's tmp_path, which the tmp fixture wraps

import pytest
from plumbum import LocalPath, colors, local

from tests.support import HC, TESTS, FakeEmacsclient, HcCore


@pytest.fixture
def tmp(tmp_path: Path) -> LocalPath:
    """pytest's `tmp_path`, as a plumbum path."""
    return local.path(str(tmp_path))


@pytest.fixture(autouse=True)
def no_color(monkeypatch: pytest.MonkeyPatch) -> None:
    """No colors in what the tests read, whatever terminal runs them
    (plumbum picks them once, at import, from stdout)."""
    monkeypatch.setattr(colors, "use_color", 0)


@pytest.fixture
def fake_emacsclient(
    tmp: LocalPath, monkeypatch: pytest.MonkeyPatch
) -> Iterator[FakeEmacsclient]:
    """A fake emacsclient that records its calls and serves scripted answers.

    Its settings go through the environment, so a program the test starts
    (even inside an hc terminal, given that environment) sees them too.
    """
    fake = FakeEmacsclient(
        path=str(TESTS / "fake-emacsclient"),
        log=tmp / "emacsclient-calls.jsonl",
        answers_file=tmp / "emacsclient-answers.json",
    )
    fake.reset()
    settings = fake.env()
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    # plumbum keeps its own copy of the environment, taken at import.
    with local.env(**settings):
        yield fake


@contextmanager
def throwaway_core(**extra_env: str) -> Iterator[HcCore]:
    """Start a throwaway hc core, with EXTRA_ENV in its environment.

    The core gets its own HOME, XDG directories and socket in a private
    directory under /private/tmp, so the core you use every day is never
    touched.  It is stopped and its files deleted at the end, even when
    the code using it fails.
    """
    # A Unix socket path must stay under 104 bytes on macOS, so the
    # core's files go in a fresh private directory under /private/tmp.
    root = local.path(tempfile.mkdtemp(prefix="hcgb.", dir="/private/tmp"))
    env = {
        "HOME": str(root / "home"),
        "XDG_STATE_HOME": str(root / "state"),
        "XDG_CONFIG_HOME": str(root / "config"),
        "XDG_DATA_HOME": str(root / "data"),
        "HC_SOCKET": str(root / "hc.sock"),
        # hc types into a new herdr tab once its output was still this long,
        # or after 10 s. By default 800 ms, which one polling every 0.2 s
        # never is: each test that sends would wait those 10 s.
        "HC_SETTLE_MS": "100",
        **extra_env,
    }
    for name in ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        local.path(env[name]).mkdir()
    core = HcCore(socket=env["HC_SOCKET"], env=env)
    try:
        core.hc("server", "start")
        yield core
    finally:
        with local.env(**env):
            local[HC]["server", "stop"].run(retcode=None)
        shutil.rmtree(str(root), ignore_errors=True)


@pytest.fixture
def hc_core() -> Iterator[HcCore]:
    """Start a throwaway hc core (`throwaway_core`); stop it and delete its files afterwards."""
    with throwaway_core() as core:
        yield core
