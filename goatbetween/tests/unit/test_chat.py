"""Layer 1: the goatbetween entry points, called on the fake emacsclient."""

import base64
import os
import time
from collections.abc import Callable

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState, decode, elisp_string
from eca_herdr_goatbetween.emacs import Emacs, EmacsError
from tests.support import FakeEmacsclient, wait_until


def chats(fake: FakeEmacsclient) -> Chats:
    return Chats(Emacs(client=fake.path, socket="/tmp/s"))


def test_elisp_string_escapes_quotes_and_backslashes() -> None:
    assert elisp_string('say "hi" \\ bye') == '"say \\"hi\\" \\\\ bye"'


def test_decode_rejects_what_is_not_a_string() -> None:
    with pytest.raises(ChatError, match="unexpected answer"):
        decode("nil")


@pytest.mark.parametrize("printed", ['"not base64!"', '"' + "W10=" + '"', '"/w=="'])
def test_decode_turns_a_malformed_answer_into_chat_error(printed: str) -> None:
    with pytest.raises(ChatError, match="unexpected answer"):
        decode(printed)


def test_attach_sends_chat_cwd_and_pid(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-entity-creation.StartHerdrTab.1
    fake_emacsclient.answer_json("goatbetween-attach", {"chat_id": "c1"})
    assert chats(fake_emacsclient).attach('Fix "it"', "/w") == "c1"
    assert fake_emacsclient.calls() == [
        ["-s", "/tmp/s", "-e", "(gm/bagatelle-goatbetween-open-limit )"],
        ["-s", "/tmp/s", "-e",
         f'(gm/bagatelle-goatbetween-attach "Fix \\"it\\"" "/w" "{os.getpid()}")'],
    ]


def test_attach_has_the_time_ecas_servers_may_take(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.ReportTrouble
    # Reopening a saved chat asks each ECA server: Emacs answers late, not hung.
    fake_emacsclient.answer_json("goatbetween-open-limit", {"seconds": 3})
    fake_emacsclient.answer_json("goatbetween-attach", {"chat_id": "c1"}, sleep=0.4)
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c2"}, sleep=0.4)
    slow = Chats(Emacs(client=fake_emacsclient.path, timeout=0.2))
    assert slow.attach("Fix", "/w") == "c1"
    with pytest.raises(EmacsError, match="no answer within 0.2 s"):
        slow.create("/w")


def test_attach_raises_the_error_emacs_gives(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"x\""})
    with pytest.raises(ChatError, match="2 chats"):
        chats(fake_emacsclient).attach("x", "/w")


def test_create_sends_the_cwd_and_pid(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c7"})
    assert chats(fake_emacsclient).create("/w") == "c7"
    assert fake_emacsclient.calls() == [[
        "-s", "/tmp/s", "-e", f'(gm/bagatelle-goatbetween-create "/w" "{os.getpid()}")',
    ]]


def test_create_with_a_model_or_an_agent_sends_both(fake_emacsclient: FakeEmacsclient) -> None:
    """Empty is the session's default; Emacs gets both, in order."""
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c7"})
    assert chats(fake_emacsclient).create("/w", agent="plan") == "c7"
    assert fake_emacsclient.calls() == [[
        "-s", "/tmp/s", "-e",
        f'(gm/bagatelle-goatbetween-create "/w" "{os.getpid()}" "" "plan")',
    ]]


def test_choices_asks_for_the_sessions_lists(fake_emacsclient: FakeEmacsclient) -> None:
    lists = {"models": ["m1"], "agents": ["code", "plan"], "model": "m1", "agent": None}
    fake_emacsclient.answer_json("goatbetween-choices", lists)
    assert chats(fake_emacsclient).choices("/w") == lists
    assert fake_emacsclient.calls() == [[
        "-s", "/tmp/s", "-e", '(gm/bagatelle-goatbetween-choices "/w")']]


def test_state_of_a_live_chat(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "T", "status": "running"})
    assert chats(fake_emacsclient).state("c1") == ChatState("T", "running")


def test_state_of_a_gone_chat(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-status", {"live": False})
    assert chats(fake_emacsclient).state("c1") is None


def test_state_counts_turns(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "T", "status": "idle", "turns": 3})
    assert chats(fake_emacsclient).state("c1") == ChatState("T", "idle", turns=3)


def test_submit_sends_the_text_as_base64(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.TextArrivesUnchanged
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": True})
    text = '<hc from="t3 lead">Run «the» tests\n"now"</hc>'
    assert chats(fake_emacsclient).submit("c1", text) is True
    encoded = base64.b64encode(text.encode()).decode()
    assert fake_emacsclient.calls()[-1][-1] == (
        f'(gm/bagatelle-goatbetween-submit "c1" "{encoded}")')


def test_stop_and_close_name_the_chat(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer_json("goatbetween-stop", {"stopped": True})
    fake_emacsclient.answer_json("goatbetween-close", {"closed": False})
    assert chats(fake_emacsclient).stop("c1")
    assert not chats(fake_emacsclient).close("c1", 5)
    assert [call[-1] for call in fake_emacsclient.calls()] == [
        '(gm/bagatelle-goatbetween-stop "c1")',
        '(gm/bagatelle-goatbetween-close "c1")',
    ]


def test_a_close_emacs_answers_late_returns_and_still_reaches_emacs(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.KillClosesTheChat
    # A busy Emacs: the close returns at the wait, and its emacsclient
    # goes on until Emacs answers, which here empties the answers.
    fake_emacsclient.answer_json("goatbetween-close", {"closed": True}, sleep=0.6, then=[])
    began = time.monotonic()
    assert not chats(fake_emacsclient).close("c1", 0.1)
    assert time.monotonic() - began < 0.5
    wait_until(lambda: fake_emacsclient.answers_file.read_text() == "[]", timeout=5)


def test_a_close_emacsclient_fails_raises_emacs_error(fake_emacsclient: FakeEmacsclient) -> None:
    fake_emacsclient.answer("goatbetween-close", "", exit=1, stderr="can't find socket")
    with pytest.raises(EmacsError, match="can't find socket"):
        chats(fake_emacsclient).close("c1", 5)


@pytest.mark.parametrize(("entry", "answer", "call"), [
    ("goatbetween-create", {"id": "c7"}, lambda c: c.create("/w")),  # no chat_id
    ("goatbetween-choices", {"models": "m1", "agents": []}, lambda c: c.choices("/w")),
    ("goatbetween-status", {"live": "maybe"}, lambda c: c.state("c1")),
])
def test_an_answer_of_the_wrong_shape_is_a_chat_error(
    fake_emacsclient: FakeEmacsclient, entry: str, answer: dict[str, object],
    call: Callable[[Chats], object],
) -> None:
    """JSON that decodes but is not the entry point's answer raises ChatError, naming it."""
    fake_emacsclient.answer_json(entry, answer)
    with pytest.raises(ChatError, match="unexpected answer from Emacs"):
        call(chats(fake_emacsclient))
