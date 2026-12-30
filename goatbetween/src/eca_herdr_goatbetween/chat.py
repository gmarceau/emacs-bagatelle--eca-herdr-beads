"""The ECA chat a goatbetween stands in for, reached through Emacs.

Calls the goatbetween entry points of bagatelle--eca-herdr-beads-eca-herdr.el,
which answer with JSON, base64-encoded so that emacsclient's printing of
the string leaves it intact.
"""

import base64
import json
import os
from dataclasses import dataclass
from typing import Any

from eca_herdr_goatbetween.emacs import Emacs

PREFIX = "gm/bagatelle-eca-herdr-goatbetween-"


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
        obj = json.loads(base64.b64decode(text[1:-1], validate=True).decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("not a JSON object")
    except ValueError as err:
        raise ChatError(f"unexpected answer from Emacs: {printed!r} ({err})") from err
    if "error" in obj:
        raise ChatError(str(obj["error"]))
    return obj


@dataclass(frozen=True)
class Chats:
    """The goatbetween entry points of the eca-herdr file in `emacs`."""

    emacs: Emacs

    def call(self, name: str, *args: str, timeout: float | None = None) -> dict[str, Any]:
        """Call the entry point `name` with string `args`; return its JSON object.

        Emacs has `timeout` seconds to answer, by default those of `emacs`.
        """
        expr = f"({PREFIX}{name} {' '.join(elisp_string(a) for a in args)})"
        return decode(self.emacs.eval(expr, timeout=timeout))

    def attach(self, chat: str, cwd: str) -> str:
        """Find the chat whose id or title is `chat`, or create it; return its id.

        Finding a saved chat asks ECA's servers, so Emacs has, on top of
        its usual time, the seconds it says those requests may take.
        Emacs gets this process's id: it closes a chat it opens for a
        process that is gone by then, as one `hc kill` killed meanwhile.
        """
        limit = float(self.call("open-limit")["seconds"])
        return str(self.call("attach", chat, cwd, str(os.getpid()),
                             timeout=self.emacs.timeout + limit)["chat_id"])

    def create(self, cwd: str, model: str = "", agent: str = "") -> str:
        """Create a new, untitled chat for `cwd`; return its id.  ECA titles it later.

        Emacs gets this process's id, as for `attach`.  The chat uses
        `model` and `agent`, names the ECA session offers; empty, its
        defaults.  Raise `ChatError` when the session offers no such one.
        """
        choices = (model, agent) if model or agent else ()
        return str(self.call("create", cwd, str(os.getpid()), *choices)["chat_id"])

    def choices(self, cwd: str) -> dict[str, Any]:
        """Return the models and agents a new chat for `cwd` can have.

        The object has "models" and "agents", lists of names, and "model"
        and "agent", the session's defaults (None when it has none).
        """
        return self.call("choices", cwd)

    def state(self, chat_id: str) -> ChatState | None:
        """Return the state of the chat whose id is `chat_id`, or None once it is gone."""
        obj = self.call("status", chat_id)
        if not obj.get("live"):
            return None
        return ChatState(title=str(obj["title"]), status=str(obj["status"]),
                         turns=int(obj.get("turns", 0)))

    def submit(self, chat_id: str, text: str) -> bool:
        """Send `text`, unchanged, as the next prompt of chat `chat_id`.

        Return True when the chat was busy and ECA queued the text.
        """
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        return bool(self.call("submit", chat_id, encoded)["queued"])

    def stop(self, chat_id: str) -> bool:
        """Stop the running turn of chat `chat_id`; return False when none was running."""
        return bool(self.call("stop", chat_id)["stopped"])

    def close(self, chat_id: str, wait: float) -> bool:
        """Stop chat `chat_id` and kill its buffer; return whether Emacs says it did.

        ECA keeps the chat on its server, where it can be resumed.  The
        request is sent so that it outlives this process (see
        `Emacs.eval_detached`); False when Emacs gave no answer within
        `wait` seconds, or the chat was gone already.
        """
        printed = self.emacs.eval_detached(f"({PREFIX}close {elisp_string(chat_id)})", wait)
        return printed is not None and bool(decode(printed)["closed"])
