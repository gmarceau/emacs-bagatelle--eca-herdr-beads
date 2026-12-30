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
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any, Literal

import pydash as py_
from plumbum import LocalPath, ProcessExecutionError, local

from eca_herdr_goatbetween import config, herdr
from eca_herdr_goatbetween.chat import Chats, ChatState
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.osc import report
from eca_herdr_goatbetween.state import Goatbetween

TESTS = local.path(__file__).resolve().dirname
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
GOATBETWEEN = str(local.path(sys.executable).dirname / "eca-herdr-goatbetween")
HCS = local.path(sys.executable).dirname / "hcs"


def env_flag(name: str) -> bool:
    """Return whether the environment variable NAME is 1."""
    return os.environ.get(name) == "1"


def b64(text: str) -> str:
    """Return `text` as base64."""
    return base64.b64encode(text.encode()).decode("ascii")


def b64_json(obj: object) -> str:
    """Return `obj` as a goatbetween entry point prints it: a base64 JSON string."""
    return '"' + b64(json.dumps(obj)) + '"'


def read_lossily(path: LocalPath) -> str:
    """Return the text of the file `path`, as UTF-8, with any byte that is not
    replaced (a log of a terminal may cut a character in two)."""
    return path.read_bytes().decode("utf-8", errors="replace")


def write_atomically(path: LocalPath, text: str) -> None:
    """Write `text` to the file `path` in one step: a reader sees the old text or the new."""
    staged = path.with_name(f".{path.name}.new")
    staged.write_text(text)
    staged.move(path)


def script(path: LocalPath, text: str) -> str:
    """Write `text` to `path` as a program; return the path."""
    path.write_text(text)
    path.chmod(0o755)
    return str(path)


def answer(match: str, obj: object, then: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return one answer of the fake Emacs, in the answers file's format:
    `obj` as an entry point prints it, then the answers `then` if given."""
    return {"match": match, "stdout": b64_json(obj), **({} if then is None else {"then": then})}


# The fake Emacs's answers once chat c1's buffer is gone.
GONE = [answer("goatbetween-attach", {"chat_id": "c1"}),
        answer("goatbetween-close", {"closed": False}),
        answer("goatbetween-status", {"live": False})]


@dataclass(frozen=True)
class FakeEmacsclient:
    """The fake emacsclient: its path, the calls it got, the answers it gives."""

    path: str
    log: LocalPath
    answers_file: LocalPath

    def env(self) -> dict[str, str]:
        """The environment variables that point the fake emacsclient at its files."""
        return {"FAKE_EMACSCLIENT_LOG": str(self.log),
                "FAKE_EMACSCLIENT_ANSWERS": str(self.answers_file)}

    def env_words(self) -> list[str]:
        """`env()` as the NAME=VALUE words of an `env` command line."""
        return [f"{name}={value}" for name, value in self.env().items()]

    def chats(self, timeout: float = SETTINGS.emacs_timeout, socket: str | None = None) -> Chats:
        """Chats on this fake emacsclient, whose Emacs has `timeout` s to answer."""
        return Chats(emacs(client=self.path, socket=socket, timeout=timeout))

    def answer(self, match: str, stdout: str, exit: int = 0, stderr: str = "",
               then: list[dict[str, Any]] | None = None, sleep: float = 0,
               first: bool = False) -> None:
        """Answer STDOUT and STDERR, and exit EXIT, to an -e expression containing MATCH.

        With THEN, giving this answer replaces all answers with THEN.
        With SLEEP, answer that many seconds late.
        With FIRST, this answer goes before the others: the first match is given.
        """
        given: dict[str, Any] = {"match": match, "stdout": stdout, "stderr": stderr,
                                 "exit": exit, "sleep": sleep,
                                 **({} if then is None else {"then": then})}
        answers = json.loads(self.answers_file.read_text())
        self.set_answers([given, *answers] if first else [*answers, given])

    def answer_json(self, match: str, obj: object, then: list[dict[str, Any]] | None = None,
                    sleep: float = 0, first: bool = False) -> None:
        """Answer `obj` as a goatbetween entry point does: a base64 JSON string."""
        self.answer(match, b64_json(obj), then=then, sleep=sleep, first=first)

    def unreachable(self, match: str = "") -> None:
        """Answer an -e expression containing MATCH (by default every one) as
        emacsclient does when it cannot reach Emacs: exit 1, can't find socket."""
        self.answer(match, "", exit=1, stderr="can't find socket")

    def answer_new_chat(self, title: str = "Empty chat", status: str = "idle",
                        sleep: float = 0) -> None:
        """Answer a create with the chat c1, `sleep` s late, then its status
        as the live chat `title` with ECA status `status`."""
        self.answer_json("goatbetween-create", {"chat_id": "c1"}, sleep=sleep)
        self.answer_json("goatbetween-status",
                         {"live": True, "title": title, "status": status})

    def set_answers(self, answers: list[dict[str, Any]]) -> None:
        """Replace all answers with `answers`, in the answers file's format.

        In one step: the fake emacsclient, which may be running, reads
        either the old answers or the new ones.
        """
        write_atomically(self.answers_file, json.dumps(answers))

    def answer_chat(self, title: str | None, status: str = "idle", turns: int = 0) -> None:
        """Answer, from now on, as Emacs with the one chat c1.

        Its title is `title`, its ECA status `status`, and it finished
        `turns` turns; a `title` of None means its buffer is gone.  A
        submit is queued unless the chat is idle; a stop stops a chat
        that is not idle; a close kills a live chat's buffer.
        """
        self.set_answers([
            answer("goatbetween-attach", {"chat_id": "c1"}),
            answer("goatbetween-submit", {"queued": status != "idle"}),
            answer("goatbetween-stop", {"stopped": status != "idle"}),
            answer("goatbetween-close", {"closed": title is not None}, then=GONE),
            answer("goatbetween-status",
                   {"live": False} if title is None
                   else {"live": True, "title": title, "status": status, "turns": turns}),
        ])

    def reset(self) -> None:
        """Forget every answer given so far."""
        self.set_answers([])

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


def goatbetween(
    chats: Chats, chat: str | None = "Fix", *, reports: list[str] | None = None,
    label: Callable[[str | None], None] | None = None,
    others: Callable[[str], list[str]] | None = None,
    attach_timeout: float = ATTACH_TIMEOUT,
) -> tuple[Goatbetween, list[str]]:
    """Return a goatbetween on `chats` for `chat` (None: a new chat) in /w, and
    its reports: the list `reports` if given, which then holds them."""
    made: list[str] = [] if reports is None else reports
    return Goatbetween(chats, chat, "/w", made.append, label, others,
                       attach_timeout=attach_timeout), made


class HeldChats(Chats):
    """Chats on no Emacs, whose poll answers `answer` and can wait.

    `hold` makes the next `state` set `polling`, then wait until `release`
    is set, as a poll that Emacs answers late.
    """

    def __init__(self, answer: ChatState = ChatState("Fix", "idle")) -> None:
        super().__init__(emacs(client="/nonexistent"))
        self.answer = answer
        self.polling = threading.Event()
        self.release = threading.Event()
        self.hold = False

    def attach(self, chat: str, cwd: str) -> str:
        return "c1"

    def state(self, chat_id: str) -> ChatState | None:
        if self.hold:
            self.polling.set()
            self.release.wait(5)
        return self.answer

    def submit(self, chat_id: str, text: str) -> bool:
        return True


@dataclass(frozen=True)
class LaunchCall:
    """A call of hcs.launch, as main makes it (see the `launches` fixture)."""

    beads: list[str]
    cwd: str
    given: dict[str, str]
    on: str | None
    name: str | None


@dataclass(frozen=True)
class FinishCall:
    """A call of hcs.finish, as main makes it (see the `finishes` fixture)."""

    terminals: list[str]
    force: bool
    optional: set[str]


class FakeRunHc:
    """Stand-in for herdr.run_hc, which runs every hc command: records each
    call as (hc's argv, its stdin) and replies with a fixed outcome."""

    def __init__(self, code: int = 0, out: str = "{}", err: str = "") -> None:
        self.calls: list[tuple[list[str], str | None]] = []
        self._reply = herdr.Ran(code, out, err)

    def __call__(self, args: list[str], *, stdin: str | None = None,
                 **_kwargs: Any) -> herdr.Ran:
        self.calls.append((["hc", *args], stdin))
        return self._reply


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


@dataclass(frozen=True)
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
        return py_.find(self.ls(),
                        lambda t: t.name == name and t.agent == agent and t.status == status)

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
        templates = local.path(self.env["XDG_CONFIG_HOME"]) / "herdr-core" / "templates"
        templates.mkdir()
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


def lead_tab(hc_core: HcCore, log: LocalPath) -> tuple[str, HcCore]:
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
        pool = ThreadPoolExecutor(max_workers=1)
        self.future = pool.submit(call)
        pool.shutdown(wait=False)

    def running(self) -> bool:
        """Return whether the call has not returned yet."""
        return not self.future.done()

    def result(self, timeout: float = 15) -> T:
        """Wait for the call, at most TIMEOUT seconds, and return its value;
        raise what the call raised."""
        wait([self.future], timeout)
        if not self.future.done():
            raise TimeoutError(f"the call did not return within {timeout} s")
        return self.future.result()
