"""Layer 2: hc interrupt, hc kill and the end of a goatbetween, on a real core.

Pins what the goatbetween assumes of hc: `hc interrupt` presses Esc,
which stops the chat's turn; `hc kill` hangs the herdr tab up, which closes
the chat before hc's SIGTERM and SIGKILL; and when the herdr tab ends, hc
marks it finished and types a note about it into its parent.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from plumbum import ProcessExecutionError

from eca_herdr_goatbetween.osc import report
from tests.contract.test_goatbetween_send import chat_answers
from tests.contract.test_goatbetween_tab import start
from tests.support import GONE, FakeEmacsclient, HcCore, answer, wait_for, wait_until

# A parent that reports its status and logs what hc types into it.
PARENT = """
import os, sys, tty
tty.setraw(0)
sys.stdout.write(sys.argv[2]); sys.stdout.flush()
with open(sys.argv[1], "ab", buffering=0) as log:
    while True:
        log.write(os.read(0, 4096))
"""


def running_chat() -> list[dict[str, Any]]:
    """Return the fake Emacs's answers for a running chat: a stop makes it
    idle, a close kills its buffer."""
    return [answer("goatbetween-stop", {"stopped": True}, then=chat_answers("idle", 1)),
            answer("goatbetween-close", {"closed": True}, then=GONE),
            *chat_answers("running", 0)]


def open_tab(hc_core: HcCore, fake: FakeEmacsclient) -> str:
    """Start the goatbetween on a running chat; return its address once it works."""
    fake.set_answers(running_chat())
    address = start(hc_core, fake)
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    return address


def parent(hc_core: HcCore, log: Path) -> HcCore:
    """Start a parent terminal that logs what hc types into it to `log`;
    return hc as that parent, so the terminals it runs are its children."""
    out = hc_core.hc("run", "--bg", "--json", "--name", "lead", sys.executable, "-c",
                     PARENT, str(log), report("working", app="claude"))
    address = str(json.loads(out)["address"])
    wait_until(lambda: bool(hc_core.get(address)["status"]), timeout=10)
    return HcCore(hc_core.socket, {**hc_core.env, "HC_TERMINAL_ID": address,
                                   "HC_TERMINAL_SOCKET": hc_core.socket})


def note(log: Path) -> str | None:
    """Return what hc typed into the parent once it holds a whole note, else None.

    The Enter hc presses after the note is left out.
    """
    text = log.read_text(errors="replace").strip() if log.exists() else ""
    return text if text.endswith("</hc>") else None


def exit_note(address: str) -> str:
    """Return the note hc types into the parent when its child `address` exits 0."""
    return f"<hc>{address} goat exited (exit 0). Read: hc read {address}</hc>"


def test_hc_interrupt_stops_the_turn(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.InterruptStopsTheTurn
    # obligation: surface-provides.HerdrTabForAgents
    # obligation: entity-optional.HerdrTab.parent
    address = open_tab(hc_core, fake_emacsclient)
    # A herdr tab started by no terminal has no parent.
    assert hc_core.get(address)["parent"] is None
    result = json.loads(hc_core.hc("interrupt", "--json", address))
    assert fake_emacsclient.called("stop") == 1
    # hc saw the herdr tab go idle after its Esc.
    assert result == {"key": "esc", "outcome": "stopped"}
    assert hc_core.find("goat", "idle")


def test_hc_kill_closes_the_chat_and_the_parent_hears_of_it(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: rule-success.KillClosesTheChat
    # obligation: rule-success.TellTheParent
    log = tmp_path / "lead.log"
    lead = parent(hc_core, log)
    address = open_tab(lead, fake_emacsclient)
    result = json.loads(hc_core.hc("kill", "--json", address))
    assert fake_emacsclient.called("close") == 1
    # The goatbetween closed the chat and exited on the hangup, before
    # hc had to send SIGTERM or SIGKILL.
    assert (result["state"], result["reason"], result["exit_code"], result["signal"]) == (
        "finished", "killed", 0, None)
    # A kill the goatbetween survives long enough to exit 0 reads, to the
    # parent, like any other end of the chat.
    assert wait_for(lambda: note(log), timeout=10) == exit_note(address)


def test_the_end_of_the_chat_reaches_the_parent(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: rule-success.ClosingTheChatEndsItsHerdrTab
    # obligation: rule-success.TellTheParent
    # obligation: entity-optional.HerdrTab.parent
    # obligation: surface-exposure.HerdrTabForAgents
    # obligation: when-presence.HerdrTab.outcome
    # obligation: rule-failure.AcceptMessage.1
    # obligation: rule-failure.AcceptTypedMessage.1
    # obligation: surface-provides.HerdrTabForAgents
    # obligation: transition-terminal.HerdrTab.status
    log = tmp_path / "lead.log"
    lead = parent(hc_core, log)
    address = open_tab(lead, fake_emacsclient)
    got = hc_core.get(address)
    assert got["parent"] == lead.env["HC_TERMINAL_ID"]
    # A live herdr tab has no outcome yet.
    assert (got["state"], got["exit_code"]) == ("live", None)

    fake_emacsclient.set_answers(GONE)
    assert wait_for(lambda: note(log), timeout=10) == exit_note(address)
    got = hc_core.get(address)
    assert (got["state"], got["reason"], got["exit_code"]) == ("finished", "exited", 0)
    # An ended herdr tab takes no more text, from an agent or a person, and no Esc.
    for command in (["send", address, "late"], ["keys", address, "x"],
                    ["interrupt", address]):
        with pytest.raises(ProcessExecutionError, match="has finished"):
            hc_core.hc(*command)
