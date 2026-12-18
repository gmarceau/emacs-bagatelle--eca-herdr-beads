"""Layer 2: a real, throwaway hc core on a temporary socket.

The core gets its own HOME, XDG directories and socket under /tmp, so
the core you use every day is never touched.  It is stopped and its
files deleted at the end, even when the test fails.  Needs `hc' on PATH
(or $HC).  Warns when `hc --version' differs from the version the
fixtures were recorded with (test/fixtures/hc-version at the repo root).
"""

import json
import os
import shutil
import tempfile
import time
import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from plumbum import local

from tests.conftest import REPO

HC = os.environ.get("HC", "hc")
HC_VERSION_FILE = REPO / "test" / "fixtures" / "hc-version"


@dataclass
class HcCore:
    """A throwaway hc core: its socket and the environment that reaches it."""

    socket: str
    env: dict[str, str]

    def hc(self, *args: str) -> str:
        """Run hc with ARGS against this core and return its output."""
        with local.env(**self.env):
            return str(local[HC][args]())

    def ls(self) -> list[dict[str, Any]]:
        """Return `hc ls --json' as a list of terminals."""
        terminals: list[dict[str, Any]] = json.loads(self.hc("ls", "--json"))["terminals"]
        return terminals


def wait_for[T](probe: Callable[[], T | None], timeout: float = 5.0) -> T:
    """Call PROBE until it returns non-None, for at most TIMEOUT seconds."""
    deadline = time.monotonic() + timeout
    while True:
        value = probe()
        if value is not None:
            return value
        if time.monotonic() > deadline:
            raise TimeoutError(f"gave up after {timeout} s")
        time.sleep(0.1)


@pytest.fixture(scope="session", autouse=True)
def check_hc_version() -> None:
    """Warn when hc is not the version the fixtures were recorded with."""
    if shutil.which(HC) is None:
        pytest.skip(f"{HC} is not on PATH")
    running = str(local[HC]("--version")).strip()
    recorded = HC_VERSION_FILE.read_text().strip()
    if running != recorded:
        warnings.warn(f"running {running}, but the recorded hc is {recorded}")


@pytest.fixture
def hc_core() -> Iterator[HcCore]:
    """Start a throwaway hc core; stop it and delete its files afterwards."""
    root = Path(tempfile.mkdtemp(prefix="goatbetween-")).resolve()
    # A Unix socket path must stay under 104 bytes on macOS: keep it in /tmp.
    socket = tempfile.mktemp(prefix="hcgb.", suffix=".sock", dir="/tmp")
    env = {
        "HOME": str(root / "home"),
        "XDG_STATE_HOME": str(root / "state"),
        "XDG_CONFIG_HOME": str(root / "config"),
        "XDG_DATA_HOME": str(root / "data"),
        "HC_SOCKET": socket,
    }
    for name in ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        Path(env[name]).mkdir(parents=True)
    core = HcCore(socket=socket, env=env)
    core.hc("server", "start")
    try:
        yield core
    finally:
        with local.env(**env):
            local[HC]["server", "stop"].run(retcode=None)
        shutil.rmtree(root, ignore_errors=True)
        Path(socket).unlink(missing_ok=True)
