"""Helpers shared by the goatbetween's tests.

Kept out of the conftest.py files, which pytest loads as plugins and
which should not be imported by hand.
"""

import base64
import json
import os
import shlex
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from plumbum import ProcessExecutionError, local

from eca_herdr_goatbetween import config
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.osc import report

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent.parent
HC = os.environ.get("HC", "hc")
# The goatbetween's settings as shipped (config/default.yml), and local.yml
# when there is one.
SETTINGS = config.load().goatbetween
ATTACH_TIMEOUT = SETTINGS.attach_timeout
# hcs's settings as shipped.
HCS_SETTINGS = config.load().hcs
HC_TIMEOUT = SETTINGS.hc_timeout


def emacs(client: str = "emacsclient", socket: str | None = None,
          timeout: float = SETTINGS.emacs_timeout) -> Emacs:
    """An Emacs with the shipped emacs_timeout unless `timeout` is given."""
    return Emacs(client, socket, timeout=timeout)
# This checkout's eca-herdr skill: the prelude hcs writes into every
# template, the body after its frontmatter.
SKILL = REPO / "skills" / "eca-herdr"
PRELUDE = SKILL / "prelude.md"
# The console scripts of this checkout, installed (editable) next to the
# Python that runs the tests: never the ones on PATH.
GOATBETWEEN = str(Path(sys.executable).parent / "eca-herdr-goatbetween")
HCS = Path(sys.executable).parent / "hcs"


def env_flag(name: str) -> bool:
    """Return whether the environment variable NAME is 1."""
    return os.environ.get(name) == "1"


def b64_json(obj: object) -> str:
    """Return `obj` as a goatbetween entry point prints it: a base64 JSON string."""
    return '"' + base64.b64encode(json.dumps(obj).encode()).decode("ascii") + '"'


def answer(match: str, obj: object, then: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return one answer of the fake Emacs, in the answers file's format:
    `obj` as an entry point prints it, then the answers `then` if given."""
    given: dict[str, Any] = {"match": match, "stdout": b64_json(obj)}
    if then is not None:
        given["then"] = then
    return given


# The fake Emacs's answers once chat c1's buffer is gone.
GONE = [answer("goatbetween-attach", {"chat_id": "c1"}),
        answer("goatbetween-close", {"closed": False}),
        answer("goatbetween-status", {"live": False})]


@dataclass
class FakeEmacsclient:
    """The fake emacsclient: its path, the calls it got, the answers it gives."""

    path: str
    log: Path
    answers_file: Path

    def answer(self, match: str, stdout: str, exit: int = 0, stderr: str = "",
               then: list[dict[str, Any]] | None = None, sleep: float = 0) -> None:
        """Answer STDOUT and STDERR, and exit EXIT, to an -e expression containing MATCH.

        With THEN, giving this answer replaces all answers with THEN.
        With SLEEP, answer that many seconds late.
        """
        answers = json.loads(self.answers_file.read_text())
        answer: dict[str, Any] = {"match": match, "stdout": stdout, "stderr": stderr,
                                  "exit": exit, "sleep": sleep}
        if then is not None:
            answer["then"] = then
        answers.append(answer)
        self.answers_file.write_text(json.dumps(answers))

    def answer_json(self, match: str, obj: object,
                    then: list[dict[str, Any]] | None = None, sleep: float = 0) -> None:
        """Answer `obj` as a goatbetween entry point does: a base64 JSON string."""
        self.answer(match, b64_json(obj), then=then, sleep=sleep)

    def set_answers(self, answers: list[dict[str, Any]]) -> None:
        """Replace all answers with `answers`, in the answers file's format."""
        self.answers_file.write_text(json.dumps(answers))

    def answer_chat(self, title: str | None, status: str = "idle", turns: int = 0) -> None:
        """Answer, from now on, as Emacs with the one chat c1.

        Its title is `title`, its ECA status `status`, and it finished
        `turns` turns; a `title` of None means its buffer is gone.  A
        submit is queued unless the chat is idle; a stop stops a chat
        that is not idle; a close kills a live chat's buffer.
        """
        self.reset()
        self.answer_json("goatbetween-attach", {"chat_id": "c1"})
        self.answer_json("goatbetween-submit", {"queued": status != "idle"})
        self.answer_json("goatbetween-stop", {"stopped": status != "idle"})
        self.answer_json("goatbetween-close", {"closed": title is not None}, then=GONE)
        self.answer_json("goatbetween-status",
                         {"live": False} if title is None
                         else {"live": True, "title": title, "status": status,
                               "turns": turns})

    def reset(self) -> None:
        """Forget every answer given so far."""
        self.answers_file.write_text("[]")

    def submitted(self) -> list[str]:
        """Return the texts goatbetween-submit got so far, decoded."""
        return [base64.b64decode(call[-1].split('"')[3]).decode("utf-8")
                for call in self.calls() if "goatbetween-submit" in call[-1]]

    def called(self, name: str) -> int:
        """Return how many times the entry point goatbetween-`name` was called."""
        return sum(f"goatbetween-{name} " in call[-1] for call in self.calls())

    def polled(self) -> bool:
        """Return whether goatbetween-status was called yet."""
        return any("goatbetween-status" in call[-1] for call in self.calls())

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

    def send(self, *args: str, timeout: float = 10) -> dict[str, Any]:
        """Run `hc send --json ARGS`, retrying while the target is still starting.

        hc can refuse to type into a terminal whose output has not
        settled since it started.
        """
        deadline = time.monotonic() + timeout
        while True:
            try:
                obj: dict[str, Any] = json.loads(self.hc("send", "--json", *args))
                return obj
            except ProcessExecutionError as err:
                if "still starting" not in str(err.stderr) or time.monotonic() > deadline:
                    raise
                time.sleep(0.2)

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

    def add_template(self, name: str, *command: str, body: str = "") -> None:
        """Give this core the template `name`, with `body`, that runs `command`.

        The core runs a template's command with a shell, so each word is quoted.
        """
        templates = Path(self.env["XDG_CONFIG_HOME"]) / "herdr-core" / "templates"
        templates.mkdir(parents=True, exist_ok=True)
        (templates / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: test template {name}\n"
            f"command: {shlex.join(command)}\n---\n{body}")

    def as_terminal(self, address: str) -> "HcCore":
        """Return hc as run from inside the terminal `address`."""
        return HcCore(self.socket, {**self.env, "HC_TERMINAL_ID": address,
                                    "HC_TERMINAL_SOCKET": self.socket})


# A herdr tab that reports `argv[1]` (an OSC 7501 report, so that the core tags
# its sends) and appends what is typed into it to the file `argv[2]`.
LOGGER = """
import os, sys, tty
sys.stdout.write(sys.argv[1]); sys.stdout.flush()
tty.setraw(0)
with open(sys.argv[2], "ab") as log:
    while chunk := os.read(0, 4096):
        log.write(chunk); log.flush()
"""


def lead_tab(hc_core: HcCore, log: Path) -> tuple[str, HcCore]:
    """Start a herdr tab named lead that logs what it gets to `log`, as an agent would.

    Return its address and hc as run from inside it.
    """
    address = str(json.loads(hc_core.hc(
        "run", "--bg", "--json", "--name", "lead", sys.executable, "-c", LOGGER,
        report("working", app="claude"), str(log)))["address"])
    wait_until(lambda: bool(hc_core.get(address).get("status")), timeout=10)
    return address, hc_core.as_terminal(address)


def first_message(lead: str, body: str, task: str) -> str:
    """Return a template's first message as hc types it for the caller `lead`:
    the body, then the task, in hc's envelope naming the caller."""
    return (f'<hc from="{lead} lead" reach="hc send {lead} when done or stuck">'
            f"{body.strip()}\n\n{task}</hc>")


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


def wait_until(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    """Call CONDITION until it is true, for at most TIMEOUT seconds."""
    wait_for(lambda: True if condition() else None, timeout)


class Background[T]:
    """A call running on its own thread, such as an `hc send --wait`."""

    def __init__(self, call: Callable[[], T]) -> None:
        self.value: T | None = None
        self.began = time.monotonic()
        self.took = 0.0
        self.thread = threading.Thread(target=self.run, args=(call,))
        self.thread.start()

    def run(self, call: Callable[[], T]) -> None:
        """Make the call; keep its value and how long it took."""
        self.value = call()
        self.took = time.monotonic() - self.began

    def running(self) -> bool:
        """Return whether the call has not returned yet."""
        return self.thread.is_alive()

    def result(self, timeout: float = 15) -> T:
        """Wait for the call, at most TIMEOUT seconds, and return its value."""
        self.thread.join(timeout)
        if self.value is None:
            raise TimeoutError(f"the call did not return within {timeout} s")
        return self.value
