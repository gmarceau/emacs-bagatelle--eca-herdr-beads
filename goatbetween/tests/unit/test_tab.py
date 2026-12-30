"""Layer 1: the herdr tab's editor, fed keys through a pipe, on the fake emacsclient."""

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

from eca_herdr_goatbetween import state as gb
from eca_herdr_goatbetween import tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.osc import title
from eca_herdr_goatbetween.own_tab import OwnTab
from eca_herdr_goatbetween.state import View
from tests.support import ATTACH_TIMEOUT, FakeEmacsclient, emacs, wait_until

PASTE_START, PASTE_END = "\x1b[200~", "\x1b[201~"


def run_tab(fake: FakeEmacsclient, drive: Callable[[PipeInput], None],
            chat: str | None = "Fix", own: OwnTab | None = None) -> tuple[int, str]:
    """Run the herdr tab of `chat` (None: a new chat) on piped keys; `drive` types on another thread.

    `own` is the herdr tab it runs in, if any.

    Return the exit code and what went to `out`.
    """
    out = io.StringIO()

    async def main(pipe: PipeInput) -> int:
        with create_app_session(input=pipe, output=DummyOutput()):
            return await tab.run(Chats(emacs(client=fake.path)), chat, "/w", out,
                                 interval=0.05, own=own, attach_timeout=ATTACH_TIMEOUT)

    with create_pipe_input() as pipe:
        driver = threading.Thread(target=drive, args=(pipe,))
        driver.start()
        code = asyncio.run(asyncio.wait_for(main(pipe), timeout=20))
        driver.join()
    return code, out.getvalue()


def typist(fake: FakeEmacsclient, *keys: str) -> Callable[[PipeInput], None]:
    """Return a driver that types `keys` once the herdr tab polls, then ends
    the chat once something was submitted."""
    def drive(pipe: PipeInput) -> None:
        wait_until(fake.polled)
        for key in keys:
            pipe.send_text(key)
        wait_until(lambda: bool(fake.submitted()))
        fake.answer_chat(None)
    return drive


def test_a_paste_then_enter_goes_to_the_chat_whole(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.TextArrivesUnchanged
    fake_emacsclient.answer_chat("Fix", "idle")
    text = '<hc from="t3 lead">line one\nline «two»</hc>'
    code, out = run_tab(fake_emacsclient,
                        typist(fake_emacsclient, PASTE_START + text + PASTE_END, "\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == [text]
    assert "state=working" in out


def test_typed_keys_build_a_line_with_backspace(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.AcceptTypedMessage
    # obligation: rule-failure.AcceptTypedMessage.2
    # obligation: rule-failure.AcceptMessage.2
    # obligation: rule-entity-creation.AcceptTypedMessage.1
    # obligation: surface-provides.HerdrTabForPeople
    fake_emacsclient.answer_chat("Fix", "idle")
    # A blank line is not sent. hc send pastes into the herdr tab and presses
    # Enter, so a blank send is dropped too: the tab cannot tell them apart.
    code, _ = run_tab(fake_emacsclient, typist(fake_emacsclient, "   \r", "hellp\x7fo\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == ["hello"]


def test_a_dumb_terminal_still_closes_the_tab(
    fake_emacsclient: FakeEmacsclient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # prompt_toolkit has another path for TERM=dumb; the herdr tab must not take it.
    monkeypatch.setenv("TERM", "dumb")
    fake_emacsclient.answer_chat("Fix", "idle")
    code, _ = run_tab(fake_emacsclient, typist(fake_emacsclient, "hi\r"))
    assert code == 0
    assert fake_emacsclient.submitted() == ["hi"]


def fails(entry: str, error: str) -> Callable[[FakeEmacsclient], None]:
    """Return what makes Emacs answer the entry point `entry` with `error`."""
    return lambda fake: fake.answer_json(f"goatbetween-{entry}", {"error": error})


def unreachable(fake: FakeEmacsclient) -> None:
    """Make emacsclient fail to reach Emacs."""
    fake.answer("", "", exit=1, stderr="can't find socket")


@pytest.mark.parametrize(("chat", "refuse", "said"), [
    ("Fix", fails("attach", '2 chats are titled "Fix": c1, c2; name one by its id'),
     '2 chats are titled "Fix": c1, c2; name one by its id'),
    ("Fix", fails("attach", "No live or saved ECA chat has the id x"),
     "No live or saved ECA chat has the id x"),
    ("Fix", fails("attach", "The ECA server of /a failed chat/list (waiting at most 10s): down"),
     "The ECA server of /a failed chat/list (waiting at most 10s): down"),
    (None, fails("create", "No ECA session holds /w; the sessions hold: /a"),
     "No ECA session holds /w; the sessions hold: /a"),
    (None, unreachable, "could not create a new chat: emacsclient exited 1: can't find socket"),
], ids=["ambiguous title", "unknown id", "server fails", "outside every session",
        "emacs fails to create"])
def test_a_refused_attach_exits_1_and_says_why(
    fake_emacsclient: FakeEmacsclient, chat: str | None,
    refuse: Callable[[FakeEmacsclient], None], said: str,
) -> None:
    # obligation: transition-edge.HerdrTab.starting.ended
    # obligation: rule-success.RefuseAmbiguousTitle
    # obligation: when-set.RefuseAmbiguousTitle.HerdrTab.outcome
    # obligation: when-set.RefuseUnknownId.HerdrTab.outcome
    # obligation: when-set.RefuseWhenSavedChatsCannotBeSearched.HerdrTab.outcome
    # obligation: when-set.RefuseNewChatOutsideEverySession.HerdrTab.outcome
    # obligation: when-set.GiveUpOnANewChatEmacsFailedToCreate.HerdrTab.outcome
    refuse(fake_emacsclient)
    code, out = run_tab(fake_emacsclient, lambda pipe: None, chat)
    assert code == 1
    # The herdr tab reported nothing, it only titled itself: herdr-core then
    # gives up on the task it holds.
    assert out == title(gb.Goatbetween.starting_title(chat)) + f"eca-herdr-goatbetween: {said}\n"


def test_trouble_finding_the_chat_is_the_first_report(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.StartHerdrTab
    # obligation: rule-entity-creation.StartHerdrTab.1
    # obligation: rule-success.ReportTrouble
    """The herdr tab reports nothing until it has its chat, but an Emacs it
    cannot reach shows at once, as an error."""
    fake_emacsclient.answer("goatbetween-attach", "", exit=1, stderr="can't find socket")

    def emacs_comes_back(pipe: PipeInput) -> None:
        wait_until(lambda: fake_emacsclient.called("attach") > 0)
        fake_emacsclient.answer_chat(None)

    code, out = run_tab(fake_emacsclient, emacs_comes_back)
    assert code == 0
    assert out.startswith(
        title("Fix") + View.error("Fix", "emacsclient exited 1: can't find socket").osc())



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
    # obligation: rule-success.InterruptStopsTheTurn
    # obligation: surface-provides.HerdrTabForPeople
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
    # obligation: rule-success.KillClosesTheChat
    # obligation: rule-failure.KillBeforeAttach.1
    fake_emacsclient.answer_chat("Fix", "running")

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        os.kill(os.getpid(), signum)

    code, _ = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert fake_emacsclient.called("close") == 1
    # The herdr tab is gone, and so are its signal handlers.
    assert signal.getsignal(signum) in (signal.SIG_DFL, signal.default_int_handler)


def test_a_hangup_before_the_chat_is_found_ends_the_tab_and_closes_nothing(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: when-set.KillBeforeAttach.HerdrTab.outcome
    # The herdr tab ends as a finished one once Emacs answers; Emacs closes the
    # chat it opened for a herdr tab gone by then (the ERT and live tests).
    fake_emacsclient.answer_json("goatbetween-attach", {"chat_id": "c1"}, sleep=0.5)

    def drive(pipe: PipeInput) -> None:
        wait_until(lambda: fake_emacsclient.called("attach") > 0)
        os.kill(os.getpid(), signal.SIGHUP)

    code, out = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert fake_emacsclient.called("close") == 0
    assert "eca-herdr-goatbetween:" not in out
