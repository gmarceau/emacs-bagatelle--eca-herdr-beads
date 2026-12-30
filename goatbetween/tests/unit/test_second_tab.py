"""Layer 1: a second herdr tab for a chat, racing the first (dotfiles-v9t.2).

A herdr tab killed while it checks for another must not close the
other's chat, and of two herdr tabs attaching to one chat at once at most one
keeps it.  The fake hc here keeps labels in a dict, as the core does.
"""

import threading
from functools import partial

import pytest

from eca_herdr_goatbetween.chat import ChatError
from eca_herdr_goatbetween.own_tab import HcError
from eca_herdr_goatbetween.state import Goatbetween
from tests.support import Background, FakeEmacsclient, goatbetween


def test_a_kill_during_the_check_leaves_the_first_tabs_chat_open(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.KillBeforeAttach
    # A chat open before this herdr tab came, with one of its own: hc ls is slow.
    checking, answer = threading.Event(), threading.Event()

    def others(chat_id: str) -> list[str]:
        checking.set()
        assert answer.wait(5)
        return ["t5"]

    goat, _ = goatbetween(fake_emacsclient.chats(), label=lambda _: None, others=others)
    fake_emacsclient.answer_chat("Fix", "idle")
    poll = Background(goat.step)
    assert checking.wait(5)
    # hc kill: the hangup closes the chat without the lock.
    closed = goat.close()
    answer.set()
    assert not closed
    assert fake_emacsclient.called("close") == 0
    with pytest.raises(ChatError, match="already has herdr tab t5"):
        poll.result(5)


class FakeCore:
    """The labels of a core's herdr tabs, which `hc label` sets and `hc ls --label` lists."""

    def __init__(self) -> None:
        self.labels: dict[str, str] = {}
        self.lock = threading.Lock()

    def label(self, terminal: str, chat_id: str | None) -> None:
        with self.lock:
            if chat_id is None:
                self.labels.pop(terminal, None)
            else:
                self.labels[terminal] = chat_id

    def others(self, terminal: str, chat_id: str) -> list[str]:
        with self.lock:
            return [t for t, c in self.labels.items() if c == chat_id and t != terminal]


def test_of_two_tabs_attaching_at_once_at_most_one_keeps_the_chat(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: entity-relationship.Chat.herdr_tab
    # Both herdr tabs ask hc before either has its answer: the worst order.
    core = FakeCore()
    both_asking = threading.Barrier(2, timeout=5)

    def tab(terminal: str) -> Goatbetween:
        def others(chat_id: str) -> list[str]:
            answer = core.others(terminal, chat_id)
            both_asking.wait()
            return answer

        goat, _ = goatbetween(fake_emacsclient.chats(), label=lambda c: core.label(terminal, c),
                              others=others)
        return goat

    fake_emacsclient.answer_chat("Fix", "idle")
    tabs = {"t1": tab("t1"), "t2": tab("t2")}

    def step(terminal: str) -> bool | ChatError:
        try:
            return tabs[terminal].step()
        except ChatError as err:
            return err

    runs = {t: Background(partial(step, t)) for t in tabs}
    outcomes = {t: run.result(10) for t, run in runs.items()}
    kept = [t for t, outcome in outcomes.items() if outcome is True]
    refused = {t: str(outcome) for t, outcome in outcomes.items()
               if isinstance(outcome, ChatError)}
    assert len(kept) <= 1
    for terminal, why in refused.items():
        other = "t2" if terminal == "t1" else "t1"
        assert f"already has herdr tab {other}" in why
    # A refused herdr tab takes its label off: hc ls names only the one that kept the chat.
    assert sorted(core.labels) == sorted(kept)


def test_a_refused_tab_whose_label_hc_cannot_remove_says_so(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    def label(chat_id: str | None) -> None:
        if chat_id is None:
            raise HcError("hc label exited 1: no core")

    goat, _ = goatbetween(fake_emacsclient.chats(), label=label, others=lambda c: ["t5"])
    fake_emacsclient.answer_chat("Fix", "idle")
    with pytest.raises(ChatError, match="already has herdr tab t5.*label.*no core"):
        goat.step()

