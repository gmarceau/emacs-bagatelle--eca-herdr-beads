"""Layer 2: the goatbetween in a herdr tab of a real hc core, on the fake emacsclient."""

import json

from tests.support import GOATBETWEEN, FakeEmacsclient, HcCore, wait_for, wait_until


def start(hc_core: HcCore, fake: FakeEmacsclient, name: str | None = "goat") -> str:
    """Run the goatbetween in a new herdr tab named `name` (None: no name); return its address.

    `hc run` does not pass our environment on, so `env` carries the fake
    emacsclient's settings into the herdr tab.
    """
    named = [] if name is None else ["--name", name]
    out = hc_core.hc(
        "run", "--bg", "--json", *named, "env", *fake.env_words(),
        GOATBETWEEN, "--emacsclient", fake.path, "--interval", "0.2", "Fix the tests",
    )
    return str(json.loads(out)["address"])


def test_the_tab_shows_the_chat_and_follows_its_state(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: rule-success.ReportActivity
    # obligation: surface-exposure.HerdrTabForAgents
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    address = start(hc_core, fake_emacsclient)
    # The herdr tab's first report is the chat's own state.
    wait_until(lambda: 'ECA chat "Fix the tests" · idle · no transcript here'
               in hc_core.hc("read", address), timeout=10)
    assert hc_core.get(address)["status"] == {
        "app": "eca", "msg": "Fix the tests", "state": "idle"}
    # Titled with the chat, a named herdr tab still has its name (herdr.el shows that first).
    assert (hc_core.get(address)["name"], hc_core.get(address)["title"]) == (
        "goat", "Fix the tests")

    fake_emacsclient.answer_chat("Fix the tests", "waiting-approval")
    wait_for(lambda: hc_core.find("goat", "blocked"), timeout=10)
    assert "blocked: waiting for a tool approval" in hc_core.hc("read", address)
    assert hc_core.get(address)["status"]["kind"] == "permission"

    fake_emacsclient.answer_chat("Fix the tests", "running")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)


def test_the_tab_ends_when_the_chat_dies(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    # obligation: transition-edge.HerdrTab.attached.ended
    # obligation: invariant.AttachedHerdrTabHasAnOpenChat
    # obligation: rule-success.ClosingTheChatEndsItsHerdrTab
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    start(hc_core, fake_emacsclient)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    fake_emacsclient.answer_chat(None)
    wait_for(lambda: hc_core.gone("goat"), timeout=10)


def test_the_tab_is_titled_with_the_chat_and_follows_a_rename(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    """herdr.el labels a herdr tab with no name by its title (dotfiles-5px.20)."""
    fake_emacsclient.answer_chat("Fix the tests", "idle")
    unnamed = start(hc_core, fake_emacsclient, name=None)
    # Its first report, not its title: the herdr tab is titled before it
    # finds the chat, and a rename that comes while it is still looking
    # would not be a rename.
    wait_until(lambda: hc_core.get(unnamed)["status"] is not None, timeout=10)
    assert (hc_core.get(unnamed)["name"], hc_core.get(unnamed)["title"]) == (
        None, "Fix the tests")

    fake_emacsclient.answer_chat("Fixed", "idle")
    wait_until(lambda: hc_core.get(unnamed)["title"] == "Fixed", timeout=10)
