"""Layer 2: hc send into a goatbetween tab on a real core, on the fake emacsclient.

Pins what the goatbetween assumes of hc: a send arrives as one
bracketed paste then Enter, with the core's <hc from> envelope, which
the goatbetween passes on unchanged; `hc send --wait` returns at the end
of the turn the send started; and a send to a busy tab belongs to the
turn already running.
"""

import base64
import json
import sys
import threading
import time
from typing import Any

from eca_herdr_goatbetween.osc import report
from tests.contract.test_goatbetween_tab import start, terminal
from tests.support import FakeEmacsclient, HcCore, b64_json, wait_for

# A program that reports its status, so the core tags its sends.
REPORTER = "import sys, time; sys.stdout.write(sys.argv[1]); sys.stdout.flush(); time.sleep(600)"


def chat_answers(status: str, turns: int) -> list[dict[str, Any]]:
    """Return the fake Emacs's answers for the chat Fix the tests with `status`.

    As in ECA, a prompt sent to an idle chat starts its turn before submit
    returns: from then on the chat is running.  A busy chat queues it.
    """
    def answer(match: str, obj: object) -> dict[str, Any]:
        return {"match": match, "stdout": b64_json(obj)}

    submit = answer("goatbetween-submit", {"queued": status != "idle"})
    if status == "idle":
        submit["then"] = chat_answers("running", turns)
    return [
        answer("goatbetween-attach", {"chat_id": "c1", "title": "Fix the tests"}),
        submit,
        answer("goatbetween-status",
               {"live": True, "title": "Fix the tests", "status": status, "turns": turns}),
    ]


def set_chat(fake: FakeEmacsclient, status: str, turns: int = 0) -> None:
    """Make the fake Emacs answer that the chat has `status` and `turns`."""
    fake.set_answers(chat_answers(status, turns))


def submitted(fake: FakeEmacsclient) -> list[str]:
    """Return the texts the goatbetween submitted so far, decoded."""
    return [base64.b64decode(call[-1].split('"')[3]).decode()
            for call in fake.calls() if "goatbetween-submit" in call[-1]]


def sender(hc_core: HcCore) -> dict[str, str]:
    """Start a terminal named lead that reports its status; return its hc environment."""
    out = hc_core.hc("run", "--bg", "--json", "--name", "lead", sys.executable, "-c",
                     REPORTER, report("working", app="claude"))
    address = str(json.loads(out)["address"])
    wait_for(lambda: True if hc_core.get(address)["status"] else None, timeout=10)
    return {"HC_TERMINAL_ID": address, "HC_TERMINAL_SOCKET": hc_core.socket}


def test_a_send_goes_to_the_chat_in_its_envelope_and_wait_follows_the_turn(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    set_chat(fake_emacsclient, "idle")
    address = start(hc_core, fake_emacsclient)
    wait_for(lambda: terminal(hc_core, "idle"), timeout=10)
    lead = sender(hc_core)

    result: dict[str, Any] = {}

    def send_it() -> None:
        began = time.monotonic()
        result.update(HcCore(hc_core.socket, {**hc_core.env, **lead}).send(
            "--wait", address, 'Run the tests,\nthen "report"'))
        result["took"] = time.monotonic() - began

    thread = threading.Thread(target=send_it)
    thread.start()
    wait_for(lambda: submitted(fake_emacsclient) or None, timeout=15)
    # The chat works on it for a while, then ends its turn.
    time.sleep(1.5)
    assert thread.is_alive()
    set_chat(fake_emacsclient, "idle", turns=1)
    thread.join(timeout=15)

    lead_address = lead["HC_TERMINAL_ID"]
    assert submitted(fake_emacsclient) == [
        f'<hc from="{lead_address} lead">Run the tests,\nthen "report"</hc>']
    assert result["started"] is True
    assert result["wait"]["reason"] == "status"
    assert result["wait"]["status"] == "idle"
    assert result["took"] >= 1.5


def test_the_screen_is_the_status_line_and_the_draft(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    set_chat(fake_emacsclient, "idle")
    address = start(hc_core, fake_emacsclient)
    wait_for(lambda: terminal(hc_core, "idle"), timeout=10)
    hc_core.hc("keys", address, "h", "i")
    screen = wait_for(lambda: (lambda s: s if "> hi" in s else None)(
        hc_core.hc("read", address)), timeout=10)
    assert screen.splitlines()[:2] == [
        'ECA chat "Fix the tests" · idle · no transcript here: '
        "instead of hc read, ask it to hc send you its result",
        "> hi",
    ]


def test_a_send_to_a_busy_tab_belongs_to_the_running_turn(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    set_chat(fake_emacsclient, "running")
    address = start(hc_core, fake_emacsclient)
    wait_for(lambda: terminal(hc_core, "working"), timeout=10)
    # hc's turn counts the turns that ended.
    ended = hc_core.get(address)["turn"]

    result: dict[str, Any] = {}

    thread = threading.Thread(
        target=lambda: result.update(hc_core.send("--wait", address, "next")))
    thread.start()
    wait_for(lambda: submitted(fake_emacsclient) or None, timeout=15)
    # ECA ends the running turn and sends the queued prompt at once: the
    # goatbetween reports a short idle, which hc counts as a turn ending,
    # and the tab works on.
    set_chat(fake_emacsclient, "running", turns=1)
    thread.join(timeout=15)
    wait_for(lambda: True if hc_core.get(address)["turn"] == ended + 1 else None, timeout=10)
    assert terminal(hc_core, "working")
    # hc tied the send to the turn that was running, so its wait returned
    # when that turn ended, not the queued prompt's.  (Pinned: if hc starts
    # tying a send to the next turn, this fails and the README should change.)
    assert result["wait"]["status"] == "idle"
    assert result["wait"]["turn"] == ended + 1
    # A plain wait started now by another caller follows the queued
    # prompt's turn.  (The same caller's wait would follow its send's turn.)
    other = HcCore(hc_core.socket, {**hc_core.env, **sender(hc_core)})
    later: dict[str, Any] = {}
    waiter = threading.Thread(
        target=lambda: later.update(json.loads(other.hc("wait", "--json", address))))
    waiter.start()
    time.sleep(1)
    assert waiter.is_alive()
    set_chat(fake_emacsclient, "idle", turns=2)
    waiter.join(timeout=15)
    assert later["status"] == "idle"
    assert later["turn"] == ended + 2
