"""Layer 2: the goatbetween run by hand in a shell of a real hc core, on the fake emacsclient.

Ctrl-D leaves the herdr tab and keeps the chat; however the goatbetween ends,
the shell, which lives on, is no herdr tab of the chat any more.
"""

import json
import shlex

from tests.support import GOATBETWEEN, FakeEmacsclient, HcCore, wait_until
from eca_herdr_goatbetween import tab


def shell_running_the_goatbetween(hc_core: HcCore, fake: FakeEmacsclient) -> str:
    """Start a shell, run the goatbetween in it, and wait for its first report;
    return the shell's address."""
    address = str(json.loads(hc_core.hc("run", "--bg", "--json", "--name", "sh",
                                        "/bin/sh"))["address"])
    hc_core.send(address, shlex.join([
        "env", f"FAKE_EMACSCLIENT_LOG={fake.log}",
        f"FAKE_EMACSCLIENT_ANSWERS={fake.answers_file}",
        GOATBETWEEN, "--emacsclient", fake.path, "--interval", "0.2", "Fix the tests",
    ]) + "; echo goatbetween-exited=$?")
    wait_until(lambda: (hc_core.get(address).get("status") or {}).get("app") == "eca",
               timeout=10)
    assert hc_core.get(address)["labels"]["eca.chat"] == "c1"
    return address


def is_plain_shell(hc_core: HcCore, address: str) -> bool:
    """Return whether the shell at `address` is live, reports nothing and has no chat label."""
    got = hc_core.get(address)
    return (got["state"] == "live" and got.get("status") is None
            and not got.get("labels", {}).get("eca.chat")
            and not got.get("labels", {}).get("eca.socket"))


def test_ctrl_d_leaves_the_shell_a_shell_and_the_chat_open(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.LeaveKeepsTheChat
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    address = shell_running_the_goatbetween(hc_core, fake_emacsclient)

    # Ctrl-C with no turn running says how to leave.
    hc_core.hc("keys", address, "ctrl+c")
    wait_until(lambda: tab.LEAVE_HINT in hc_core.hc("read", address), timeout=10)

    hc_core.hc("keys", address, "ctrl+d")
    wait_until(lambda: "goatbetween-exited=0" in hc_core.hc("read", address), timeout=10)
    wait_until(lambda: is_plain_shell(hc_core, address), timeout=10)
    # hc ls lists no herdr tab of the chat: it can get a new one at once.
    assert json.loads(hc_core.hc("ls", "--json", "--label", "eca.chat=c1"))["terminals"] == []
    assert next(t for t in hc_core.ls() if t.address == address).agent != "eca"
    assert fake_emacsclient.called("stop") == 1  # the Ctrl-C's: no turn to stop
    assert fake_emacsclient.called("close") == 0


def test_a_closed_chat_leaves_the_shell_a_shell(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.ClosingTheChatEndsItsHerdrTab
    fake_emacsclient.answer_chat("Fix the tests", "running")
    address = shell_running_the_goatbetween(hc_core, fake_emacsclient)
    fake_emacsclient.answer_chat(None)
    wait_until(lambda: "goatbetween-exited=0" in hc_core.hc("read", address), timeout=10)
    wait_until(lambda: is_plain_shell(hc_core, address), timeout=10)
