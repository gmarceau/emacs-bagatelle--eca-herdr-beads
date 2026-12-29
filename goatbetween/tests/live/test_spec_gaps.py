"""Layer 3: what goatbetween.allium asks for and the code does not do yet.

Each test states the intended behaviour, so it fails today: `gap` marks
it as an expected failure, with the bead that will fix it.  The marks
are strict: once a gap is fixed its test passes, which fails the run
until the mark is removed.  Move the test to the file of its subject then.
"""

import json
import time
from pathlib import Path

import pytest

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_resume import saved_chat, titles
from tests.live.test_goatbetween_send import open_chat, prompts
from tests.live.test_goatbetween_tab import start
from tests.support import Background, HcCore, wait_until


def gap(bead: str) -> pytest.MarkDecorator:
    """Mark a test of behaviour that BEAD is to bring."""
    return pytest.mark.xfail(raises=AssertionError, strict=True, reason=bead)


@gap("dotfiles-smc.5")
def test_a_second_tab_for_a_chat_is_refused(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseChatThatHasATab
    # obligation: rule-failure.AttachToOpenChat.4
    # obligation: entity-relationship.Chat.tab
    chat_id, first = open_chat(hc_core, emacs_daemon, "One tab")
    second = start(hc_core, emacs_daemon, chat_id, name="second")
    wait_until(lambda: hc_core.get(second)["state"] == "finished"
               or "eca.chat" in hc_core.get(second)["labels"], timeout=15)
    got = hc_core.get(second)
    assert (got["state"], got["exit_code"]) == ("finished", 1)
    assert first in hc_core.hc("read", second)
    assert hc_core.get(first)["state"] == "live"


def lose_a_message(hc_core: HcCore, emacs: Emacs) -> tuple[str, str]:
    """Send "first" to a chat while Emacs cannot pass it on; return chat id and tab."""
    chat_id, address = open_chat(hc_core, emacs, "Lossy")
    emacs.eval("(advice-add 'eca-chat--send-prompt :override"
               " (lambda (&rest _) (error \"cannot send\")) '((name . broken)))")
    hc_core.send(address, "first")
    time.sleep(2)  # several polls
    emacs.eval("(advice-remove 'eca-chat--send-prompt 'broken)")
    return chat_id, address


@gap("dotfiles-smc.1")
def test_a_lost_message_keeps_the_tab_in_error(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.LoseMessageLoudly
    # obligation: transition-edge.Message.waiting.undelivered
    _, address = lose_a_message(hc_core, emacs_daemon)
    assert hc_core.get(address)["status"]["state"] == "error"


@gap("dotfiles-smc.1")
def test_a_lost_message_is_not_joined_to_the_next(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-entity-creation.DeliverMessage.1
    # obligation: transition-terminal.Message.status
    chat_id, address = lose_a_message(hc_core, emacs_daemon)
    hc_core.send(address, "second")
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == ["second"]


@gap("dotfiles-smc.2")
def test_a_hung_emacs_is_an_error_within_seconds(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReportTrouble
    # obligation: config-default.emacs_timeout
    _, address = open_chat(hc_core, emacs_daemon, "Hung")
    hang = Background(lambda: emacs_daemon.eval(
        "(let ((start (float-time))) (while (< (- (float-time) start) 16)) t)"))
    states: set[str] = set()
    while hang.running() and "error" not in states:
        states.add(str(hc_core.get(address)["status"]["state"]))
        time.sleep(0.5)
    hang.result(timeout=20)
    assert "error" in states


@gap("dotfiles-smc.6")
def test_a_tab_killed_while_its_chat_reopens_leaves_no_chat_open(
    hc_core: HcCore, emacs_daemon: Emacs, tmp_path: Path,
) -> None:
    # obligation: rule-success.KillBeforeAttach
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Reopening")
    # A file tells that it is reopening: Emacs may answer nothing meanwhile.
    opening = tmp_path / "opening"
    emacs_daemon.eval(
        "(advice-add 'eca-api-request-sync :before"
        " (lambda (_session &rest args) (when (equal (plist-get args :method) \"chat/open\")"
        f' (write-region "" nil "{opening}") (sleep-for 4))))')
    address = start(hc_core, emacs_daemon, chat_id)
    wait_until(opening.exists, timeout=15)
    hc_core.hc("kill", "--json", address)
    time.sleep(6)  # longer than the reopening takes
    assert titles(emacs_daemon) == ""
