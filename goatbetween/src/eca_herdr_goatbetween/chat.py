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
class Attached:
    """The chat a goatbetween found or created: its ECA id and its title."""

    chat_id: str
    title: str


@dataclass(frozen=True)
class ChatState:
    """What the goatbetween polls: whether the chat lives, its title and status.

    `status` is the name of what `eca-chat-status` returns: idle, running,
    stopping, waiting-approval or waiting-answer.  `turns` counts the
    turns the chat finished since the goatbetween attached.
    """

    live: bool
    title: str = ""
    status: str = ""
    turns: int = 0


def elisp_string(text: str) -> str:
    """Return `text` as an Elisp string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def decode(printed: str) -> dict[str, Any]:
    """Return the JSON object in `printed`, the base64 string emacsclient printed.

    Raise `ChatError` when the object is an error.
    """
    text = printed.strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise ChatError(f"unexpected answer from Emacs: {printed!r}")
    obj: dict[str, Any] = json.loads(base64.b64decode(text[1:-1]).decode("utf-8"))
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

    def attach(self, chat: str, cwd: str) -> Attached:
        """Find the chat whose id or title is `chat`, or create it in `cwd`'s session."""
        obj = self.call("attach", chat, cwd)
        return Attached(chat_id=str(obj["chat_id"]), title=str(obj["title"]))

    def state(self, chat_id: str) -> ChatState:
        """Return the state of the chat whose id is `chat_id`."""
        obj = self.call("status", chat_id)
        if not obj.get("live"):
            return ChatState(live=False)
        return ChatState(live=True, title=str(obj["title"]), status=str(obj["status"]),
                         turns=int(obj.get("turns", 0)))

    def submit(self, chat_id: str, text: str) -> bool:
        """Send `text`, unchanged, as the next prompt of chat `chat_id`.

        Return True when the chat was busy and ECA queued the text.
        """
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        return bool(self.call("submit", chat_id, encoded)["queued"])
