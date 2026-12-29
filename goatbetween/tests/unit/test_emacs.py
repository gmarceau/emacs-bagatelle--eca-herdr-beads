"""Layer 1: the emacsclient wrapper, on the fake emacsclient."""

import time

import pytest

from eca_herdr_goatbetween.emacs import Emacs, EmacsError
from tests.support import FakeEmacsclient


def test_eval_passes_socket_and_expression(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer("eca-chat", '"Fix the tests"')
    emacs = Emacs(client=fake_emacsclient.path, socket="/tmp/s")
    assert emacs.eval("(eca-chat-title)") == '"Fix the tests"'
    assert fake_emacsclient.calls() == [["-s", "/tmp/s", "-e", "(eca-chat-title)"]]


def test_eval_raises_when_emacsclient_fails(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket\n")
    with pytest.raises(EmacsError, match="emacsclient exited 1: can't find socket$"):
        Emacs(client=fake_emacsclient.path).eval("(boom)")


def test_eval_raises_when_emacs_does_not_answer_in_time(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: config-default.emacs_timeout
    fake_emacsclient.answer("", "t", sleep=5)
    began = time.monotonic()
    with pytest.raises(EmacsError, match="Emacs gave no answer within 0.3 s"):
        Emacs(client=fake_emacsclient.path, timeout=0.3).eval("(hang)")
    assert time.monotonic() - began < 2


def test_a_call_may_allow_more_time(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer("", "t", sleep=0.5)
    assert Emacs(client=fake_emacsclient.path, timeout=0.1).eval("(slow)", timeout=3) == "t"
