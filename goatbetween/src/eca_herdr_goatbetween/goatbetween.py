"""What the goatbetween's tab shows and reports, and what it sends.

The tab shows one status line, such as

    ECA chat "Fix the tests" · working · no transcript here: instead of hc read, ask it to hc send you its result

and every change of it goes out with an OSC 7501 report, so herdr-core
knows whether the chat is idle, working or blocked.  Text typed or
pasted into the tab goes to the chat as its next prompt.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass

from eca_herdr_goatbetween.chat import Attached, ChatError, Chats, ChatState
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
    ("error", None): "Emacs unreachable, retrying",
}


@dataclass(frozen=True)
class View:
    """What the tab shows: the chat's title, its state, and the kind of wait."""

    title: str
    state: State
    kind: Kind | None = None

    @classmethod
    def of(cls, chat: ChatState) -> "View":
        """Return the view of a live `chat`; an unknown status counts as idle."""
        state, kind = STATES.get(chat.status, ("idle", None))
        return cls(chat.title, state, kind)

    def line(self) -> str:
        """Return the status line."""
        words = WORDS.get((self.state, self.kind), self.state)
        return f'ECA chat "{self.title}" · {words} · {HINT}'

    def osc(self) -> str:
        """Return the OSC 7501 report of this view."""
        return report(self.state, msg=self.title, kind=self.kind)


class Goatbetween:
    """One ECA chat as its tab sees it.

    `step` polls the chat and `submit` sends it text; both report each
    change of state through `emit`, which writes to the tab.  They may
    run on different threads: a lock keeps a poll that began before a
    submit from reporting after it.
    """

    def __init__(self, chats: Chats, chat: str, cwd: str, emit: Callable[[str], None]) -> None:
        self.chats = chats
        self.chat = chat
        self.cwd = cwd
        self.emit = emit
        self.attached: Attached | None = None
        self.shown: View | None = None
        self.title = chat
        self.turns: int | None = None
        self.lock = threading.Lock()

    def line(self) -> str:
        """Return the status line, or what the tab says before it found the chat."""
        if self.shown is None:
            return f'ECA chat "{self.title}" · looking for it in Emacs'
        return self.shown.line()

    def show(self, view: View) -> None:
        """Report `view` unless the tab reported it last."""
        if view != self.shown:
            self.emit(view.osc())
            self.shown = view

    def poll(self) -> ChatState:
        """Return the chat's state, attaching to it on the first call.

        Raise `EmacsError` when Emacs cannot be reached and `ChatError`
        when it refuses to attach.
        """
        if self.attached is None:
            self.attached = self.chats.attach(self.chat, self.cwd)
            self.title = self.attached.title
        return self.chats.state(self.attached.chat_id)

    def report(self, chat: ChatState) -> None:
        """Report the state of the live `chat`.

        A turn that ended while the chat kept working (ECA sent a queued
        prompt) is reported as a short idle, so the core sees a new turn.
        """
        self.title = chat.title
        view = View.of(chat)
        if self.turns is not None and chat.turns > self.turns and view.state != "idle":
            self.show(View(chat.title, "idle"))
        self.turns = chat.turns
        self.show(view)

    def step(self) -> bool:
        """Poll once and report; return False once the chat is gone.

        Raise `ChatError` when Emacs refuses to attach, such as when two
        chats have the title asked for.
        """
        with self.lock:
            try:
                chat = self.poll()
            except EmacsError:
                self.show(View(self.title, "error"))
                return True
            if chat.live:
                self.report(chat)
            return chat.live

    def submit(self, text: str) -> bool:
        """Send `text`, unchanged, to the chat; return whether it went.

        An idle chat is reported working at once, so the core ties the
        turn to the send even before the next poll.
        """
        with self.lock:
            if self.attached is None:
                return False
            try:
                self.chats.submit(self.attached.chat_id, text)
            except EmacsError:
                self.show(View(self.title, "error"))
                return False
            except ChatError:
                return False
            if self.shown is None or self.shown.state in ("idle", "error"):
                self.show(View(self.title, "working"))
            return True
