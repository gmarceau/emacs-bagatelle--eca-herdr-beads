"""Layer 1: a second herdr tab for a chat, racing the first (dotfiles-v9t.2).

A herdr tab killed while it checks for another must not close the
other's chat, and of two herdr tabs attaching to one chat at once at most one
keeps it.  The fake hc here keeps labels in a dict, as the core does.
"""

import threading

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.own_tab import HcError
from eca_herdr_goatbetween.state import Goatbetween
from tests.support import ATTACH_TIMEOUT, FakeEmacsclient, emacs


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

    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, label=lambda _: None, others=others,
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    errors: list[Exception] = []

    def step() -> None:
        try:
            goat.step()
        except ChatError as err:
            errors.append(err)

    poll = threading.Thread(target=step)
    poll.start()
    assert checking.wait(5)
    # hc kill: the hangup closes the chat without the lock.
    closed = goat.close()
    answer.set()
    poll.join(5)
    assert not closed
    assert fake_emacsclient.called("close") == 0
    assert len(errors) == 1 and "already has herdr tab t5" in str(errors[0])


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

        return Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                           lambda _: None, label=lambda c: core.label(terminal, c),
                           others=others, attach_timeout=ATTACH_TIMEOUT)

    fake_emacsclient.answer_chat("Fix", "idle")
    tabs = {"t1": tab("t1"), "t2": tab("t2")}
    kept: list[str] = []
    refused: dict[str, str] = {}

    def step(terminal: str) -> None:
        try:
            if tabs[terminal].step():
                kept.append(terminal)
        except ChatError as err:
            refused[terminal] = str(err)

    threads = [threading.Thread(target=step, args=(t,)) for t in tabs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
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

    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, label=label, others=lambda c: ["t5"],
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    with pytest.raises(ChatError, match="already has herdr tab t5.*label.*no core"):
        goat.step()

