"""Layer 1: status mapping, the status line, polling and submitting."""

import base64
import threading
import time

import pytest
from pydantic import ValidationError

from eca_herdr_goatbetween import config
from eca_herdr_goatbetween.chat import ChatError, Chats, ChatState
from eca_herdr_goatbetween.osc import title
from eca_herdr_goatbetween.own_tab import HcError
from eca_herdr_goatbetween.state import Goatbetween, View
from tests.support import ATTACH_TIMEOUT, FakeEmacsclient, emacs, wait_until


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
    # specs/goatbetween.allium, report_of: not idle, which reads as finished.
    ("something-new", "error", None),
])
def test_eca_status_maps_to_a_core_state(status: str, state: str, kind: str | None) -> None:
    # obligation: enum-comparable.Activity
    # obligation: enum-comparable.Report
    # obligation: rule-success.ReportActivity
    view = View.of(ChatState("T", status))
    assert (view.state, view.kind) == (state, kind)


def test_an_unknown_status_is_named() -> None:
    assert "unknown ECA status: something-new" in view("T", "something-new").line()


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
        "\x1b]2;Fix the tests\x07"
    )


def test_each_report_titles_the_tab_with_the_chat() -> None:
    # herdr.el labels a herdr tab with no name (hc run --name) by its title.
    assert osc("Fix the tests", "idle").endswith(title("Fix the tests"))


def test_a_renamed_chat_retitles_its_tab(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    assert goat.step()
    assert reports[-1].endswith(title("Fix the tests"))


def make(fake: FakeEmacsclient, timeout: float = 10.0) -> tuple[Goatbetween, list[str]]:
    """Return a goatbetween on `fake`, which has `timeout` s to answer, and its reports."""
    reports: list[str] = []
    return Goatbetween(Chats(emacs(client=fake.path, timeout=timeout)), "Fix", "/w",
                       reports.append, attach_timeout=0.2), reports


def test_reports_only_on_change_and_stops_when_the_chat_dies(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: transition-rejected.HerdrTab.status
    # obligation: surface-exposure.HerdrTabForPeople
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
    # obligation: rule-success.ReportTrouble
    # obligation: rule-failure.GiveUpOnANewChatEmacsFailedToCreate.2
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
    # obligation: rule-failure.RefuseWhenSavedChatsCannotBeSearched.1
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
    # obligation: rule-failure.RefuseChatThatHasAHerdrTab.2
    asked: list[str] = []

    def others(chat_id: str) -> list[str]:
        asked.append(chat_id)
        return ["t5"]

    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, others=others, attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "2 chats are titled \"Fix\""})
    with pytest.raises(ChatError, match="2 chats"):
        goat.step()
    # No one chat was found, so no one chat's herdr tabs are asked for.
    assert asked == []


def test_submit_reports_working_at_once(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.AcceptMessage
    # obligation: rule-success.DeliverMessage
    # obligation: transition-edge.Message.waiting.delivered
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    assert goat.submit('<hc from="t3 lead">go</hc>')
    assert reports == [osc("Fix", "idle"), osc("Fix", "running")]
    submits = [c[-1] for c in fake_emacsclient.calls() if "goatbetween-submit" in c[-1]]
    assert submits == ['(gm/bagatelle-goatbetween-submit "c1" "'
                       + base64.b64encode(b'<hc from="t3 lead">go</hc>').decode() + '")']
    # The chat finished before the next poll: the turn ends.
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


class SlowChats(Chats):
    """Chats whose submit records the reports made so far, and whose poll can wait.

    `hold` makes the next `state` wait until `release` is set; the poll
    answers idle, as a poll that read the chat before the submit would.
    """

    def __init__(self, reports: list[str]) -> None:
        super().__init__(emacs(client="/nonexistent"))
        self.reports = reports
        self.seen_at_submit: list[str] | None = None
        self.polling = threading.Event()
        self.release = threading.Event()
        self.hold = False

    def attach(self, chat: str, cwd: str) -> str:
        return "c1"

    def state(self, chat_id: str) -> ChatState | None:
        if self.hold:
            self.polling.set()
            self.release.wait(5)
        return ChatState("Fix", "idle")

    def submit(self, chat_id: str, text: str) -> bool:
        self.seen_at_submit = list(self.reports)
        return True


def test_submit_reports_working_before_it_asks_emacs() -> None:
    # obligation: rule-success.AcceptMessage
    """herdr.el blocks the chat's Emacs on the core's answer to a send, which
    waits for the turn to start: the report must not wait for Emacs."""
    reports: list[str] = []
    chats = SlowChats(reports)
    goat = Goatbetween(chats, "Fix", "/w", reports.append, attach_timeout=ATTACH_TIMEOUT)
    goat.step()
    assert goat.submit("go")
    assert chats.seen_at_submit == [osc("Fix", "idle"), osc("Fix", "running")]


def test_a_poll_that_began_before_a_submit_does_not_end_its_turn() -> None:
    reports: list[str] = []
    chats = SlowChats(reports)
    goat = Goatbetween(chats, "Fix", "/w", reports.append, attach_timeout=ATTACH_TIMEOUT)
    goat.step()
    chats.hold = True
    poll = threading.Thread(target=goat.step)
    poll.start()
    assert chats.polling.wait(5)
    submit = threading.Thread(target=goat.submit, args=("go",))
    submit.start()
    wait_until(lambda: reports[-1] == osc("Fix", "running"))
    chats.release.set()       # the old poll answers idle, then the submit goes
    poll.join(5)
    submit.join(5)
    assert reports == [osc("Fix", "idle"), osc("Fix", "running")]


def test_nothing_is_reported_before_the_chat_is_found_and_the_tab_labelled() -> None:
    # obligation: rule-entity-creation.StartHerdrTab.1
    # obligation: entity-optional.HerdrTab.report
    # obligation: rule-success.ReportOnAttach
    """herdr-core holds a template's first message until the herdr tab's first
    report: that report must say the chat is there."""
    reports: list[str] = []
    labels: list[str | None] = []
    chats = SlowChats(reports)
    goat = Goatbetween(chats, "Fix", "/w", reports.append,
                       label=lambda chat_id: labels.append(f"{chat_id} {len(reports)}"),
                       attach_timeout=ATTACH_TIMEOUT)
    assert reports == []
    goat.step()
    assert labels == ["c1 0"]
    assert reports == [osc("Fix", "idle")]


def test_a_new_chat_reports_well_within_hcs_limit() -> None:
    """A new chat's herdr tab reports, or ends, within two answers of Emacs
    (the create, then a poll) and one of hc (the label): within the time
    hc holds the task for it. The settings refuse timeouts that break it."""
    shipped = config.load().goatbetween
    assert 2 * shipped.emacs_timeout + shipped.hc_timeout < config.HC_FIRST_MESSAGE_LIMIT
    with pytest.raises(ValidationError, match="must stay under"):
        config.GoatbetweenSettings(emacs_timeout=25, hc_timeout=10, attach_timeout=30)


def test_a_send_before_the_chat_is_found_waits_for_it() -> None:
    # obligation: rule-success.AcceptMessage
    # obligation: rule-failure.ReportOnAttach.1
    """A send right after the herdr tab started reports working, then goes once
    the chat is found and the tab labelled."""
    reports: list[str] = []
    labels: list[str | None] = []
    chats = SlowChats(reports)
    goat = Goatbetween(chats, "Fix", "/w", reports.append, label=labels.append,
                       attach_timeout=ATTACH_TIMEOUT)
    submit = threading.Thread(target=goat.submit, args=("go",))
    submit.start()
    wait_until(lambda: reports[-1] == osc("Fix", "running"))
    assert chats.seen_at_submit is None
    goat.step()
    submit.join(5)
    assert labels == ["c1"]
    assert chats.seen_at_submit == [osc("Fix", "running")]
    assert "looking for it in Emacs" not in goat.line()


def test_submit_to_a_blocked_chat_keeps_it_blocked(fake_emacsclient: FakeEmacsclient) -> None:
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "waiting-answer")
    goat.step()
    assert goat.submit("yes")
    assert reports == [osc("Fix", "waiting-answer")]


def test_submit_before_attach_or_with_emacs_down_fails(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-failure.DeliverMessage.2
    # obligation: rule-failure.QueueMessageForBusyChat.2
    goat, reports = make(fake_emacsclient)
    assert not goat.submit("early")
    assert reports == [osc("Fix", "running"),
                       View.lost("Fix", "no chat to send to yet").osc()]
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.submit("lost")
    assert reports[-1] == View.lost("Fix", "emacsclient exited 1: can't find socket").osc()


def test_a_lost_message_is_reported_until_one_gets_through(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # specs/goatbetween.allium, LoseMessageLoudly and DeliverMessage.
    # obligation: rule-success.LoseMessageLoudly
    # obligation: transition-edge.Message.waiting.undelivered
    # obligation: rule-failure.LoseMessageLoudly.1
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert not goat.submit("lost")
    lost = View.lost("Fix", "emacsclient exited 1: can't find socket").osc()
    assert reports[-1] == lost
    fake_emacsclient.reset()
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    goat.step()
    assert reports[-1] == lost
    assert goat.submit("again")
    assert reports[-1] == osc("Fix", "running")
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_a_lost_message_is_not_joined_to_the_next(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.DeliverMessage
    # obligation: transition-terminal.Message.status
    goat, reports = make(fake_emacsclient)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    # Emacs answers so when ECA cannot pass the prompt on.
    fake_emacsclient.reset()
    fake_emacsclient.answer_json("goatbetween-submit", {"error": "cannot send"})
    assert not goat.submit("first")
    assert reports[-1] == View.lost("Fix", "cannot send").osc()
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    assert goat.submit("second")
    goat.step()
    # To an idle chat, one message is one prompt: the lost one is never sent again.
    assert fake_emacsclient.submitted() == ["first", "second"]
    assert reports[-1] == osc("Fix", "idle")


def test_a_poll_does_not_report_an_old_loss_over_a_resend(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    goat, reports = make(fake_emacsclient)
    goat.lost = View.lost("Fix", "Emacs was down")
    goat.submitting = 1  # a submit waits for Emacs, and reported working
    goat.show_status("running")
    goat.show(goat.lost)
    assert reports == [osc("Fix", "running")]


def test_a_turn_that_ends_while_the_chat_works_reports_a_short_idle(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.ReportTurnEndBeforeQueuedTurn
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
    # obligation: rule-failure.InterruptStopsTheTurn.1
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


def test_a_hung_emacs_is_an_error_until_it_answers(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.ReportTrouble
    # obligation: config-default.emacs_timeout
    assert config.load().goatbetween.emacs_timeout == 10
    goat, reports = make(fake_emacsclient, timeout=0.3)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("goatbetween-status", "nil", sleep=5)
    assert goat.step()
    assert reports[-1] == View.error("Fix", "Emacs gave no answer within 0.3 s").osc()
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    assert reports[-1] == osc("Fix", "idle")


def test_a_submit_emacs_does_not_answer_is_lost_and_not_sent_again(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.LoseMessageLoudly
    # obligation: transition-rejected.Message.status
    # obligation: rule-failure.DeliverMessage.1
    # obligation: rule-failure.QueueMessageForBusyChat.1
    goat, reports = make(fake_emacsclient, timeout=0.3)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("goatbetween-submit", "nil", sleep=5)
    assert not goat.submit("hello")
    assert reports[-1] == View.lost("Fix", "Emacs gave no answer within 0.3 s").osc()
    assert fake_emacsclient.called("submit") == 1


def test_close_does_not_wait_for_a_hung_poll(fake_emacsclient: FakeEmacsclient) -> None:
    # hc kill sends SIGKILL about a second after the hangup.
    goat, _ = make(fake_emacsclient, timeout=3)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer_json("goatbetween-close", {"closed": True})
    fake_emacsclient.answer("goatbetween-status", "nil", sleep=2)
    poll = threading.Thread(target=goat.step)
    poll.start()
    wait_until(lambda: fake_emacsclient.called("status") > 0)
    began = time.monotonic()
    assert goat.close()
    assert time.monotonic() - began < 1
    poll.join()


def test_close_kills_the_chat_and_ignores_errors(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-failure.ReportActivity.1
    # obligation: rule-failure.ReportTrouble.1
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


def test_the_tab_is_labelled_once_with_the_chat_before_it_reports(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: when-set.AttachToOpenChat.HerdrTab.chat
    labels: list[tuple[str | None, int]] = []
    reports: list[str] = []
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       reports.append, label=lambda c: labels.append((c, len(reports))),
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    goat.step()
    goat.step()
    assert labels == [("c1", 0)]


def test_a_failed_label_shows_and_is_tried_again(fake_emacsclient: FakeEmacsclient) -> None:
    tries: list[str | None] = []

    def label(chat_id: str | None) -> None:
        tries.append(chat_id)
        if len(tries) == 1:
            raise HcError("hc label exited 1: no such terminal")

    reports: list[str] = []
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       reports.append, label=label, attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    error = View.error("Fix", "hc label exited 1: no such terminal", "hc")
    assert reports == [error.osc()]
    assert "hc error, retrying: hc label exited 1" in goat.line()
    assert goat.step()
    assert tries == ["c1", "c1"]
    assert reports[-1] == osc("Fix", "idle")


def test_a_chat_with_a_tab_already_is_refused_and_left_open(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.RefuseChatThatHasAHerdrTab
    # obligation: when-presence.HerdrTab.chat
    # obligation: entity-optional.HerdrTab.chat
    labels: list[str | None] = []
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, label=labels.append, others=lambda c: ["t5"],
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    with pytest.raises(ChatError, match="this chat already has herdr tab t5"):
        goat.step()
    # Labelled before hc is asked, so a herdr tab attaching at once sees it; then taken off.
    assert labels == ["c1", None]
    assert not goat.close()
    assert fake_emacsclient.called("close") == 0


def test_a_chat_whose_tabs_hc_cannot_list_is_refused(fake_emacsclient: FakeEmacsclient) -> None:
    def others(chat_id: str) -> list[str]:
        raise HcError("hc ls exited 1: no core")

    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, label=lambda c: None, others=others,
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    with pytest.raises(ChatError, match="cannot tell whether chat c1 has a herdr tab.*no core"):
        goat.step()
    assert not goat.close()


def test_a_chat_with_no_other_tab_gets_this_one(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-failure.RefuseChatThatHasAHerdrTab.3
    asked: list[str] = []
    labels: list[str | None] = []

    def others(chat_id: str) -> list[str]:
        asked.append(chat_id)
        return []

    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), "Fix", "/w",
                       lambda _: None, label=labels.append, others=others,
                       attach_timeout=ATTACH_TIMEOUT)
    fake_emacsclient.answer_chat("Fix", "idle")
    assert goat.step()
    assert (asked, labels) == (["c1"], ["c1"])


def test_a_new_chat_is_created_once_never_attached(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-success.AttachToNewChat
    # obligation: when-set.AttachToNewChat.HerdrTab.chat
    # obligation: when-presence.HerdrTab.chat
    # obligation: entity-optional.HerdrTab.chat
    # obligation: entity-optional.HerdrTab.wanted
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    reports: list[str] = []
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), None, "/w", reports.append,
                       attach_timeout=ATTACH_TIMEOUT)
    assert goat.line() == "ECA chat · creating a new chat in Emacs"
    assert goat.chat_id is None
    assert goat.step() and goat.step()
    assert (fake_emacsclient.called("create"), fake_emacsclient.called("attach")) == (1, 0)
    assert goat.chat_id == "c1"
    assert reports == [osc("Empty chat", "idle")]


def test_a_new_chat_is_not_refused_for_another_tab(fake_emacsclient: FakeEmacsclient) -> None:
    # obligation: rule-failure.RefuseChatThatHasAHerdrTab.1
    # A chat made for this herdr tab has no other: hc is not asked.
    asked: list[str] = []

    def others(chat_id: str) -> list[str]:
        asked.append(chat_id)
        return ["t5"]

    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), None, "/w",
                       lambda _: None, others=others, attach_timeout=ATTACH_TIMEOUT)
    assert goat.step()
    assert (goat.chat_id, asked) == ("c1", [])


def test_a_new_chat_emacs_then_fails_to_poll_is_polled_again_not_made_again(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-failure.GiveUpOnANewChatEmacsFailedToCreate.1
    # Once the new chat is there, an Emacs that fails is trouble, not the end of the herdr tab.
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    reports: list[str] = []
    goat = Goatbetween(Chats(emacs(client=fake_emacsclient.path)), None, "/w", reports.append,
                       attach_timeout=ATTACH_TIMEOUT)
    assert goat.step()
    fake_emacsclient.reset()
    fake_emacsclient.answer("", "", exit=1, stderr="can't find socket")
    assert goat.step()
    assert reports[-1] == View.error("Empty chat", "emacsclient exited 1: can't find socket").osc()
    fake_emacsclient.reset()
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    assert goat.step()
    assert reports[-1] == osc("Empty chat", "idle")
    assert fake_emacsclient.called("create") == 1


def test_a_send_waits_30_s_for_the_chat_by_default() -> None:
    # obligation: config-default.attach_timeout
    assert config.load().goatbetween.attach_timeout == 30
