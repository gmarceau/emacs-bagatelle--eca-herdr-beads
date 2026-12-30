"""Layer 1: Ctrl-D leaves the herdr tab and keeps the chat; Ctrl-C with no turn running says so."""

import asyncio
import io
import json
from dataclasses import dataclass, field

from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.input.base import PipeInput
from prompt_toolkit.output import DummyOutput

from eca_herdr_goatbetween import tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.own_tab import OwnTab
from tests.support import ATTACH_TIMEOUT, HC_TIMEOUT, FakeEmacsclient, emacs, wait_until
from tests.unit.test_tab import run_tab

CTRL_C, CTRL_D = "\x03", "\x04"


@dataclass(frozen=True)
class LabelledTab(OwnTab):
    """An own herdr tab whose labels a list records, in place of hc."""

    labels: list[str | None] = field(default_factory=list)

    def label(self, chat_id: str | None) -> None:
        self.labels.append(chat_id)

    def others(self, chat_id: str) -> list[str]:
        return []


def own_tab() -> LabelledTab:
    """Return an own herdr tab that records its labels."""
    return LabelledTab("t1", "/s/hc.sock", timeout=HC_TIMEOUT)


def test_ctrl_d_on_an_empty_line_leaves_and_keeps_the_chat(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.LeaveKeepsTheChat
    fake_emacsclient.answer_chat("Fix", "running")
    own = own_tab()

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        pipe.send_text(CTRL_D)

    code, out = run_tab(fake_emacsclient, drive, own=own)
    assert code == 0
    # The chat and its running turn go on: nothing was stopped or closed.
    assert fake_emacsclient.called("stop") == 0
    assert fake_emacsclient.called("close") == 0
    # Its labels are off the herdr tab, so the chat can get another at once.
    assert own.labels == ["c1", None]
    assert "eca-herdr-goatbetween:" not in out


def test_ctrl_d_with_text_on_the_line_does_not_leave(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    fake_emacsclient.answer_chat("Fix", "idle")

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        # Ctrl-D deletes the character under the cursor: the "x" here.
        pipe.send_text("hellox\x02" + CTRL_D + "\r")
        wait_until(lambda: bool(fake_emacsclient.submitted()))
        fake_emacsclient.answer_chat(None)

    code, _ = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert fake_emacsclient.submitted() == ["hello"]


def test_ctrl_d_before_the_chat_is_found_leaves(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.LeaveBeforeAttach
    # Emacs closes a chat it opened for a goatbetween gone by then.
    fake_emacsclient.answer_json("goatbetween-attach", {"chat_id": "c1"}, sleep=0.5)
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Fix", "status": "idle", "turns": 0})
    own = own_tab()

    def drive(pipe: PipeInput) -> None:
        wait_until(lambda: fake_emacsclient.called("attach") > 0)
        pipe.send_text(CTRL_D)

    code, _ = run_tab(fake_emacsclient, drive, own=own)
    assert code == 0
    assert fake_emacsclient.called("close") == 0
    # Labelled as the attach ended, then unlabelled as the herdr tab left.
    assert own.labels[-1:] == [None]


def test_a_message_sent_before_ctrl_d_is_handed_over_first(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False}, sleep=0.5)
    first = json.loads(fake_emacsclient.answers_file.read_text())
    fake_emacsclient.answer_chat("Fix", "idle")
    fake_emacsclient.set_answers(first + json.loads(fake_emacsclient.answers_file.read_text()))

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        pipe.send_text("hello\r" + CTRL_D)

    code, out = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert fake_emacsclient.submitted() == ["hello"]
    assert "not delivered" not in out


def test_a_lost_message_is_said_as_the_tab_leaves(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-submit", {"error": "the chat is gone"})
    first = json.loads(fake_emacsclient.answers_file.read_text())
    fake_emacsclient.answer_chat("Fix", "idle")
    # The first answer that matches is given: the error, before answer_chat's.
    fake_emacsclient.set_answers(first + json.loads(fake_emacsclient.answers_file.read_text()))

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        pipe.send_text("hello\r")
        wait_until(lambda: bool(fake_emacsclient.submitted()))
        pipe.send_text(CTRL_D)

    code, out = run_tab(fake_emacsclient, drive)
    assert code == 0
    assert out.endswith("eca-herdr-goatbetween: message not delivered, send it again:"
                        " the chat is gone\n")


def test_the_chat_closing_takes_the_labels_off(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.ClosingTheChatEndsItsHerdrTab
    fake_emacsclient.answer_chat("Fix", "idle")
    own = own_tab()

    def drive(pipe: PipeInput) -> None:
        wait_until(fake_emacsclient.polled)
        fake_emacsclient.answer_chat(None)

    code, _ = run_tab(fake_emacsclient, drive, own=own)
    assert code == 0
    assert own.labels == ["c1", None]


def test_closed_input_leaves_the_tab_polling(fake_emacsclient: FakeEmacsclient) -> None:
    """With no terminal on stdin, the input is closed at once: that is no Ctrl-D."""
    fake_emacsclient.answer_chat("Fix", "idle")
    out = io.StringIO()

    async def main() -> int:
        with create_pipe_input() as pipe:
            pipe.close()
            with create_app_session(input=pipe, output=DummyOutput()):
                task = asyncio.create_task(tab.run(Chats(emacs(client=fake_emacsclient.path)),
                                                   "Fix", "/w", out, interval=0.05,
                                                   attach_timeout=ATTACH_TIMEOUT))
                await asyncio.to_thread(wait_until, lambda: fake_emacsclient.called("status") > 2)
                assert not task.done()
                fake_emacsclient.answer_chat(None)
                return await asyncio.wait_for(task, timeout=10)

    assert asyncio.run(main()) == 0


def test_ctrl_c_with_no_turn_running_says_ctrl_d_leaves(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    fake_emacsclient.answer_chat("Fix", "idle")

    async def main() -> tuple[str, str]:
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            t = tab.Tab(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w", io.StringIO(),
                        attach_timeout=ATTACH_TIMEOUT)
            t.goat.step()
            before = t.message()
            await t.stop(hint=True)
            return before, t.message()

    before, after = asyncio.run(main())
    assert tab.LEAVE_HINT not in before
    assert after == before.removesuffix(tab.PROMPT) + tab.LEAVE_HINT + "\n" + tab.PROMPT


def test_ctrl_c_that_stops_a_turn_says_nothing_more(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_chat("Fix", "running")

    async def main() -> str:
        with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
            t = tab.Tab(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w", io.StringIO(),
                        attach_timeout=ATTACH_TIMEOUT)
            t.goat.step()
            await t.stop(hint=True)
            return t.message()

    assert tab.LEAVE_HINT not in asyncio.run(main())
    assert fake_emacsclient.called("stop") == 1
