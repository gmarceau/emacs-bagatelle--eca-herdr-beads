"""What the goatbetween's tab shows and reports, and what it sends.

The tab shows one status line, such as

    ECA chat "Fix the tests" · working · no transcript here: instead of hc read, ask it to hc send you its result

and every change of it goes out with an OSC 7501 report, so herdr-core
knows whether the chat is idle, working or blocked.  Text typed or
pasted into the tab goes to the chat as its next prompt.  Once it
found its chat, the goatbetween labels its tab with the chat's id, so
the chat's own `hc` commands go out as the tab (see hc.py).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.emacs import EmacsError
from eca_herdr_goatbetween.hc import HcError
from eca_herdr_goatbetween.osc import Kind, State, report

HINT = "no transcript here: instead of hc read, ask it to hc send you its result"

# What eca-chat-status says -> the state herdr-core gets, the kind of
# wait for a blocked chat, and how the status line words it.  A chat
# that is stopping still works; an unknown status counts as idle.
STATES: dict[str, tuple[State, Kind | None, str]] = {
    "idle": ("idle", None, "idle"),
    "running": ("working", None, "working"),
    "stopping": ("working", None, "working"),
    "waiting-approval": ("blocked", "permission", "blocked: waiting for a tool approval"),
    "waiting-answer": ("blocked", "question", "blocked: waiting for an answer"),
}


@dataclass(frozen=True)
class View:
    """What the tab shows: the chat's title, its state, the kind of wait,
    and the words the status line gives the state."""

    title: str
    state: State
    kind: Kind | None
    words: str

    @classmethod
    def of(cls, chat: ChatState) -> "View":
        """Return the view of `chat`."""
        return cls(chat.title, *STATES.get(chat.status, STATES["idle"]))

    @classmethod
    def error(cls, title: str, reason: str, by: str = "Emacs") -> "View":
        """Return the view of chat `title` when polling it failed for `reason`.

        `by` names what failed: Emacs, or hc labelling the tab.
        """
        return cls(title, "error", None, f"{by} error, retrying: {reason}")

    def line(self) -> str:
        """Return the status line."""
        return f'ECA chat "{self.title}" · {self.words} · {HINT}'

    def osc(self) -> str:
        """Return the OSC 7501 report of this view."""
        return report(self.state, msg=self.title, kind=self.kind)


class Goatbetween:
    """One ECA chat as its tab sees it.

    `step` polls the chat and `submit` sends it text; both report each
    change of state through `emit`, which writes to the tab.  They may
    run on different threads: a lock keeps a poll that began before a
    submit from reporting after it.  Once the chat is found, `label`
    gets its id, to label the tab with it (nothing to do outside a tab).
    A `chat` of None stands for a new chat, created on the first poll.
    """

    def __init__(self, chats: Chats, chat: str | None, cwd: str, emit: Callable[[str], None],
                 label: Callable[[str], None] | None = None) -> None:
        self.chats = chats
        self.chat = chat
        self.cwd = cwd
        self.emit = emit
        self.label = label
        self.labelled = label is None
        self.chat_id: str | None = None
        self.shown: View | None = None
        self.title = "a new chat" if chat is None else chat
        self.turns: int | None = None
        self.lock = threading.Lock()

    def line(self) -> str:
        """Return the status line, or what the tab says before it found the chat."""
        if self.shown is None:
            if self.chat is None:
                return "ECA chat · creating a new chat in Emacs"
            return f'ECA chat "{self.title}" · looking for it in Emacs'
        return self.shown.line()

    def show(self, view: View) -> None:
        """Report `view` unless the tab reported it last."""
        if view != self.shown:
            self.emit(view.osc())
            self.shown = view

    def show_status(self, status: str) -> None:
        """Report the chat as having the ECA `status`, such as idle."""
        self.show(View.of(ChatState(self.title, status)))

    def show_error(self, err: Exception) -> None:
        """Report that talking to Emacs, or hc, failed with `err`."""
        by = "hc" if isinstance(err, HcError) else "Emacs"
        self.show(View.error(self.title, " ".join(str(err).split()), by))

    def poll(self) -> ChatState | None:
        """Return the chat's state, attaching to it on the first call; None once it is gone.

        Label the tab once attached, before the chat is reported: until
        then its `hc` commands would not go out as the tab.  Raise
        `EmacsError` when Emacs cannot be reached, `ChatError` when it
        answers with an error and `HcError` when labelling fails.
        """
        if self.chat_id is None:
            self.chat_id = (self.chats.create(self.cwd) if self.chat is None
                            else self.chats.attach(self.chat, self.cwd))
        if not self.labelled and self.label is not None:
            self.label(self.chat_id)
            self.labelled = True
        return self.chats.state(self.chat_id)

    def report(self, chat: ChatState) -> None:
        """Report the state of the live `chat`.

        A turn that ended while the chat kept working (ECA sent a queued
        prompt) is reported as a short idle, so the core sees a new turn.
        """
        self.title = chat.title
        view = View.of(chat)
        if self.turns is not None and chat.turns > self.turns and view.state != "idle":
            self.show_status("idle")
        self.turns = chat.turns
        self.show(view)

    def step(self) -> bool:
        """Poll once and report; return False once the chat is gone.

        When Emacs cannot be reached, answers a poll with an error, or
        hc cannot label the tab, show the error state and return True:
        the next step tries again.
        Raise `ChatError` when Emacs refuses to attach, such as when two
        chats have the title asked for.
        """
        with self.lock:
            try:
                chat = self.poll()
            except (EmacsError, ChatError, HcError) as err:
                if isinstance(err, ChatError) and self.chat_id is None:
                    raise
                self.show_error(err)
                return True
            if chat is not None:
                self.report(chat)
            return chat is not None

    def submit(self, text: str) -> bool:
        """Send `text`, unchanged, to the chat; return whether it went.

        An idle chat is reported working at once, so the core ties the
        turn to the send even before the next poll.  When Emacs fails,
        the error shows until the next poll.
        """
        with self.lock:
            if self.chat_id is None:
                return False
            try:
                self.chats.submit(self.chat_id, text)
            except (EmacsError, ChatError) as err:
                self.show_error(err)
                return False
            if self.shown is None or self.shown.state in ("idle", "error"):
                self.show_status("running")
            return True

    def stop(self) -> bool:
        """Stop the chat's running turn; return whether one was running.

        The polls that follow show the chat stopping, then idle.  When
        Emacs fails, the error shows until the next poll.
        """
        with self.lock:
            if self.chat_id is None:
                return False
            try:
                return self.chats.stop(self.chat_id)
            except (EmacsError, ChatError) as err:
                self.show_error(err)
                return False

    def close(self) -> bool:
        """Stop the chat and kill its buffer; return whether it was closed.

        Nothing is reported: the tab is ending.  An error is ignored for
        the same reason.
        """
        with self.lock:
            if self.chat_id is None:
                return False
            try:
                return self.chats.close(self.chat_id)
            except (EmacsError, ChatError):
                return False
