"""Layer 1: status mapping, the status line, and the polling loop."""

import io

import pytest

from eca_herdr_goatbetween.chat import ChatState, Chats
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.goatbetween import HINT, Goatbetween, View
from tests.support import FakeEmacsclient


def view(title: str, status: str) -> View:
    """Return the view of a live chat `title` whose ECA status is `status`."""
    return View.of(ChatState(title, status))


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


def test_screen_clears_writes_the_line_then_reports() -> None:
    assert view("Fix the tests", "waiting-answer").screen() == (
        "\x1b[H\x1b[2J" + view("Fix the tests", "waiting-answer").line()
        + "\x1b]7501;state=blocked:app=eca:kind=question:msg=Rml4IHRoZSB0ZXN0cw==\x07"
    )


def make(fake: FakeEmacsclient) -> tuple[Goatbetween, io.StringIO]:
    out = io.StringIO()
    goat = Goatbetween(Chats(Emacs(client=fake.path)), "Fix", "/w", out,
                       sleep=lambda _: None)
    return goat, out


def status(fake: FakeEmacsclient, live: bool, status: str = "idle", title: str = "Fix") -> None:
    fake.reset()
    fake.answer_json("goatbetween-attach", {"chat_id": "c1"})
    fake.answer_json("goatbetween-status", {"live": live, "title": title, "status": status})


def test_redraws_only_on_change_and_stops_when_the_chat_dies(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, out = make(fake_emacsclient)
    status(fake_emacsclient, True, "idle")
    assert goat.step()
    assert goat.step()
    assert out.getvalue() == view("Fix", "idle").screen()
    status(fake_emacsclient, True, "running", title="Fix the tests")
    assert goat.step()
    assert out.getvalue().endswith(view("Fix the tests", "running").screen())
    status(fake_emacsclient, False)
    assert not goat.step()
    attaches = [c for c in fake_emacsclient.calls() if "goatbetween-attach" in c[-1]]
    assert len(attaches) == 1
    assert '"c1"' in fake_emacsclient.calls()[-1][-1]


def test_unreachable_emacs_reports_error_and_keeps_trying(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, out = make(fake_emacsclient)
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert goat.step()
    error = View.error("Fix", "emacsclient exited 1: can't find socket")
    assert out.getvalue() == error.screen()
    assert "Emacs error, retrying: emacsclient exited 1: can't find socket" in error.line()
    status(fake_emacsclient, True, "idle")
    assert goat.step()
    assert out.getvalue().endswith(view("Fix", "idle").screen())


def test_an_error_while_polling_shows_and_keeps_trying(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, out = make(fake_emacsclient)
    status(fake_emacsclient, True, "idle")
    assert goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer_json("goatbetween-status", {"error": "ECA is not installed"})
    assert goat.step()
    assert out.getvalue().endswith(View.error("Fix", "ECA is not installed").screen())
    status(fake_emacsclient, True, "running")
    assert goat.step()
    assert out.getvalue().endswith(view("Fix", "running").screen())


def test_run_returns_0_when_the_chat_dies(fake_emacsclient: FakeEmacsclient) -> None:
    goat, _ = make(fake_emacsclient)
    status(fake_emacsclient, False)
    assert goat.run() == 0


def test_run_returns_1_and_shows_why_when_emacs_refuses(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, out = make(fake_emacsclient)
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    assert goat.run() == 1
    assert "2 chats are titled" in out.getvalue()
    assert HINT not in out.getvalue()
