"""Layer 1: the tab's editor, fed keys through a pipe, on the fake emacsclient."""

import asyncio
import base64
import io
import threading
from collections.abc import Callable

from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.input.base import PipeInput
from prompt_toolkit.output import DummyOutput

from eca_herdr_goatbetween import tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from tests.support import FakeEmacsclient, wait_for

PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"


def chat(fake: FakeEmacsclient, live: bool) -> None:
    fake.reset()
    fake.answer_json("goatbetween-attach", {"chat_id": "c1", "title": "Fix"})
    fake.answer_json("goatbetween-submit", {"queued": False})
    fake.answer_json("goatbetween-status",
                     {"live": live, "title": "Fix", "status": "idle", "turns": 0})


def submitted(fake: FakeEmacsclient) -> list[str]:
    """Return the texts the tab submitted so far, decoded."""
    texts = []
    for call in fake.calls():
        if "goatbetween-submit" in call[-1]:
            texts.append(base64.b64decode(call[-1].split('"')[3]).decode())
    return texts


def run_tab(fake: FakeEmacsclient, drive: Callable[[PipeInput], None]) -> tuple[int, str]:
    """Run the tab on piped keys; `drive` types on another thread.

    Return the exit code and what went to `out`.
    """
    out = io.StringIO()

    async def main(pipe: PipeInput) -> int:
        with create_app_session(input=pipe, output=DummyOutput()):
            return await tab.run(Chats(Emacs(client=fake.path)), "Fix", "/w", out,
                                 interval=0.05)

    with create_pipe_input() as pipe:
        driver = threading.Thread(target=drive, args=(pipe,))
        driver.start()
        code = asyncio.run(asyncio.wait_for(main(pipe), timeout=20))
        driver.join()
    return code, out.getvalue()


def test_a_paste_then_enter_goes_to_the_chat_whole(fake_emacsclient: FakeEmacsclient) -> None:
    chat(fake_emacsclient, True)
    text = '<hc from="t3 lead">line one\nline «two»</hc>'

    def drive(pipe: PipeInput) -> None:
        wait_for(lambda: True if any("status" in c[-1] for c in fake_emacsclient.calls())
                 else None)
        pipe.send_text(PASTE_START + text + PASTE_END)
        pipe.send_text("\r")
        wait_for(lambda: submitted(fake_emacsclient) or None)
        chat(fake_emacsclient, False)

    code, out = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert submitted(fake_emacsclient) == [text]
    assert "state=working" in out


def test_typed_keys_build_a_line_with_backspace(fake_emacsclient: FakeEmacsclient) -> None:
    chat(fake_emacsclient, True)

    def drive(pipe: PipeInput) -> None:
        wait_for(lambda: True if any("status" in c[-1] for c in fake_emacsclient.calls())
                 else None)
        pipe.send_text("hellp\x7fo\r")
        pipe.send_text("   \r")  # A blank line is not sent.
        wait_for(lambda: submitted(fake_emacsclient) or None)
        chat(fake_emacsclient, False)

    code, _ = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert submitted(fake_emacsclient) == ["hello"]


def test_a_refused_attach_exits_1_and_says_why(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    code, out = run_tab(fake_emacsclient, lambda pipe: None)
    assert code == 1
    assert out == 'eca-herdr-goatbetween: 2 chats are titled "Fix"\n'
