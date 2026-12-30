"""Layer 1: turn ends and refusals while a message waits (dotfiles-v9t.3)."""

import time
from functools import partial

import pytest
from prompt_toolkit.input.base import PipeInput

from eca_herdr_goatbetween.chat import ChatError, ChatState
from eca_herdr_goatbetween.state import View
from tests.support import Background, FakeEmacsclient, HeldChats, goatbetween, wait_until
from tests.unit.test_state import osc
from tests.unit.test_tab import run_tab


def test_a_turn_end_shows_while_a_message_is_handed_to_emacs() -> None:
    # obligation: rule-success.ReportTurnEndBeforeQueuedTurn
    """A queued turn starts while a send to the working chat waits for the
    lock: the core still sees the turn before it end."""
    chats = HeldChats(ChatState("Fix", "running", 0))
    goat, reports = goatbetween(chats)
    goat.step()
    assert reports == [osc("Fix", "running")]
    chats.hold = True
    chats.answer = ChatState("Fix", "running", 1)
    poll = Background(goat.step)
    assert chats.polling.wait(5)
    submit = Background(partial(goat.submit, "go"))
    wait_until(lambda: goat.submitting == 1)
    chats.release.set()
    poll.result(5)
    submit.result(5)
    assert reports == [osc("Fix", "running"), osc("Fix", "idle"), osc("Fix", "running")]


def test_a_turn_end_read_before_a_send_does_not_end_its_turn() -> None:
    """The herdr tab showed idle and a send reported working: a poll that
    read a turn end before the send must not end the send's turn in the
    core, which saw no turn running before it."""
    chats = HeldChats(ChatState("Fix", "idle", 0))
    goat, reports = goatbetween(chats)
    goat.step()
    chats.hold = True
    chats.answer = ChatState("Fix", "running", 1)
    poll = Background(goat.step)
    assert chats.polling.wait(5)
    submit = Background(partial(goat.submit, "go"))
    wait_until(lambda: reports[-1] == osc("Fix", "running"))
    chats.release.set()
    poll.result(5)
    submit.result(5)
    assert reports == [osc("Fix", "idle"), osc("Fix", "running")]


class RefusingChats(HeldChats):
    """Chats that refuse to attach once `release` is set."""

    def attach(self, chat: str, cwd: str) -> str:
        self.polling.set()
        self.release.wait(5)
        raise ChatError("No live or saved ECA chat has the id x")


def test_a_refusal_loses_a_waiting_message_at_once() -> None:
    # obligation: rule-success.LoseMessagesOfARefusedHerdrTab
    chats = RefusingChats(ChatState("Fix", "running", 0))
    goat, reports = goatbetween(chats, attach_timeout=30)
    poll = Background(goat.step)
    assert chats.polling.wait(5)
    submit = Background(partial(goat.submit, "go"))
    wait_until(lambda: goat.submitting == 1)
    start = time.monotonic()
    chats.release.set()
    with pytest.raises(ChatError):
        poll.result(5)
    assert submit.result(5) is False
    assert time.monotonic() - start < 2
    lost = View.lost("Fix", "the herdr tab ended: No live or saved ECA chat has the id x")
    assert goat.lost == lost
    assert reports == [osc("Fix", "running"), lost.osc()]


def test_a_refused_tab_with_a_waiting_line_ends_at_once_and_says_both(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.LoseMessagesOfARefusedHerdrTab
    """The real herdr tab, on the fake emacsclient: a line typed before Emacs
    refuses the attach does not keep it up for attach_timeout."""
    fake_emacsclient.answer_json(
        "goatbetween-attach", {"error": "No live or saved ECA chat has the id x"}, sleep=1.0)

    def type_early(pipe: PipeInput) -> None:
        wait_until(lambda: fake_emacsclient.called("attach") > 0)
        pipe.send_text("go\r")

    start = time.monotonic()
    code, out = run_tab(fake_emacsclient, type_early)
    assert time.monotonic() - start < 10
    assert code == 1
    assert out.endswith(
        "eca-herdr-goatbetween: No live or saved ECA chat has the id x\n"
        "eca-herdr-goatbetween: message not delivered, send it again:"
        " the herdr tab ended: No live or saved ECA chat has the id x\n")
    assert fake_emacsclient.submitted() == []
