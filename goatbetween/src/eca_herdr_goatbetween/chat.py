"""The ECA chat a goatbetween stands in for, reached through Emacs.

Calls the goatbetween entry points of bagatelle--eca-herdr-beads-goatbetween.el,
which answer with JSON, base64-encoded so that emacsclient's printing of
the string leaves it intact.
"""

import base64
import os
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError, model_validator

from eca_herdr_goatbetween.emacs import Emacs

PREFIX = "gm/bagatelle-goatbetween-"

# What every entry point answers with, before its own fields are checked.
_OBJECT = TypeAdapter(dict[str, Any])


class ChatError(Exception):
    """Emacs answered with an error, such as two chats with the same title."""


@dataclass(frozen=True)
class ChatState:
    """What the goatbetween polls of a live chat: its title and status.

    `status` is the name of what `eca-chat-status` returns: idle, running,
    stopping, waiting-approval or waiting-answer.  `turns` counts the
    turns the chat finished since the goatbetween attached.
    """

    title: str
    status: str
    turns: int = 0


class Answer(BaseModel):
    """The JSON object an entry point answers with; the fields it does not name are ignored."""

    model_config = ConfigDict(frozen=True, coerce_numbers_to_str=True)


class Failure(Answer):
    """The answer of an entry point that failed: {"error": message}."""

    error: str


class OpenLimit(Answer):
    """The answer of open-limit: the seconds ECA's servers may take to find a saved chat."""

    seconds: float


class Opened(Answer):
    """The answer of attach and create: the id of the chat."""

    chat_id: str


class Choices(Answer):
    """The answer of choices: the models and agents a new chat can have.

    `model` and `agent` are the session's defaults, None when it has none.
    """

    models: list[str]
    agents: list[str]
    model: str | None = None
    agent: str | None = None


class Status(Answer):
    """The answer of status: `live` false once the chat is gone, else its state."""

    live: bool = False
    title: str | None = None
    status: str | None = None
    turns: int = 0

    @model_validator(mode="after")
    def _live_has_a_state(self) -> "Status":
        if self.live and (self.title is None or self.status is None):
            raise ValueError("a live chat needs a title and a status")
        return self


class Submitted(Answer):
    """The answer of submit: whether the chat was busy and ECA queued the text."""

    queued: bool


class Stopped(Answer):
    """The answer of stop: whether a turn was running."""

    stopped: bool


class Closed(Answer):
    """The answer of close: whether Emacs closed the chat."""

    closed: bool


def parse[A: Answer](model: type[A], obj: dict[str, Any]) -> A:
    """Return `obj`, an entry point's answer, as a `model`; raise `ChatError` when it is not one."""
    try:
        return model.model_validate(obj)
    except ValidationError as err:
        raise ChatError(f"unexpected answer from Emacs: {obj!r} ({err})") from err


def elisp_string(text: str) -> str:
    """Return `text` as an Elisp string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def decode(printed: str) -> dict[str, Any]:
    """Return the JSON object in `printed`, the base64 string emacsclient printed.

    Raise `ChatError` when the object is an error, or `printed` is not one.
    """
    text = printed.strip()
    try:
        if len(text) < 2 or text[0] != '"' or text[-1] != '"':
            raise ValueError("not a string")
        obj = _OBJECT.validate_json(base64.b64decode(text[1:-1], validate=True))
    except ValueError as err:  # pydantic's ValidationError and base64's Error are ValueErrors
        raise ChatError(f"unexpected answer from Emacs: {printed!r} ({err})") from err
    if "error" in obj:
        raise ChatError(parse(Failure, obj).error)
    return obj


@dataclass(frozen=True)
class Chats:
    """The goatbetween entry points of the goatbetween file in `emacs`."""

    emacs: Emacs

    def call[A: Answer](self, answer: type[A], name: str, *args: str,
                        timeout: float | None = None) -> A:
        """Call the entry point `name` with string `args`; return its JSON object as an `answer`.

        Emacs has `timeout` seconds to answer, by default those of `emacs`.
        Raise `ChatError` when the object is an error, or not an `answer`.
        """
        expr = f"({PREFIX}{name} {' '.join(elisp_string(a) for a in args)})"
        return parse(answer, decode(self.emacs.eval(expr, timeout=timeout)))

    def attach(self, chat: str, cwd: str) -> str:
        """Find the chat whose id or title is `chat`, or create it; return its id.

        Finding a saved chat asks ECA's servers, so Emacs has, on top of
        its usual time, the seconds it says those requests may take.
        Emacs gets this process's id: it closes a chat it opens for a
        process that is gone by then, as one `hc kill` killed meanwhile.
        """
        limit = self.call(OpenLimit, "open-limit").seconds
        return self.call(Opened, "attach", chat, cwd, str(os.getpid()),
                         timeout=self.emacs.timeout + limit).chat_id

    def create(self, cwd: str, model: str = "", agent: str = "") -> str:
        """Create a new, untitled chat for `cwd`; return its id.  ECA titles it later.

        Emacs gets this process's id, as for `attach`.  The chat uses
        `model` and `agent`, names the ECA session offers; empty, its
        defaults.  Raise `ChatError` when the session offers no such one.
        """
        choices = (model, agent) if model or agent else ()
        return self.call(Opened, "create", cwd, str(os.getpid()), *choices).chat_id

    def choices(self, cwd: str) -> dict[str, Any]:
        """Return the models and agents a new chat for `cwd` can have.

        The object has "models" and "agents", lists of names, and "model"
        and "agent", the session's defaults (None when it has none): a
        `Choices` as a dict.
        """
        return self.call(Choices, "choices", cwd).model_dump()

    def state(self, chat_id: str) -> ChatState | None:
        """Return the state of the chat whose id is `chat_id`, or None once it is gone."""
        answer = self.call(Status, "status", chat_id)
        # A live Status has a title and a status: the test on them is for mypy.
        if not answer.live or answer.title is None or answer.status is None:
            return None
        return ChatState(title=answer.title, status=answer.status, turns=answer.turns)

    def submit(self, chat_id: str, text: str) -> bool:
        """Send `text`, unchanged, as the next prompt of chat `chat_id`.

        Return True when the chat was busy and ECA queued the text.
        """
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        return self.call(Submitted, "submit", chat_id, encoded).queued

    def stop(self, chat_id: str) -> bool:
        """Stop the running turn of chat `chat_id`; return False when none was running."""
        return self.call(Stopped, "stop", chat_id).stopped

    def close(self, chat_id: str, wait: float) -> bool:
        """Stop chat `chat_id` and kill its buffer; return whether Emacs says it did.

        ECA keeps the chat on its server, where it can be resumed.  The
        request is sent so that it outlives this process (see
        `Emacs.eval_detached`); False when Emacs gave no answer within
        `wait` seconds, or the chat was gone already.
        """
        printed = self.emacs.eval_detached(f"({PREFIX}close {elisp_string(chat_id)})", wait)
        return printed is not None and parse(Closed, decode(printed)).closed
