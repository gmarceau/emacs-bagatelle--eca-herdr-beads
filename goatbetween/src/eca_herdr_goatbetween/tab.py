"""The goatbetween's tab: the status line over a one-line editor.

prompt_toolkit draws the tab and reads its keys.  It turns on
bracketed paste, so the text `hc send` pastes arrives whole, newlines
included, and the Enter `hc send` presses after it submits it.  A
person can also type into the tab: Enter submits the line.  A poll of
the chat runs beside the editor, on a thread, about once a second.
"""

import asyncio
from typing import TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.application import get_app_session

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.goatbetween import Goatbetween

PROMPT = "> "


class Closed(Exception):
    """Raised into the editor to end it once the chat is gone."""


class Tab:
    """The tab of one chat: the poll and the editor, on one event loop.

    `out` gets the OSC 7501 reports and the last words; prompt_toolkit
    draws the rest on the output of its app session.
    """

    def __init__(self, chats: Chats, chat: str, cwd: str, out: TextIO,
                 interval: float = 1.0) -> None:
        self.loop = asyncio.get_running_loop()
        self.out = out
        self.interval = interval
        self.goat = Goatbetween(chats, chat, cwd, self.emit)
        # Naming the output keeps prompt_toolkit off its path for a dumb
        # terminal (TERM=dumb), which runs an app other than
        # `session.app`, so the tab could never close its editor.  The
        # tab draws its line with cursor moves either way.
        self.session: PromptSession[str] = PromptSession(
            erase_when_done=True, output=get_app_session().output)
        self.done: asyncio.Future[int] = self.loop.create_future()
        self.failure: str | None = None

    def write(self, text: str) -> None:
        """Write `text` to the tab now."""
        self.out.write(text)
        self.out.flush()

    def emit(self, text: str) -> None:
        """Write `text` to the tab from any thread, on the event loop."""
        self.loop.call_soon_threadsafe(self.write, text)

    def message(self) -> str:
        """Return what the editor shows above and before the draft."""
        return self.goat.line() + "\n" + PROMPT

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
        code = 0
        try:
            while await asyncio.to_thread(self.goat.step):
                self.session.app.invalidate()
                await asyncio.sleep(self.interval)
        except ChatError as err:
            self.failure = str(err)
            code = 1
        self.done.set_result(code)
        self.close_editor()

    async def read_line(self, draft: str) -> str | None:
        """Return the next line entered, starting from `draft`; None once the tab closes.

        Ctrl-C and Ctrl-D only clear the line for now: they return "".
        """
        try:
            return await self.session.prompt_async(
                self.message, default=draft, pre_run=self.close_editor_if_done)
        except Closed:
            return None
        except (KeyboardInterrupt, EOFError):
            return ""

    async def submit(self, text: str) -> bool:
        """Send `text` to the chat; return False when it could not go.

        A blank line is not sent, and counts as gone.
        """
        return not text.strip() or await asyncio.to_thread(self.goat.submit, text)

    async def edit(self) -> None:
        """Read lines and submit them until the tab closes.

        A line that could not go stays in the editor.
        """
        draft = ""
        while not self.done.done():
            text = await self.read_line(draft)
            if text is None:
                return
            draft = "" if await self.submit(text) else text

    async def run(self) -> int:
        """Run the poll and the editor until the chat is gone; return the exit code."""
        poller = asyncio.create_task(self.poll())
        await self.edit()
        await poller
        if self.failure is not None:
            self.write(f"eca-herdr-goatbetween: {self.failure}\n")
        return self.done.result()


async def run(chats: Chats, chat: str, cwd: str, out: TextIO, interval: float = 1.0) -> int:
    """Run the tab of `chat` until the chat is gone; return the exit code.

    0 when the chat buffer was killed, 1 when Emacs refused to attach.
    """
    return await Tab(chats, chat, cwd, out, interval).run()
