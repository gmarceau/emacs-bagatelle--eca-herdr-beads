"""What the goatbetween's herdr tab shows and reports, and what it sends.

The herdr tab shows one status line, such as

    ECA chat "Fix the tests" · working · no transcript here: instead of hc read, ask it to hc send you its result

and every change of it goes out with an OSC 7501 report, so herdr-core
knows whether the chat is idle, working or blocked.  Text typed or
pasted into the herdr tab goes to the chat as its next prompt.  Once it
found its chat, the goatbetween labels its herdr tab with the chat's
id, so the chat's own `hc` commands go out as that tab (see own_tab.py).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.emacs import EmacsError, EmacsTimeout
from eca_herdr_goatbetween.osc import Kind, State, report, title
from eca_herdr_goatbetween.own_tab import HcError

HINT = "no transcript here: instead of hc read, ask it to hc send you its result"

# Seconds a send that arrives before the chat is found waits for it.
ATTACH_TIMEOUT = 30.0

# Seconds herdr-core holds a template's first message for the herdr
# tab's first report (hc 0.1.23; it cannot be changed).  A new chat's
# herdr tab reports within two answers of Emacs (the create, then a
# poll), each at most `EMACS_TIMEOUT`, and one of hc (the label), at
# most `HC_TIMEOUT`, or ends: well within this.
HC_FIRST_MESSAGE_LIMIT = 60.0

# Seconds a closing herdr tab waits for Emacs to answer the close: `hc
# kill` sends SIGTERM half a second after the hangup and SIGKILL after
# a second.  A busy Emacs gets the close later all the same.
CLOSE_WAIT = 0.5

# What eca-chat-status says -> the state herdr-core gets, the kind of
# wait for a blocked chat, and how the status line words it.  A chat
# that is stopping still works.  A status not listed here is an error
# (see `View.of`): reported idle, it would read as a finished turn.
STATES: dict[str, tuple[State, Kind | None, str]] = {
    "idle": ("idle", None, "idle"),
    "running": ("working", None, "working"),
    "stopping": ("working", None, "working"),
    "waiting-approval": ("blocked", "permission", "blocked: waiting for a tool approval"),
    "waiting-answer": ("blocked", "question", "blocked: waiting for an answer"),
}


@dataclass(frozen=True)
class View:
    """What the herdr tab shows: the chat's title, its state, the kind of
    wait, and the words the status line gives the state."""

    title: str
    state: State
    kind: Kind | None
    words: str

    @classmethod
    def of(cls, chat: ChatState) -> "View":
        """Return the view of `chat`; an error, naming it, for a status not in `STATES`."""
        if chat.status not in STATES:
            return cls(chat.title, "error", None, f"unknown ECA status: {chat.status}")
        return cls(chat.title, *STATES[chat.status])

    @classmethod
    def error(cls, title: str, reason: str, by: str = "Emacs") -> "View":
        """Return the view of chat `title` when polling it failed for `reason`.

        `by` names what failed: Emacs, or hc labelling the herdr tab.
        """
        return cls(title, "error", None, f"{by} error, retrying: {reason}")

    @classmethod
    def lost(cls, title: str, reason: str) -> "View":
        """Return the view of chat `title` when a message did not reach it, for `reason`."""
        return cls(title, "error", None, f"message not delivered, send it again: {reason}")

    def line(self) -> str:
        """Return the status line."""
        return f'ECA chat "{self.title}" · {self.words} · {HINT}'

    def osc(self) -> str:
        """Return the OSC 7501 report of this view, then the OSC 2 that
        titles the herdr tab with the chat, so the title follows a rename."""
        return report(self.state, msg=self.title, kind=self.kind) + title(self.title)


class Goatbetween:
    """One ECA chat as its herdr tab sees it.

    `step` polls the chat and `submit` sends it text; both report each
    change of state through `emit`, which writes to the herdr tab.  They
    may run on different threads: a lock keeps a poll and a submit from
    talking to Emacs at once.  A submit reports the chat working before
    it waits for Emacs (see `submit`), and until Emacs has the text no
    idle is reported, so a poll that began before it cannot end the
    turn it started.  The short idle of a turn that ended as a queued
    one started is held back only when that submit reported the herdr
    tab working: the core saw no turn running before it.  Otherwise it
    goes out, so the core sees the turn end even while a message waits.

    Emacs has a few seconds to answer each call (see `Emacs`): a poll
    it does not answer in time reports an error, and the next poll
    tries again.  A submit it does not answer in time is a lost message,
    never sent again by the herdr tab: Emacs may have it after all.

    When a message does not reach the chat, the herdr tab reports an
    error until a message does: no poll replaces it, so whoever waits on
    the tab does not take the lost message for a finished turn.  The
    sender sends it again; the herdr tab keeps no copy.

    The herdr tab reports nothing until it found its chat, labelled
    itself and polled the chat once, or failed to (an error): herdr-core
    holds a template's first message, the task of `hc run subagent-eca
    '<task>'`, until the herdr tab's first report, so the task waits for
    the chat and arrives naming its sender.  A send that arrives before
    the chat is found waits up to `attach_timeout` seconds for it, or
    until the herdr tab is refused: it is then lost at once.  Once the
    chat is found, `label` gets its id, to label the herdr tab with it
    (nothing to do outside one), and None to take the label off.
    Then `others` gets the id too, and returns the chat's other live
    herdr tabs: with one, this tab is refused (see `poll`).
    A `chat` of None stands for a new chat, created on the first poll.

    `chat_id` is the chat this herdr tab has: a chat it found is its own
    only once no other tab has it, so a stop or a close before that
    leaves the chat alone.
    """

    def __init__(self, chats: Chats, chat: str | None, cwd: str, emit: Callable[[str], None],
                 label: Callable[[str | None], None] | None = None,
                 others: Callable[[str], list[str]] | None = None,
                 attach_timeout: float = ATTACH_TIMEOUT, model: str = "",
                 agent: str = "") -> None:
        self.chats = chats
        self.chat = chat
        self.cwd = cwd
        # A new chat's model and agent: empty, the ECA session's defaults.
        self.model = model
        self.agent = agent
        self.emit = emit
        self.label = label
        self.others = others
        self.labelled = label is None
        # The chat found, and the chat this herdr tab has: the same once no other tab has it.
        self.found: str | None = None
        self.chat_id: str | None = None
        self.shown: View | None = None
        self.title = self.starting_title(chat)
        self.turns: int | None = None
        self.lock = threading.Lock()
        self.show_lock = threading.Lock()
        self.submitting = 0
        # Whether a waiting submit reported the herdr tab working: it began the core's turn.
        self.submit_began_turn = False
        # What the herdr tab reports while the last message sent did not reach the chat.
        self.lost: View | None = None
        self.attached = threading.Event()
        self.attach_timeout = attach_timeout
        # Why the herdr tab ended before it had its chat: a waiting message is lost for it.
        self.refusal: str | None = None

    @staticmethod
    def starting_title(chat: str | None) -> str:
        """Return what stands for the title of `chat` (None: a new chat) until it is found."""
        return "a new chat" if chat is None else chat

    def first_title(self) -> str:
        """Return the OSC 2 that titles the herdr tab before it found the chat.

        It is no report: herdr-core still holds a template's first message.
        """
        return title(self.title)

    def line(self) -> str:
        """Return the status line, or what the herdr tab says before it found the chat."""
        if self.shown is None:
            if self.chat is None:
                return "ECA chat · creating a new chat in Emacs"
            return f'ECA chat "{self.title}" · looking for it in Emacs'
        return self.shown.line()

    def show(self, view: View, turn_end: bool = False) -> None:
        """Report `view` unless the herdr tab reported it last.

        While a submit waits for Emacs, neither an idle view nor the loss
        of an earlier message is reported; except the idle of a
        `turn_end`, unless that submit began the core's turn.
        """
        with self.show_lock:
            held_idle = view.state == "idle" and (not turn_end or self.submit_began_turn)
            if self.submitting and (held_idle or view == self.lost):
                return
            if view != self.shown:
                self.emit(view.osc())
                self.shown = view

    def show_status(self, status: str, turn_end: bool = False) -> None:
        """Report the chat as having the ECA `status`, such as idle (see `show`)."""
        self.show(View.of(ChatState(self.title, status)), turn_end)

    def show_error(self, err: Exception) -> None:
        """Report that talking to Emacs, or hc, failed with `err`."""
        by = "hc" if isinstance(err, HcError) else "Emacs"
        self.show(View.error(self.title, " ".join(str(err).split()), by))

    def poll(self) -> ChatState | None:
        """Return the chat's state, attaching to it on the first call; None once it is gone.

        Label the herdr tab once attached, before the chat is reported:
        until then its `hc` commands would not go out as that tab.  Raise
        `EmacsError` when Emacs cannot be reached, `ChatError` when it
        answers with an error and `HcError` when labelling fails.

        A chat that has a live herdr tab already gets no second one:
        raise `ChatError` naming that tab, take the label off and forget
        the chat, so that ending this one leaves the chat open for the
        first.  The herdr tab labels itself before it asks hc, so of two
        attaching to one chat at once at least one sees the other: both
        may be refused, never both kept.  When hc cannot tell, refuse
        too.  A chat open in Emacs with no herdr tab gets this one.

        A new chat that Emacs did not create raises `ChatError`: when
        Emacs did not answer in time it may create it all the same, and
        asking again could make a second one.

        A model or an agent asked for a chat named by id or title raises
        `ChatError` before any chat is looked for: only a new chat gets
        one, and the chat named may have its own.
        """
        if self.found is None:
            if self.chat is not None and (self.model or self.agent):
                raise ChatError("--model and --agent are only for a new chat (--new):"
                                f" {self.chat} would keep its own")
            if self.chat is None:
                self.found = self.chat_id = self.create()
            else:
                self.found = self.chats.attach(self.chat, self.cwd)
        if not self.labelled and self.label is not None:
            self.label(self.found)
            self.labelled = True
        if self.chat_id is None:
            if self.others is not None:
                self.refuse_if_taken(self.found, self.others)
            self.chat_id = self.found
        self.attached.set()
        return self.chats.state(self.chat_id)

    def create(self) -> str:
        """Create the new chat; return its id.  Raise `ChatError` when Emacs fails.

        Emacs that gives no answer in time may create the chat all the
        same: the error says so.
        """
        try:
            return self.chats.create(self.cwd, self.model, self.agent)
        except EmacsTimeout as err:
            raise ChatError(f"could not create a new chat, and will not try again"
                            f" (Emacs may have created it): {err}") from err
        except EmacsError as err:
            raise ChatError(f"could not create a new chat: {err}") from err

    def refuse_if_taken(self, chat_id: str, others: Callable[[str], list[str]]) -> None:
        """Raise `ChatError`, forgetting the chat, when `others` names a herdr tab of `chat_id`.

        The error names that herdr tab, and says when hc could not take
        this one's label off.
        """
        try:
            taken = others(chat_id)
        except HcError as err:
            why = f"cannot tell whether chat {chat_id} has a herdr tab already: {err}"
        else:
            if not taken:
                return
            why = (f"this chat already has herdr tab {taken[0]}"
                   " (if that herdr tab was attaching too, it is refused as well)")
        self.found = None
        if self.labelled and self.label is not None:
            try:
                self.label(None)
            except HcError as err:
                why += f"; and the label eca.chat={chat_id} stays on this herdr tab: {err}"
        raise ChatError(why)

    def report(self, chat: ChatState) -> None:
        """Report the state of the live `chat`.

        A turn that ended while the chat kept working (ECA sent a queued
        prompt) is reported as a short idle, so the core sees a new turn.
        After a lost message, the loss is reported instead, except while
        a submit has the herdr tab reported working.
        """
        self.title = chat.title
        view = View.of(chat)
        turn_ended = self.turns is not None and chat.turns > self.turns
        self.turns = chat.turns
        if self.lost is not None:
            self.show(self.lost)
            return
        if turn_ended and view.state != "idle":
            self.show_status("idle", turn_end=True)
        self.show(view)

    def step(self) -> bool:
        """Poll once and report; return False once the chat is gone.

        When Emacs cannot be reached, answers a poll with an error, or
        hc cannot label the herdr tab, show the error state and return True:
        the next step tries again.
        Raise `ChatError` when Emacs refuses to attach, such as when two
        chats have the title asked for; a message waiting for the chat
        is then lost at once.
        """
        with self.lock:
            try:
                chat = self.poll()
            except (EmacsError, ChatError, HcError) as err:
                if isinstance(err, ChatError) and self.chat_id is None:
                    self.refusal = " ".join(str(err).split())
                    self.attached.set()
                    raise
                self.show_error(err)
                return True
            if chat is not None:
                self.report(chat)
            return chat is not None

    def submit(self, text: str) -> bool:
        """Send `text`, unchanged, to the chat; return whether it went.

        An idle chat, or a herdr tab that has not reported yet, is
        reported working at once, before Emacs is asked,
        so the core ties the turn to the send even while Emacs is busy:
        herdr.el waits for the core's answer to a send without serving
        anything else, so a send made from the chat's own Emacs would
        otherwise wait on itself until it timed out.  Before the chat is
        found (and the herdr tab labelled), wait for it up to
        `attach_timeout` seconds.  When Emacs fails, the chat is not
        found in time, or the herdr tab is refused, the message is lost:
        the tab reports an error until a message gets through.
        """
        with self.show_lock:
            self.submitting += 1
        failed: Exception | None = None
        try:
            if self.shown is None or self.shown.state in ("idle", "error"):
                with self.show_lock:
                    self.submit_began_turn = True
                self.show_status("running")
            if not self.attached.wait(self.attach_timeout) or self.chat_id is None:
                failed = ChatError("no chat to send to yet" if self.refusal is None
                                   else f"the herdr tab ended: {self.refusal}")
            else:
                with self.lock:
                    try:
                        self.chats.submit(self.chat_id, text)
                    except (EmacsError, ChatError) as err:
                        failed = err
        finally:
            with self.show_lock:
                self.lost = None if failed is None else View.lost(
                    self.title, " ".join(str(failed).split()))
                self.submitting -= 1
                if not self.submitting:
                    self.submit_began_turn = False
        if self.lost is not None:
            self.show(self.lost)
            return False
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

    def unlabel(self) -> None:
        """Take the labels off the herdr tab, if it put them on.

        Raise `HcError` when hc fails: the labels then stay, naming the chat.
        """
        with self.lock:
            if self.label is None or not self.labelled or self.found is None:
                return
            try:
                self.label(None)
            except HcError as err:
                raise HcError(f"the label eca.chat={self.found} stays on this herdr tab: {err}") from err
            self.labelled = False

    def close(self) -> bool:
        """Stop the chat and kill its buffer; return whether it was closed.

        Nothing is reported: the herdr tab is ending.  An error is
        ignored for the same reason.  The lock is not taken: `hc kill`
        gives the herdr tab about a second, too little to wait for a
        poll or a submit that Emacs does not answer.  For the same
        reason the close waits at most `CLOSE_WAIT` seconds for Emacs; a
        busy Emacs closes the chat once it is free, however the herdr
        tab ends.
        """
        if self.chat_id is None:
            return False
        try:
            return self.chats.close(self.chat_id, CLOSE_WAIT)
        except (EmacsError, ChatError):
            return False
