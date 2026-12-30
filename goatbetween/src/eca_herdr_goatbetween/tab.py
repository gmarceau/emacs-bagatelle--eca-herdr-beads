"""The goatbetween's herdr tab: the status line over a one-line editor.

prompt_toolkit draws the herdr tab and reads its keys.  It turns on
bracketed paste, so the text `hc send` pastes arrives whole, newlines
included, and the Enter `hc send` presses after it submits it.  A
person can also type into the herdr tab: Enter submits the line.  A
poll of the chat runs beside the editor, on a thread, about once a
second.

Esc (the stop key `hc interrupt` presses) and Ctrl-C stop the chat's
running turn and keep the draft; a Ctrl-C with no turn to stop says
how to leave.  Ctrl-D on an empty line leaves: the herdr tab ends and
the chat stays open in Emacs, its turn going on.  A hangup (`hc kill`
sends one, then SIGTERM, then SIGKILL) or SIGTERM stops the chat,
kills its buffer and ends the herdr tab.  With no terminal on stdin,
the input is closed at once: the herdr tab has no editor, only the
poll.
"""

import asyncio
import signal
from typing import TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.application import get_app_session
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.own_tab import HcError, OwnTab
from eca_herdr_goatbetween.state import Goatbetween

# The signals that end the herdr tab: its terminal hung up, or a kill.
HANGUP_SIGNALS = (signal.SIGHUP, signal.SIGTERM)

PROMPT = "> "

# What the herdr tab says under its status line after a Ctrl-C with no turn to stop.
LEAVE_HINT = "no turn to stop · Ctrl-D on an empty line leaves this herdr tab (the chat stays open)"


class Closed(Exception):
    """Raised into the editor to end it once the chat is gone."""


class Left(Exception):
    """Raised by the editor on Ctrl-D on an empty line: the herdr tab leaves its chat."""


class Tab:
    """The herdr tab of one chat: the poll and the editor, on one event loop.

    `out` gets the OSC 7501 reports and the last words; prompt_toolkit
    draws the rest on the output of its app session.
    """

    def __init__(self, chats: Chats, chat: str | None, cwd: str, out: TextIO,
                 interval: float = 1.0, own: OwnTab | None = None, model: str = "",
                 agent: str = "", *, attach_timeout: float,
                 layout_timeout: float | None = None) -> None:
        self.loop = asyncio.get_running_loop()
        self.out = out
        self.own = own
        self.cwd = cwd
        self.layout_timeout = layout_timeout
        self.interval = interval
        self.goat = Goatbetween(chats, chat, cwd, self.emit,
                                label=None if own is None else own.label,
                                others=None if own is None else own.others,
                                attach_timeout=attach_timeout, model=model, agent=agent)
        # Naming the output keeps prompt_toolkit off its path for a dumb
        # terminal (TERM=dumb), which runs an app other than
        # `session.app`, so the herdr tab could never close its editor.
        # The herdr tab draws its line with cursor moves either way.
        self.session: PromptSession[str] = PromptSession(
            erase_when_done=True, output=get_app_session().output,
            key_bindings=self.key_bindings(), eof_exception=Left)
        self.done: asyncio.Future[int] = self.loop.create_future()
        self.failure: str | None = None
        self.closing: asyncio.Future[None] | None = None
        self.hint: str | None = None

    def key_bindings(self) -> KeyBindings:
        """Return the herdr tab's own keys: Esc and Ctrl-C stop the chat's turn.

        Ctrl-D is prompt_toolkit's: on an empty line it raises `Left`.
        """
        keys = KeyBindings()

        # Not eager, so Alt keys (Esc then a key) keep their meaning: a
        # lone Esc stops after prompt_toolkit's escape timeouts, ~1.5 s.
        @keys.add("escape")
        def _stop(event: KeyPressEvent) -> None:
            event.app.create_background_task(self.stop())

        @keys.add("c-c")
        def _stop_or_hint(event: KeyPressEvent) -> None:
            event.app.create_background_task(self.stop(hint=True))

        return keys

    async def stop(self, hint: bool = False) -> None:
        """Stop the chat's running turn; the draft stays.

        With `hint`, show `LEAVE_HINT` when there was no turn to stop,
        until a line is entered.
        """
        stopped = await asyncio.to_thread(self.goat.stop)
        if hint and not stopped:
            self.hint = LEAVE_HINT
            self.session.app.invalidate()

    def finish(self, code: int) -> None:
        """End the herdr tab with exit code `code`, unless it is ending already."""
        if not self.done.done():
            self.done.set_result(code)
        self.close_editor()

    def hang_up(self) -> None:
        """Close the chat and end the herdr tab, on a hangup or SIGTERM.

        `hc kill` sends SIGKILL about a second after the hangup, so the
        chat is closed first, before anything is drawn.  Before the chat
        is found, and found to have no other herdr tab, there is nothing
        to close: this herdr tab ends once Emacs answers, and Emacs
        closes a chat it opened for one gone by then.
        """
        if self.closing is None:
            self.closing = asyncio.ensure_future(self.close())

    async def close(self) -> None:
        """Stop the chat, kill its buffer and end the herdr tab with exit code 0."""
        await asyncio.to_thread(self.goat.close)
        self.finish(0)

    def write(self, text: str) -> None:
        """Write `text` to the herdr tab now."""
        self.out.write(text)
        self.out.flush()

    def emit(self, text: str) -> None:
        """Write `text` to the herdr tab from any thread, on the event loop."""
        self.loop.call_soon_threadsafe(self.write, text)

    def message(self) -> str:
        """Return what the editor shows above and before the draft."""
        hint = "" if self.hint is None else self.hint + "\n"
        return self.goat.line() + "\n" + hint + PROMPT

    def close_editor(self) -> None:
        """End the editor if it is running."""
        app = self.session.app
        if app.is_running and app.future is not None and not app.future.done():
            app.exit(exception=Closed())

    def close_editor_if_done(self) -> None:
        """End the editor as it starts if the chat is gone already."""
        if self.done.done():
            self.close_editor()

    async def poll(self) -> None:
        """Poll the chat until it is gone or Emacs refuses it; then end the editor."""
        try:
            while not self.done.done() and await asyncio.to_thread(self.goat.step):
                self.session.app.invalidate()
                await asyncio.sleep(self.interval)
        except ChatError as err:
            self.failure = str(err)
            self.finish(1)
        else:
            self.finish(0)

    async def read_line(self) -> str | None:
        """Return the next line entered; None once the editor ends.

        It ends when the herdr tab closes, on Ctrl-D on an empty line,
        which ends the tab, and when the input is closed (no terminal on
        stdin): the poll goes on alone.
        """
        try:
            return await self.session.prompt_async(
                self.message, pre_run=self.close_editor_if_done)
        except Left:
            self.finish(0)
            return None
        except (Closed, EOFError):
            return None

    async def submit(self, text: str) -> None:
        """Send `text` to the chat, unless it is blank."""
        if text.strip():
            await asyncio.to_thread(self.goat.submit, text)

    async def edit(self) -> None:
        """Read lines and submit them until the herdr tab closes.

        A line that could not go is not kept: the herdr tab reports the
        loss, and the sender sends it again (see `Goatbetween.submit`).
        """
        while not self.done.done():
            text = await self.read_line()
            if text is None:
                return
            self.hint = None
            await self.submit(text)

    async def run(self) -> int:
        """Run the poll and the editor until the chat is gone or the herdr tab leaves it;
        return the exit code.

        Unless the herdr tab hung up or was refused, it then takes its
        labels off: the shell it ran in, if it lives on, is no herdr tab
        of the chat.
        A message that did not reach the chat is said last.
        """
        for signum in HANGUP_SIGNALS:
            self.loop.add_signal_handler(signum, self.hang_up)
        self.write(self.goat.first_title())
        shown = asyncio.create_task(self.show_in_herdr())
        try:
            poller = asyncio.create_task(self.poll())
            await self.edit()
            await poller
            if self.closing is not None:
                await self.closing
            elif self.failure is None:
                await self.unlabel()
        finally:
            shown.cancel()  # its thread runs out alone: the herdr tab is ending
            for signum in HANGUP_SIGNALS:
                self.loop.remove_signal_handler(signum)
        if self.failure is not None:
            self.write(f"eca-herdr-goatbetween: {self.failure}\n")
        if self.goat.lost is not None:
            self.write(f"eca-herdr-goatbetween: {self.goat.lost.words}\n")
        return self.done.result()

    async def show_in_herdr(self) -> None:
        """Give the herdr tab a place in Herdr when it has none (see `OwnTab.show_in_herdr`).

        Beside the poll and the editor, so the chat's first report never
        waits for Herdr's layout.  Only with a `layout_timeout`; a failure
        is said under the status line, as a hint, until a line is entered;
        the herdr tab goes on without a place in Herdr.
        """
        if self.own is None or self.layout_timeout is None:
            return
        try:
            await asyncio.to_thread(self.own.show_in_herdr, self.cwd, self.layout_timeout)
        except HcError as err:
            self.hint = f"no Herdr tab: {err}"
            self.session.app.invalidate()

    async def unlabel(self) -> None:
        """Take the herdr tab's labels off; say so when hc cannot."""
        try:
            await asyncio.to_thread(self.goat.unlabel)
        except HcError as err:
            self.write(f"eca-herdr-goatbetween: {err}\n")


async def run(chats: Chats, chat: str | None, cwd: str, out: TextIO, interval: float = 1.0,
              own: OwnTab | None = None, model: str = "", agent: str = "", *,
              attach_timeout: float, layout_timeout: float | None = None) -> int:
    """Run the herdr tab of `chat` until the chat is gone; return the exit code.

    A `chat` of None is a new chat, created when the herdr tab starts,
    with `model` and `agent` (empty: the ECA session's defaults).

    `own` is the herdr tab this runs in, if any: it gets labelled
    with the chat's id, and, given a `layout_timeout`, with a place in
    Herdr when it has none (see `OwnTab.show_in_herdr`).  0 when the chat buffer was killed or the herdr
    tab hung up or left it (Ctrl-D), 1 when Emacs refused to attach or
    the chat has a herdr tab already.
    """
    return await Tab(chats, chat, cwd, out, interval, own, model, agent,
                     attach_timeout=attach_timeout, layout_timeout=layout_timeout).run()
