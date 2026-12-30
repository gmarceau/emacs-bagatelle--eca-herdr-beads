"""Layer 3: a real Emacs daemon and a real hc core, opt-in with ECA_HERDR_LIVE=1.

The daemon is $EMACS (default emacs) with -Q, its own HOME and
user-emacs-directory, and a server socket under /private/tmp, so the
Emacs you use every day is never touched.  It loads
bagatelle--eca-herdr-beads-goatbetween.el from this repo and, as ECA,
the fake chat in fake-eca/ (no ECA server, no model).  It is stopped
(killed if it does not stop) and its files deleted at the end, also
when it fails to start.
"""

import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from plumbum import local

from eca_herdr_goatbetween.emacs import Emacs
from tests.support import HC, REPO, emacs, env_flag

FAKE_ECA = local.path(__file__).resolve().parent / "fake-eca"


@pytest.fixture(autouse=True)
def skip_unless_live() -> None:
    """Skip unless ECA_HERDR_LIVE=1 (task integration-test) and hc is on PATH."""
    if not env_flag("ECA_HERDR_LIVE"):
        pytest.skip("live tests run only with ECA_HERDR_LIVE=1 (task integration-test)")
    if shutil.which(HC) is None:
        pytest.skip(f"{HC} is not on PATH")


@contextmanager
def throwaway_emacs(*loads: str, **extra_env: str) -> Iterator[Emacs]:
    """Start a throwaway Emacs daemon with the goatbetween file and the fake ECA loaded.

    LOADS are more `-l` arguments, loaded after them; EXTRA_ENV goes in
    the daemon's environment.
    """
    # Emacs wants its socket in a directory that only we can open, and
    # not under a symlink (/tmp is one on macOS); the path must also stay
    # under 104 bytes.
    root = local.path(tempfile.mkdtemp(prefix="emgb.", dir="/private/tmp"))
    socket = str(root / "server")
    daemon: subprocess.Popen[bytes] | None = None
    try:
        (root / "home").mkdir()
        daemon = subprocess.Popen(
            [os.environ.get("EMACS", "emacs"), "-Q", f"--fg-daemon={socket}",
             "--eval",
             f'(setq user-emacs-directory "{root}/emacs.d/" package-user-dir "{root}/elpa")',
             "-L", str(REPO), "-L", str(REPO / "test"), "-L", str(FAKE_ECA),
             "-l", "eca-chat", "-l", "bagatelle--eca-herdr-beads-goatbetween",
             *[arg for load in loads for arg in ("-l", load)]],
            env={"HOME": str(root / "home"), "PATH": os.environ.get("PATH", ""),
                 **extra_env},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 10
        while not local.path(socket).exists():
            if daemon.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("the Emacs daemon did not start")
            time.sleep(0.1)
        yield emacs(socket=socket)
    finally:
        if daemon is not None:
            daemon.terminate()
            try:
                daemon.wait(timeout=10)
            except subprocess.TimeoutExpired:
                daemon.kill()
                daemon.wait()
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def emacs_daemon() -> Iterator[Emacs]:
    """Start a throwaway Emacs daemon with the goatbetween file loaded."""
    with throwaway_emacs() as emacs:
        yield emacs
