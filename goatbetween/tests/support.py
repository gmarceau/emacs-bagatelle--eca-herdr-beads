"""Helpers shared by the goatbetween's tests.

Kept out of the conftest.py files, which pytest loads as plugins and
which should not be imported by hand.
"""

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from plumbum import local

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent.parent
HC = os.environ.get("HC", "hc")


def env_flag(name: str) -> bool:
    """Return whether the environment variable NAME is 1."""
    return os.environ.get(name) == "1"


@dataclass
class FakeEmacsclient:
    """The fake emacsclient: its path, the calls it got, the answers it gives."""

    path: str
    log: Path
    answers_file: Path

    def answer(self, match: str, stdout: str, exit: int = 0, stderr: str = "") -> None:
        """Answer STDOUT and STDERR, and exit EXIT, to an -e expression containing MATCH."""
        answers = json.loads(self.answers_file.read_text())
        answers.append({"match": match, "stdout": stdout, "stderr": stderr, "exit": exit})
        self.answers_file.write_text(json.dumps(answers))

    def calls(self) -> list[list[str]]:
        """Return the arguments of each call so far."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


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
