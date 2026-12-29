"""Layer 2: the goatbetween in a tab of a real hc core, on the fake emacsclient."""

import json

from tests.support import GOATBETWEEN, FakeEmacsclient, HcCore, wait_for, wait_until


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


def test_the_tab_shows_the_chat_and_follows_its_state(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.ReportActivity
    # obligation: surface-exposure.TabForAgents
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    address = start(hc_core, fake_emacsclient)
    # The tab reports idle as it starts, then the chat's own state.
    wait_until(lambda: 'ECA chat "Fix the tests" · idle · no transcript here'
               in hc_core.hc("read", address), timeout=10)
    assert hc_core.get(address)["status"] == {
        "app": "eca", "msg": "Fix the tests", "state": "idle"}

    fake_emacsclient.answer_chat("Fix the tests", "waiting-approval")
    wait_for(lambda: hc_core.find("goat", "blocked"), timeout=10)
    assert "blocked: waiting for a tool approval" in hc_core.hc("read", address)
    assert hc_core.get(address)["status"]["kind"] == "permission"

    fake_emacsclient.answer_chat("Fix the tests", "running")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)


def test_the_tab_ends_when_the_chat_dies(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: transition-edge.Tab.attached.ended
    # obligation: invariant.AttachedTabHasAnOpenChat
    # obligation: rule-success.ClosingTheChatEndsItsTab
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    start(hc_core, fake_emacsclient)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    fake_emacsclient.answer_chat(None)
    wait_for(lambda: hc_core.gone("goat"), timeout=10)
