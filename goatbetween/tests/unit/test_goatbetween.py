"""Layer 1: status mapping, the status line, polling and submitting."""

import base64

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.goatbetween import Goatbetween, View
from tests.support import FakeEmacsclient


def view(title: str, status: str) -> View:
    """Return the view of a live chat `title` whose ECA status is `status`."""
    return View.of(ChatState(title, status))


def osc(title: str, status: str) -> str:
    """Return the report of a live chat `title` whose ECA status is `status`."""
    return view(title, status).osc()


@pytest.mark.parametrize(("status", "state", "kind"), [
    ("idle", "idle", None),
    ("running", "working", None),
    ("stopping", "working", None),
    ("waiting-approval", "blocked", "permission"),
    ("waiting-answer", "blocked", "question"),
    ("something-new", "idle", None),
])
def test_eca_status_maps_to_a_core_state(status: str, state: str, kind: str | None) -> None:
    view = View.of(ChatState("T", status))
    assert (view.state, view.kind) == (state, kind)


def test_status_line() -> None:
    assert view("Fix the tests", "running").line() == (
        'ECA chat "Fix the tests" · working · no transcript here: '
        "instead of hc read, ask it to hc send you its result"
    )


def test_blocked_line_says_what_it_waits_for() -> None:
    assert "blocked: waiting for a tool approval" in view("T", "waiting-approval").line()


def test_osc_reports_state_kind_and_title() -> None:
    assert osc("Fix the tests", "waiting-answer") == (
        "\x1b]7501;state=blocked:app=eca:kind=question:msg=Rml4IHRoZSB0ZXN0cw==\x07"
    )


def make(fake: FakeEmacsclient) -> tuple[Goatbetween, list[str]]:
    """Return a goatbetween on `fake` and the list its reports go to."""
    reports: list[str] = []
    return Goatbetween(Chats(Emacs(client=fake.path)), "Fix", "/w", reports.append), reports


def test_reports_only_on_change_and_stops_when_the_chat_dies(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    assert "looking for it" in goat.line()
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    assert goat.step()
    assert reports == [osc("Fix", "idle")]
    assert goat.line() == view("Fix", "idle").line()
    fake_emacsclient.answer_chat("Fix the tests", "running")
    assert goat.step()
    assert reports[-1] == osc("Fix the tests", "running")
    fake_emacsclient.answer_chat(None)
    assert not goat.step()
    attaches = [c for c in fake_emacsclient.calls() if "goatbetween-attach" in c[-1]]
    assert len(attaches) == 1
    assert '"c1"' in fake_emacsclient.calls()[-1][-1]


def test_unreachable_emacs_reports_error_and_keeps_trying(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert goat.step()
    error = View.error("Fix", "emacsclient exited 1: can't find socket")
    assert reports == [error.osc()]
    assert goat.line() == error.line()
    assert "Emacs error, retrying: emacsclient exited 1: can't find socket" in error.line()
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_an_error_while_polling_shows_and_keeps_trying(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, _ = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer_json("goatbetween-status", {"error": "ECA is not installed"})
    assert goat.step()
    assert goat.line() == View.error("Fix", "ECA is not installed").line()
    fake_emacsclient.answer_chat("Fix", "running")
    assert goat.step()
    assert goat.line() == view("Fix", "running").line()


def test_attach_refused_raises(fake_emacsclient: FakeEmacsclient) -> None:
    goat, _ = make(fake_emacsclient)
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    with pytest.raises(ChatError, match="2 chats"):
        goat.step()


def test_submit_reports_working_at_once(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    assert goat.submit('<hc from="t3 lead">go</hc>')
    assert reports == [osc("Fix", "idle"), osc("Fix", "running")]
    submits = [c[-1] for c in fake_emacsclient.calls() if "goatbetween-submit" in c[-1]]
    assert submits == ['(gm/bagatelle-eca-herdr-goatbetween-submit "c1" "'
                       + base64.b64encode(b'<hc from="t3 lead">go</hc>').decode() + '")']
    # The chat finished before the next poll: the turn ends.
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_submit_to_a_blocked_chat_keeps_it_blocked(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "waiting-answer")
    goat.step()
    assert goat.submit("yes")
    assert reports == [osc("Fix", "waiting-answer")]


def test_submit_before_attach_or_with_emacs_down_fails(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    assert not goat.submit("early")
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.submit("lost")
    assert reports[-1] == View.error("Fix", "emacsclient exited 1: can't find socket").osc()


def test_a_turn_that_ends_while_the_chat_works_reports_a_short_idle(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "running", turns=0)
    goat.step()
    goat.step()
    assert reports == [osc("Fix", "running")]
    # ECA finished a turn and sent the queued prompt between two polls.
    fake_emacsclient.answer_chat("Fix", "running", turns=1)
    goat.step()
    assert reports == [osc("Fix", "running"), osc("Fix", "idle"), osc("Fix", "running")]
    fake_emacsclient.answer_chat("Fix", "idle", turns=2)
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_stop_stops_a_running_chat_and_polls_show_it_end(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    assert not goat.stop()
    assert fake_emacsclient.called("stop") == 0
    fake_emacsclient.answer_chat("Fix", "running")
    goat.step()
    assert goat.stop()
    # The stop itself reports nothing: ECA says stopping, then idle.
    assert reports == [osc("Fix", "running")]
    fake_emacsclient.answer_chat("Fix", "idle")
    assert not goat.stop()
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_stop_with_emacs_down_shows_the_error(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "running")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.stop()
    assert reports[-1] == View.error("Fix", "emacsclient exited 1: can't find socket").osc()


def test_close_kills_the_chat_and_ignores_errors(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    assert not goat.close()
    fake_emacsclient.answer_chat("Fix", "running")
    goat.step()
    assert goat.close()
    assert not goat.step()
    assert reports == [osc("Fix", "running")]
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.close()
    assert reports == [osc("Fix", "running")]
