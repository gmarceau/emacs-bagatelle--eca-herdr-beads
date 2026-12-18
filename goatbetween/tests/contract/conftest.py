"""Layer 2: a real, throwaway hc core (the `hc_core` fixture of
tests/conftest.py), still with the fake emacsclient.

Needs `hc' on PATH (or $HC).  Warns when `hc --version' differs from the
version the fixtures were recorded with (test/fixtures/hc-version at the
repo root).
"""

import shutil
import warnings

import pytest
from plumbum import local

from tests.support import HC, REPO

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
