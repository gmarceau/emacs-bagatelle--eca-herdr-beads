"""The ECA chat a goatbetween stands in for, reached through Emacs.

Calls the goatbetween entry points of bagatelle--eca-herdr-beads-eca-herdr.el,
which answer with JSON, base64-encoded so that emacsclient's printing of
the string leaves it intact.
"""

import base64
import json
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
    stopping, waiting-approval or waiting-answer.
    """

    title: str
    status: str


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

    def call(self, name: str, *args: str) -> dict[str, Any]:
        """Call the entry point `name` with string `args`; return its JSON object."""
        expr = f"({PREFIX}{name} {' '.join(elisp_string(a) for a in args)})"
        return decode(self.emacs.eval(expr))

    def attach(self, chat: str, cwd: str) -> str:
        """Find the chat whose id or title is `chat`, or create it; return its id."""
        return str(self.call("attach", chat, cwd)["chat_id"])

    def state(self, chat_id: str) -> ChatState | None:
        """Return the state of the chat whose id is `chat_id`, or None once it is gone."""
        obj = self.call("status", chat_id)
        if not obj.get("live"):
            return None
        return ChatState(title=str(obj["title"]), status=str(obj["status"]))
