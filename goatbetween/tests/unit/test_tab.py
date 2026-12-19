"""Layer 1: the tab's editor, fed keys through a pipe, on the fake emacsclient."""

import asyncio
import io
import os
import signal
import threading
from collections.abc import Callable

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.input.base import PipeInput
from prompt_toolkit.output import DummyOutput

from eca_herdr_goatbetween import tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.goatbetween import STARTING, View
from tests.support import FakeEmacsclient, wait_until

PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"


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


def typist(fake: FakeEmacsclient, *keys: str) -> Callable[[PipeInput], None]:
    """Return a driver that types `keys` once the tab polls, then ends the chat
    once something was submitted."""
    def drive(pipe: PipeInput) -> None:
        wait_until(fake.polled)
        for key in keys:
            pipe.send_text(key)
        wait_until(lambda: bool(fake.submitted()))
        fake.answer_chat(None)
    return drive


def test_a_paste_then_enter_goes_to_the_chat_whole(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_chat("Fix", "idle")
    text = '<hc from="t3 lead">line one\nline «two»</hc>'
    code, out = run_tab(fake_emacsclient,
                        typist(fake_emacsclient, PASTE_START + text + PASTE_END, "\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == [text]
    assert "state=working" in out


def test_typed_keys_build_a_line_with_backspace(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_chat("Fix", "idle")
    # A blank line is not sent.
    code, _ = run_tab(fake_emacsclient, typist(fake_emacsclient, "   \r", "hellp\x7fo\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == ["hello"]


def test_a_dumb_terminal_still_closes_the_tab(
    fake_emacsclient: FakeEmacsclient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # prompt_toolkit has another path for TERM=dumb; the tab must not take it.
    monkeypatch.setenv("TERM", "dumb")
    fake_emacsclient.answer_chat("Fix", "idle")
    code, _ = run_tab(fake_emacsclient, typist(fake_emacsclient, "hi\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == ["hi"]


def test_a_refused_attach_exits_1_and_says_why(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    code, out = run_tab(fake_emacsclient, lambda pipe: None)
    assert code == 1
    # The tab reported idle as it started, before it looked for the chat.
    assert out == (View("Fix", "idle", None, STARTING).osc()
                   + 'eca-herdr-goatbetween: 2 chats are titled "Fix"\n')


def test_the_tab_reports_before_it_asks_emacs_for_its_chat(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    """herdr.el starts the tab from the chat's Emacs and waits for its first
    report, so the tab reports idle before Emacs answers it."""
    fake_emacsclient.answer("goatbetween-attach", "", exit=1, stderr="can't find socket")

    def emacs_comes_back(pipe: PipeInput) -> None:
        wait_until(lambda: fake_emacsclient.called("attach") > 0)
        fake_emacsclient.answer_chat(None)

    code, out = run_tab(fake_emacsclient, emacs_comes_back)
    assert code == 0
    assert out.startswith(View("Fix", "idle", None, STARTING).osc()
                          + View.error("Fix", "emacsclient exited 1: can't find socket").osc())


def stopper(fake: FakeEmacsclient, stop_key: str) -> Callable[[PipeInput], None]:
    """Return a driver that types a draft, presses `stop_key`, then Enter once
    the chat was stopped; it ends the chat once the draft was submitted."""
    def drive(pipe: PipeInput) -> None:
        wait_until(fake.polled)
        pipe.send_text("draft")
        pipe.send_text(stop_key)
        wait_until(lambda: fake.called("stop") == 1)
        pipe.send_text("\r")
        wait_until(lambda: bool(fake.submitted()))
        fake.answer_chat(None)
    return drive


@pytest.mark.parametrize("stop_key", ["\x1b", "\x03"], ids=["esc", "ctrl-c"])
def test_esc_and_ctrl_c_stop_the_turn_and_keep_the_draft(
    fake_emacsclient: FakeEmacsclient, stop_key: str,
) -> None:
    fake_emacsclient.answer_chat("Fix", "running")
    code, _ = run_tab(fake_emacsclient, stopper(fake_emacsclient, stop_key))
    assert code == 0
    assert fake_emacsclient.called("stop") == 1
    assert fake_emacsclient.submitted() == ["draft"]


def test_alt_keys_edit_and_do_not_stop_the_turn(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_chat("Fix", "running")
    # Alt-b (Esc then b, in one write) moves back a word.
    code, _ = run_tab(fake_emacsclient, typist(fake_emacsclient, "hello world\x1bb!\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == ["hello !world"]
    assert fake_emacsclient.called("stop") == 0


@pytest.mark.parametrize("signum",[signal.SIGHUP, signal.SIGTERM], ids=["hup", "term"])
def test_a_hangup_closes_the_chat_and_ends_the_tab(
    fake_emacsclient: FakeEmacsclient, signum: int,
) -> None:
    fake_emacsclient.answer_chat("Fix", "running")

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        os.kill(os.getpid(), signum)

    code, _ = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert fake_emacsclient.called("close") == 1
    # The tab is gone, and so are its signal handlers.
    assert signal.getsignal(signum) in (signal.SIG_DFL, signal.default_int_handler)
