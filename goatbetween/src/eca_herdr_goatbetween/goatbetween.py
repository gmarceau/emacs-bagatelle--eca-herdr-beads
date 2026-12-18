"""The goatbetween's screen and its polling loop.

The screen is one status line, such as

    ECA chat "Fix the tests" · working · no transcript here: instead of hc read, ask it to hc send you its result

and every change of it goes out with an OSC 7501 report, so herdr-core
knows whether the chat is idle, working or blocked.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TextIO

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.emacs import EmacsError
from eca_herdr_goatbetween.osc import Kind, State, report

HINT = "no transcript here: instead of hc read, ask it to hc send you its result"

# What eca-chat-status says -> the state herdr-core gets, and the kind of
# wait for a blocked chat.  A chat that is stopping still works.
STATES: dict[str, tuple[State, Kind | None]] = {
    "idle": ("idle", None),
    "running": ("working", None),
    "stopping": ("working", None),
    "waiting-approval": ("blocked", "permission"),
    "waiting-answer": ("blocked", "question"),
}

# How the status line words a state.
WORDS: dict[tuple[State, Kind | None], str] = {
    ("idle", None): "idle",
    ("working", None): "working",
    ("blocked", "permission"): "blocked: waiting for a tool approval",
    ("blocked", "question"): "blocked: waiting for an answer",
}


@dataclass(frozen=True)
class View:
    """What the tab shows: the chat's title, its state, the kind of wait,
    and in the error state, what went wrong."""

    title: str
    state: State
    kind: Kind | None = None
    reason: str = ""

    @classmethod
    def of(cls, chat: ChatState) -> "View":
        """Return the view of `chat`; an unknown status counts as idle."""
        state, kind = STATES.get(chat.status, ("idle", None))
        return cls(chat.title, state, kind)

    def line(self) -> str:
        """Return the status line."""
        if self.state == "error":
            words = f"Emacs error, retrying: {self.reason}"
        else:
            words = WORDS.get((self.state, self.kind), self.state)
        return f'ECA chat "{self.title}" · {words} · {HINT}'

    def osc(self) -> str:
        """Return the OSC 7501 report of this view."""
        return report(self.state, msg=self.title, kind=self.kind)

    def screen(self) -> str:
        """Return the bytes that redraw the tab: clear, the line, the report."""
        return "\x1b[H\x1b[2J" + self.line() + self.osc()


class Goatbetween:
    """Polls one ECA chat and shows it in the tab it writes to, `out`."""

    def __init__(
        self,
        chats: Chats,
        chat: str,
        cwd: str,
        out: TextIO,
        interval: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.chats = chats
        self.chat = chat
        self.cwd = cwd
        self.out = out
        self.interval = interval
        self.sleep = sleep
        self.chat_id: str | None = None
        self.shown: View | None = None
        self.title = chat

    def show(self, view: View) -> None:
        """Redraw the tab with `view` unless it shows that already."""
        if view != self.shown:
            self.out.write(view.screen())
            self.out.flush()
            self.shown = view

    def step(self) -> bool:
        """Poll once and redraw; return False once the chat is gone.

        When Emacs cannot be reached, or answers a poll with an error,
        show the error state and return True: the next step tries again.
        Raise `ChatError` when Emacs refuses to attach, such as when two
        chats have the title asked for.
        """
        try:
            if self.chat_id is None:
                self.chat_id = self.chats.attach(self.chat, self.cwd)
            chat = self.chats.state(self.chat_id)
        except (EmacsError, ChatError) as err:
            if isinstance(err, ChatError) and self.chat_id is None:
                raise
            self.show(View(self.title, "error", reason=" ".join(str(err).split())))
            return True
        if chat is None:
            return False
        self.title = chat.title
        self.show(View.of(chat))
        return True

    def run(self) -> int:
        """Poll until the chat is gone and return the exit code.

        0 when the chat buffer was killed, 1 when Emacs refused to attach.
        Any other error shows and the polling goes on.
        """
        try:
            while self.step():
                self.sleep(self.interval)
        except ChatError as err:
            self.out.write(f"\x1b[H\x1b[2Jeca-herdr-goatbetween: {err}\n")
            self.out.flush()
            return 1
        return 0
