"""Layer 3: a goatbetween on a real core shows a (fake) ECA chat in real Emacs.

Which chat a name finds, or makes, is Emacs's logic: the ERT tests of
goatbetween-attach and of the sessions' folders test it on mocks.
"""

import json
import shutil

from eca_herdr_goatbetween.emacs import Emacs
from tests.support import GOATBETWEEN, HcCore, wait_for, wait_until


def start(hc_core: HcCore, emacs: Emacs, chat: str, name: str = "goat") -> str:
    """Run the goatbetween for `chat` in a new herdr tab `name`; return its address."""
    assert emacs.socket is not None
    out = hc_core.hc(
        "run", "--bg", "--json", "--name", name, GOATBETWEEN,
        "--emacsclient", shutil.which("emacsclient") or "emacsclient",
        "--socket", emacs.socket, "--cwd", "/w", "--interval", "0.2", chat,
    )
    return str(json.loads(out)["address"])


def test_the_tab_follows_the_chat_until_its_buffer_dies(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: rule-success.ReportActivity
    # obligation: rule-success.ClosingTheChatEndsItsHerdrTab
    # obligation: invariant.AttachedHerdrTabHasAnOpenChat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "Fix the tests")'))
    address = start(hc_core, emacs_daemon, "Fix the tests")
    # The herdr tab's first report is the chat's own state.
    wait_until(lambda: 'ECA chat "Fix the tests" · idle' in hc_core.hc("read", address),
               timeout=15)
    assert hc_core.find("goat", "idle")

    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote running))')
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote waiting-answer))')
    wait_for(lambda: hc_core.find("goat", "blocked"), timeout=10)
    assert hc_core.get(address)["status"]["kind"] == "question"

    emacs_daemon.eval(f'(fake-eca-kill "{chat_id}")')
    wait_for(lambda: hc_core.gone("goat"), timeout=10)


def test_a_second_tab_for_a_chat_is_refused(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseChatThatHasAHerdrTab
    # obligation: rule-failure.AttachToOpenChat.4
    # obligation: entity-relationship.Chat.herdr_tab
    # obligation: when-set.RefuseChatThatHasAHerdrTab.HerdrTab.outcome
    from tests.live.test_goatbetween_send import open_chat

    chat_id, first = open_chat(hc_core, emacs_daemon, "One tab")
    # The herdr tab labels itself with the chat it found.
    wait_until(lambda: "eca.chat" in hc_core.get(first)["labels"], timeout=15)
    second = start(hc_core, emacs_daemon, chat_id, name="second")
    wait_until(lambda: hc_core.get(second)["state"] == "finished", timeout=15)
    got = hc_core.get(second)
    assert (got["state"], got["exit_code"]) == ("finished", 1)
    # It labelled itself before asking hc, and took the label off again.
    assert "eca.chat" not in got["labels"]
    assert f"this chat already has herdr tab {first}" in hc_core.hc("read", second)
    # Ending the refused herdr tab left the chat open, and its first one live.
    assert hc_core.get(first)["state"] == "live"
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == "One tab"
