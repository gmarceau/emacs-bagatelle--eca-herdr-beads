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

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.goatbetween import Goatbetween

PROMPT = "> "


class Closed(Exception):
    """Raised into the editor to end it once the chat is gone."""


async def run(chats: Chats, chat: str, cwd: str, out: TextIO, interval: float = 1.0) -> int:
    """Run the tab of `chat` until the chat is gone; return the exit code.

    0 when the chat buffer was killed, 1 when Emacs refused to attach.
    `out` gets the OSC 7501 reports; prompt_toolkit draws the rest on
    the output of its app session.
    """
    loop = asyncio.get_running_loop()

    def write(text: str) -> None:
        out.write(text)
        out.flush()

    def emit(text: str) -> None:
        loop.call_soon_threadsafe(write, text)

    goat = Goatbetween(chats, chat, cwd, emit)
    session: PromptSession[str] = PromptSession(erase_when_done=True)
    done: asyncio.Future[int] = loop.create_future()
    failure: list[str] = []

    def close() -> None:
        app = session.app
        if app.is_running and app.future is not None and not app.future.done():
            app.exit(exception=Closed())

    async def poll() -> None:
        code = 0
        try:
            while await asyncio.to_thread(goat.step):
                session.app.invalidate()
                await asyncio.sleep(interval)
        except ChatError as err:
            failure.append(str(err))
            code = 1
        done.set_result(code)
        close()

    def pre_run() -> None:
        if done.done():
            close()

    poller = asyncio.create_task(poll())
    draft = ""
    while not done.done():
        try:
            text = await session.prompt_async(lambda: goat.line() + "\n" + PROMPT,
                                              default=draft, pre_run=pre_run)
        except Closed:
            break
        except (KeyboardInterrupt, EOFError):
            # Ctrl-C and Ctrl-D only clear the line for now.
            draft = ""
            continue
        draft = ""
        if text.strip() and not await asyncio.to_thread(goat.submit, text):
            draft = text
    await poller
    for message in failure:
        write(f"eca-herdr-goatbetween: {message}\n")
    return done.result()
