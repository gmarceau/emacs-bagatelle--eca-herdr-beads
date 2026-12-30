"""Layer 1: a herdr tab killed, or failing, before it found its chat leaves no chat behind."""

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.state import Goatbetween
from tests.support import ATTACH_TIMEOUT, FakeEmacsclient, emacs


def new_chat(fake: FakeEmacsclient, timeout: float = 10.0) -> Goatbetween:
    """Return the goatbetween of a new chat, on `fake`, which has `timeout` s to answer."""
    return Goatbetween(Chats(emacs(client=fake.path, timeout=timeout)), None, "/w",
                       lambda _: None, attach_timeout=ATTACH_TIMEOUT)


def test_close_before_the_chat_is_found_returns_at_once(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-failure.KillClosesTheChat.1
    # Emacs, which closes a chat it opens for a goatbetween gone meanwhile,
    # cleans up after a kill during the attach: the herdr tab only has to end.
    goat = new_chat(fake_emacsclient)
    with goat.lock:  # a poll waits on Emacs
        assert not goat.close()
    assert fake_emacsclient.calls() == []


def test_a_create_emacs_does_not_answer_fails_and_is_not_tried_again(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.GiveUpOnANewChatEmacsFailedToCreate
    # Emacs may create the chat all the same: a second try could make another.
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"}, sleep=1)
    goat = new_chat(fake_emacsclient, timeout=0.3)
    with pytest.raises(ChatError, match="could not create a new chat, and will not try again"):
        goat.step()
    assert fake_emacsclient.called("create") == 1


def test_a_create_emacs_cannot_be_reached_for_fails(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.GiveUpOnANewChatEmacsFailedToCreate
    # obligation: rule-failure.ReportTrouble.2
    fake_emacsclient.answer("goatbetween-create", "", exit=1, stderr="can't find socket")
    with pytest.raises(ChatError, match="could not create a new chat: emacsclient exited 1") as err:
        new_chat(fake_emacsclient).step()
    # Emacs never got the request: it did not create the chat.
    assert "may have created" not in str(err.value)
    assert fake_emacsclient.called("create") == 1
