"""OSC 7501 status reports, which herdr-core reads from a terminal's output,
and the OSC 2 that titles the terminal.

Wire format (pinned by the spike dotfiles-5px.1): ESC ] 7501 ; key=value
pairs joined by ':' then BEL.  msg and title are base64; a msg that is not
valid base64 makes the core reject the whole report.
"""

import base64
import unicodedata
from typing import Literal

import pydash as py_

State = Literal["idle", "working", "done", "blocked", "error"]
Kind = Literal["permission", "question", "auth"]


def report(
    state: State, app: str = "eca", msg: str | None = None, kind: Kind | None = None
) -> str:
    """Return the OSC 7501 sequence that reports `state` for `app`.

    `kind` says what a blocked terminal waits for; `msg` is free text.
    """
    fields = [f"state={state}", f"app={app}",
              *([f"kind={kind}"] if kind is not None else []),
              *(["msg=" + base64.b64encode(msg.encode()).decode("ascii")] if msg is not None
                else [])]
    return "\x1b]7501;" + ":".join(fields) + "\x07"


# A herdr tab's title when the chat's has nothing left to show.
UNTITLED = "ECA chat"


def title(text: str) -> str:
    """Return the OSC 2 sequence that titles the terminal `text`.

    herdr-core keeps the title (`hc get` shows it) and herdr.el labels a
    herdr tab that has no name with it.  Control characters (a BEL or ESC
    would end the sequence early) become spaces, runs of spaces one; a
    title left blank is `UNTITLED`, as an empty title is a blank label.
    """
    shown = py_.clean("".join(" " if unicodedata.category(c) == "Cc" else c for c in text))
    return f"\x1b]2;{shown or UNTITLED}\x07"
