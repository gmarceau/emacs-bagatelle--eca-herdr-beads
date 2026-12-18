"""Helpers shared by the goatbetween's tests.

Kept out of the conftest.py files, which pytest loads as plugins and
which should not be imported by hand.
"""

import base64
import json
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from plumbum import local

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent.parent
HC = os.environ.get("HC", "hc")
# The console script, installed next to the Python that runs the tests.
GOATBETWEEN = str(Path(sys.executable).parent / "eca-herdr-goatbetween")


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

    def answer_json(self, match: str, obj: object) -> None:
        """Answer `obj` as a goatbetween entry point does: a base64 JSON string."""
        encoded = base64.b64encode(json.dumps(obj).encode()).decode("ascii")
        self.answer(match, f'"{encoded}"')

    def answer_chat(self, title: str | None, status: str = "idle") -> None:
        """Answer, from now on, as Emacs with the one chat c1.

        Its title is `title` and its ECA status `status`; a `title` of None
        means its buffer is gone.
        """
        self.reset()
        self.answer_json("goatbetween-attach", {"chat_id": "c1"})
        self.answer_json("goatbetween-status",
                         {"live": False} if title is None
                         else {"live": True, "title": title, "status": status})

    def reset(self) -> None:
        """Forget every answer given so far."""
        self.answers_file.write_text("[]")

    def calls(self) -> list[list[str]]:
        """Return the arguments of each call so far."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@dataclass(frozen=True)
class Terminal:
    """A terminal as `hc ls --json` lists it: the fields the tests read."""

    address: str
    name: str | None
    agent: str | None
    status: str | None

    @classmethod
    def of(cls, obj: dict[str, Any]) -> "Terminal":
        """Return the terminal `hc ls --json` describes as `obj`."""
        return cls(obj["address"], obj.get("name"), obj.get("agent"), obj.get("status"))


@dataclass
class HcCore:
    """A throwaway hc core: its socket and the environment that reaches it."""

    socket: str
    env: dict[str, str]

    def hc(self, *args: str) -> str:
        """Run hc with ARGS against this core and return its output."""
        with local.env(**self.env):
            return str(local[HC][args]())

    def ls(self) -> list[Terminal]:
        """Return the live terminals, as `hc ls --json` lists them."""
        return [Terminal.of(t) for t in json.loads(self.hc("ls", "--json"))["terminals"]]

    def find(self, name: str, status: str, agent: str = "eca") -> Terminal | None:
        """Return the terminal `name` if hc ls lists it as `agent` with `status`."""
        return next((t for t in self.ls()
                     if t.name == name and t.agent == agent and t.status == status), None)

    def gone(self, name: str) -> Literal[True] | None:
        """Return True once hc ls no longer lists the terminal `name`, else None."""
        return None if any(t.name == name for t in self.ls()) else True

    def get(self, terminal: str) -> dict[str, Any]:
        """Return `hc get --json` of `terminal`."""
        obj: dict[str, Any] = json.loads(self.hc("get", "--json", terminal))
        return obj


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
