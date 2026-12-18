"""Layer 1: status mapping, the status line, polling and submitting."""

import base64

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.goatbetween import Goatbetween, View
from eca_herdr_goatbetween.osc import Kind, State
from tests.support import FakeEmacsclient


@pytest.mark.parametrize(("status", "state", "kind"), [
    ("idle", "idle", None),
    ("running", "working", None),
    ("stopping", "working", None),
    ("waiting-approval", "blocked", "permission"),
    ("waiting-answer", "blocked", "question"),
    ("something-new", "idle", None),
])
def test_eca_status_maps_to_a_core_state(status: str, state: str, kind: str | None) -> None:
    view = View.of(ChatState(True, "T", status))
    assert (view.state, view.kind) == (state, kind)


def test_status_line() -> None:
    assert View("Fix the tests", "working").line() == (
        'ECA chat "Fix the tests" · working · no transcript here: '
        "instead of hc read, ask it to hc send you its result"
    )


def test_blocked_line_says_what_it_waits_for() -> None:
    assert "blocked: waiting for a tool approval" in View("T", "blocked", "permission").line()


def test_osc_reports_state_kind_and_title() -> None:
    assert View("Fix the tests", "blocked", "question").osc() == (
        "\x1b]7501;state=blocked:app=eca:kind=question:msg=Rml4IHRoZSB0ZXN0cw==\x07"
    )


def make(fake: FakeEmacsclient) -> tuple[Goatbetween, list[str]]:
    """Return a goatbetween on `fake` and the list its reports go to."""
    reports: list[str] = []
    return Goatbetween(Chats(Emacs(client=fake.path)), "Fix", "/w", reports.append), reports


def status(fake: FakeEmacsclient, live: bool, status: str = "idle", title: str = "Fix",
           turns: int = 0) -> None:
    fake.reset()
    fake.answer_json("goatbetween-attach", {"chat_id": "c1", "title": "Fix"})
    fake.answer_json("goatbetween-submit", {"queued": False})
    fake.answer_json("goatbetween-status",
                     {"live": live, "title": title, "status": status, "turns": turns})


def osc(title: str, state: State, kind: Kind | None = None) -> str:
    return View(title, state, kind).osc()


def test_reports_only_on_change_and_stops_when_the_chat_dies(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    assert "looking for it" in goat.line()
    status(fake_emacsclient, True, "idle")
    assert goat.step()
    assert goat.step()
    assert reports == [osc("Fix", "idle")]
    assert goat.line() == View("Fix", "idle").line()
    status(fake_emacsclient, True, "running", title="Fix the tests")
    assert goat.step()
    assert reports[-1] == osc("Fix the tests", "working")
    status(fake_emacsclient, False)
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
    assert reports == [osc("Fix", "error")]
    assert "Emacs unreachable" in goat.line()
    status(fake_emacsclient, True, "idle")
    assert goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_attach_refused_raises(fake_emacsclient: FakeEmacsclient) -> None:
    goat, _ = make(fake_emacsclient)
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    with pytest.raises(ChatError, match="2 chats"):
        goat.step()


def test_submit_reports_working_at_once(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    status(fake_emacsclient, True, "idle")
    goat.step()
    assert goat.submit('<hc from="t3 lead">go</hc>')
    assert reports == [osc("Fix", "idle"), osc("Fix", "working")]
    submits = [c[-1] for c in fake_emacsclient.calls() if "goatbetween-submit" in c[-1]]
    assert submits == ['(gm/bagatelle-eca-herdr-goatbetween-submit "c1" "'
                       + base64.b64encode(b'<hc from="t3 lead">go</hc>').decode() + '")']
    # The chat finished before the next poll: the turn ends.
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_submit_to_a_blocked_chat_keeps_it_blocked(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    status(fake_emacsclient, True, "waiting-answer")
    goat.step()
    assert goat.submit("yes")
    assert reports == [osc("Fix", "blocked", "question")]


def test_submit_before_attach_or_with_emacs_down_fails(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    assert not goat.submit("early")
    status(fake_emacsclient, True, "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.submit("lost")
    assert reports[-1] == osc("Fix", "error")


def test_a_turn_that_ends_while_the_chat_works_reports_a_short_idle(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    status(fake_emacsclient, True, "running", turns=0)
    goat.step()
    status(fake_emacsclient, True, "running", turns=0)
    goat.step()
    assert reports == [osc("Fix", "working")]
    # ECA finished a turn and sent the queued prompt between two polls.
    status(fake_emacsclient, True, "running", turns=1)
    goat.step()
    assert reports == [osc("Fix", "working"), osc("Fix", "idle"), osc("Fix", "working")]
    status(fake_emacsclient, True, "idle", turns=2)
    goat.step()
    assert reports[-1] == osc("Fix", "idle")
