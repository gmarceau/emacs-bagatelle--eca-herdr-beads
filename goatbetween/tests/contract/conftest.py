"""Layer 2: a real, throwaway hc core on a temporary socket.

The core gets its own HOME, XDG directories and socket in a private
directory under /private/tmp, so the core you use every day is never
touched.  It is stopped and its
files deleted at the end, even when the test fails.  Needs `hc' on PATH
(or $HC).  Warns when `hc --version' differs from the version the
fixtures were recorded with (test/fixtures/hc-version at the repo root).
"""

import shutil
import tempfile
import warnings
from collections.abc import Iterator
from pathlib import Path

import pytest
from plumbum import local

from tests.support import HC, REPO, HcCore

HC_VERSION_FILE = REPO / "test" / "fixtures" / "hc-version"


@pytest.fixture(scope="session", autouse=True)
def require_hc() -> None:
    """Skip the layer when hc is missing; warn when it is not the recorded version."""
    if shutil.which(HC) is None:
        pytest.skip(f"{HC} is not on PATH")
    running = str(local[HC]("--version")).strip()
    recorded = HC_VERSION_FILE.read_text().strip()
    if running != recorded:
        warnings.warn(f"running {running}, but the recorded hc is {recorded}")


@pytest.fixture
def hc_core() -> Iterator[HcCore]:
    """Start a throwaway hc core; stop it and delete its files afterwards."""
    # A Unix socket path must stay under 104 bytes on macOS, so the
    # core's files go in a fresh private directory under /private/tmp.
    root = Path(tempfile.mkdtemp(prefix="hcgb.", dir="/private/tmp"))
    env = {
        "HOME": str(root / "home"),
        "XDG_STATE_HOME": str(root / "state"),
        "XDG_CONFIG_HOME": str(root / "config"),
        "XDG_DATA_HOME": str(root / "data"),
        "HC_SOCKET": str(root / "hc.sock"),
    }
    for name in ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        Path(env[name]).mkdir()
    core = HcCore(socket=env["HC_SOCKET"], env=env)
    try:
        core.hc("server", "start")
        yield core
    finally:
        with local.env(**env):
            local[HC]["server", "stop"].run(retcode=None)
        shutil.rmtree(root, ignore_errors=True)
