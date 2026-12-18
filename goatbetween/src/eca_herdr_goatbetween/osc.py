"""OSC 7501 status reports, which herdr-core reads from a terminal's output.

Wire format (pinned by the spike dotfiles-5px.1): ESC ] 7501 ; key=value
pairs joined by ':' then BEL.  msg and title are base64; a msg that is not
valid base64 makes the core reject the whole report.
"""

import base64
from typing import Literal

State = Literal["idle", "working", "done", "blocked", "error"]


def report(state: State, app: str = "eca", msg: str | None = None) -> str:
    """Return the OSC 7501 sequence that reports `state` for `app`, with `msg` if given."""
    fields = [f"state={state}", f"app={app}"]
    if msg is not None:
        fields.append("msg=" + base64.b64encode(msg.encode()).decode("ascii"))
    return "\x1b]7501;" + ":".join(fields) + "\x07"
