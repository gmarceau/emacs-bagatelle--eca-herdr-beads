"""Layer 2: hc send into a goatbetween on a real core, on the fake emacsclient.

Pins what the goatbetween assumes of hc: a send to a busy herdr tab belongs
to the turn already running.  The send-and-wait journey is in
tests/live/test_goatbetween_send.py; the <hc from> envelope is pinned
in test_subagent_eca.py.
"""

import json
import time
from typing import Any

from plumbum import LocalPath

from tests.contract.test_goatbetween_tab import start
from tests.support import (Background, FakeEmacsclient, HcCore, answer, lead_tab, wait_for,
                           wait_until)


def chat_answers(status: str, turns: int) -> list[dict[str, Any]]:
    """Return the fake Emacs's answers for the chat Fix the tests with `status`.

    As in ECA, a prompt sent to an idle chat starts its turn before submit
    returns: from then on the chat is running.  A busy chat queues it.
    """
    return [
        answer("goatbetween-attach", {"chat_id": "c1"}),
        answer("goatbetween-submit", {"queued": status != "idle"},
               then=chat_answers("running", turns) if status == "idle" else None),
        answer("goatbetween-status",
               {"live": True, "title": "Fix the tests", "status": status, "turns": turns}),
    ]


def set_chat(fake: FakeEmacsclient, status: str, turns: int = 0) -> None:
    """Make the fake Emacs answer that the chat has `status` and `turns`."""
    fake.set_answers(chat_answers(status, turns))


def open_tab(hc_core: HcCore, fake: FakeEmacsclient, status: str) -> str:
    """Start the goatbetween on a chat with `status`; return its address once it reports it.

    The herdr tab labels itself as it gets its chat, before its first report.
    """
    set_chat(fake, status)
    address = start(hc_core, fake)
    wait_until(lambda: "eca.chat" in hc_core.get(address)["labels"], timeout=10)
    wait_for(lambda: hc_core.find("goat", "idle" if status == "idle" else "working"),
             timeout=10)
    return address


def turns_ended(hc_core: HcCore, address: str) -> int:
    """Return hc's turn of `address`: how many of its turns ended."""
    return int(hc_core.get(address)["turn"])


def test_the_screen_is_the_status_line_and_the_draft(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.NoTranscript
    # obligation: surface-exposure.HerdrTabForPeople
    address = open_tab(hc_core, fake_emacsclient, "idle")
    line = ('ECA chat "Fix the tests" · idle · no transcript here: '
            "instead of hc read, ask it to hc send you its result")
    # Until it shows the chat, the screen says "looking for it in Emacs".
    wait_until(lambda: line in hc_core.hc("read", address), timeout=10)
    hc_core.hc("keys", address, "h", "i")
    wait_until(lambda: hc_core.hc("read", address).splitlines()[:2] == [line, "> hi"],
               timeout=10)


def test_a_send_to_a_busy_tab_belongs_to_the_running_turn(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp: LocalPath,
) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.WaitFollowsTheTurn
    # obligation: rule-success.ReportTurnEndBeforeQueuedTurn
    address = open_tab(hc_core, fake_emacsclient, "running")
    ended = turns_ended(hc_core, address)

    send = Background(lambda: hc_core.send("--wait", address, "next"))
    wait_until(lambda: bool(fake_emacsclient.submitted()), timeout=15)
    # ECA ends the running turn and sends the queued prompt at once: the
    # goatbetween reports a short idle, which hc counts as a turn ending,
    # and the herdr tab works on.
    set_chat(fake_emacsclient, "running", turns=1)
    wait_until(lambda: turns_ended(hc_core, address) == ended + 1, timeout=10)
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    # hc tied the send to the turn that was running, so its wait returned
    # when that turn ended, not the queued prompt's.  (Pinned: if hc starts
    # tying a send to the next turn, this fails and docs/goatbetween-sending.md
    # should change.)
    wait = send.result()["wait"]
    assert (wait["status"], wait["turn"]) == ("idle", ended + 1)

    # A plain wait started now by another caller follows the queued
    # prompt's turn.  (The same caller's wait would follow its send's turn.)
    # hc tags a send with its sender only once the sender reported a status.
    _, other = lead_tab(hc_core, tmp / "other.log")
    later = Background(lambda: json.loads(other.hc("wait", "--json", address)))
    time.sleep(0.5)
    assert later.running()
    set_chat(fake_emacsclient, "idle", turns=2)
    assert (later.result()["status"], later.result()["turn"]) == ("idle", ended + 2)
