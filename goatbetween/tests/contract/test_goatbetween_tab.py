"""Layer 2: the goatbetween in a tab of a real hc core, on the fake emacsclient."""

import json
import sys
from pathlib import Path

from tests.support import FakeEmacsclient, HcCore, Terminal, wait_for

GOATBETWEEN = str(Path(sys.executable).parent / "eca-herdr-goatbetween")


def set_chat(fake: FakeEmacsclient, live: bool, status: str = "idle") -> None:
    """Make the fake Emacs answer that the chat Fix the tests has `status`."""
    fake.reset()
    fake.answer_json("goatbetween-attach", {"chat_id": "c1", "title": "Fix the tests"})
    fake.answer_json("goatbetween-status",
                     {"live": live, "title": "Fix the tests", "status": status})


def start(hc_core: HcCore, fake: FakeEmacsclient) -> str:
    """Run the goatbetween in a new tab named goat; return its address.

    `hc run` does not pass our environment on, so `env` carries the fake
    emacsclient's settings into the tab.
    """
    out = hc_core.hc(
        "run", "--bg", "--json", "--name", "goat", "env",
        f"FAKE_EMACSCLIENT_LOG={fake.log}",
        f"FAKE_EMACSCLIENT_ANSWERS={fake.answers_file}",
        GOATBETWEEN, "--emacsclient", fake.path, "--interval", "0.2", "Fix the tests",
    )
    return str(json.loads(out)["address"])


def terminal(hc_core: HcCore, status: str) -> Terminal | None:
    """Return the goat tab once hc ls lists it as agent eca with `status`."""
    return next((t for t in hc_core.ls() if t.name == "goat"
                 and t.agent == "eca" and t.status == status), None)


def test_the_tab_shows_the_chat_and_follows_its_state(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    set_chat(fake_emacsclient, True, "idle")
    address = start(hc_core, fake_emacsclient)
    wait_for(lambda: terminal(hc_core, "idle"), timeout=10)

    screen = hc_core.hc("read", address)
    assert 'ECA chat "Fix the tests" · idle · no transcript here' in screen
    assert hc_core.get(address)["status"] == {
        "app": "eca", "msg": "Fix the tests", "state": "idle"}

    set_chat(fake_emacsclient, True, "waiting-approval")
    wait_for(lambda: terminal(hc_core, "blocked"), timeout=10)
    assert "blocked: waiting for a tool approval" in hc_core.hc("read", address)
    assert hc_core.get(address)["status"]["kind"] == "permission"

    set_chat(fake_emacsclient, True, "running")
    wait_for(lambda: terminal(hc_core, "working"), timeout=10)


def test_the_tab_ends_when_the_chat_dies(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    set_chat(fake_emacsclient, True, "idle")
    start(hc_core, fake_emacsclient)
    wait_for(lambda: terminal(hc_core, "idle"), timeout=10)
    set_chat(fake_emacsclient, False)
    wait_for(lambda: None if any(t.name == "goat" for t in hc_core.ls()) else True,
             timeout=10)
