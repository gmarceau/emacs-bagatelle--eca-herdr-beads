"""Layer 3: hc interrupt and hc kill on a goatbetween reach a (fake) ECA chat in real Emacs."""

import json
import time

from plumbum import LocalPath

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_resume import saved_chat, titles
from tests.live.test_goatbetween_send import open_chat
from tests.live.test_goatbetween_tab import start
from tests.support import Background, HcCore, wait_for, wait_until


def stops(emacs: Emacs, chat_id: str) -> int:
    """Return how many times the fake chat `chat_id`'s turn was stopped."""
    return int(emacs.eval("(buffer-local-value (quote fake-eca-stops)"
                          f' (fake-eca--buffer "{chat_id}"))'))


def messages(emacs: Emacs) -> str:
    """Return the text of Emacs's *Messages* buffer."""
    return str(json.loads(emacs.eval(
        '(with-current-buffer (messages-buffer) (buffer-substring-no-properties (point-min) (point-max)))')))


def test_hc_interrupt_stops_the_turn_and_hc_kill_closes_the_chat(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: rule-success.InterruptStopsTheTurn
    # obligation: rule-success.KillClosesTheChat
    chat_id, address = open_chat(hc_core, emacs_daemon, "Fix the tests")
    hc_core.send(address, "go")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)

    result = json.loads(hc_core.hc("interrupt", "--json", address))
    assert result == {"key": "esc", "outcome": "stopped"}
    assert stops(emacs_daemon, chat_id) == 1
    assert hc_core.find("goat", "idle")

    result = json.loads(hc_core.hc("kill", "--json", address))
    assert (result["exit_code"], result["signal"]) == (0, None)
    # The chat buffer is gone; ECA would keep the chat on its server.
    assert emacs_daemon.eval("(fake-eca-titles)") == '""'


def test_a_tab_killed_while_its_chat_reopens_leaves_no_chat_open(
    hc_core: HcCore, emacs_daemon: Emacs, tmp: LocalPath,
) -> None:
    # obligation: rule-success.KillBeforeAttach
    # obligation: when-set.KillBeforeAttach.HerdrTab.outcome
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Reopening")
    # A file tells that it is reopening: Emacs may answer nothing meanwhile.
    opening = tmp / "opening"
    # It takes 2 s, longer than hc's second before the SIGKILL.
    emacs_daemon.eval(
        "(advice-add 'eca-api-request-sync :before"
        " (lambda (_session &rest args) (when (equal (plist-get args :method) \"chat/open\")"
        f' (write-region "" nil "{opening}") (sleep-for 2))))')
    address = start(hc_core, emacs_daemon, chat_id)
    wait_until(opening.exists, timeout=15)
    killed = json.loads(hc_core.hc("kill", "--json", address))
    # The herdr tab ended as a finished one, not a refused one (exit 1).
    assert (killed["state"], killed["reason"]) == ("finished", "killed")
    assert killed["exit_code"] != 1
    # Emacs says so only when it closes a live chat buffer: the chat did
    # reopen, then closed.
    wait_until(lambda: 'closed chat "Reopening"' in messages(emacs_daemon), timeout=10)
    assert titles(emacs_daemon) == ""


def test_a_tab_killed_while_emacs_is_busy_closes_its_chat_once_emacs_is_free(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: rule-success.KillClosesTheChat
    _, address = open_chat(hc_core, emacs_daemon, "Busy")
    # Emacs runs a busy loop for 3 s and answers nothing meanwhile: hc
    # kills the herdr tab (SIGTERM, then SIGKILL) before Emacs reads the close.
    busy = Background(lambda: emacs_daemon.eval(
        "(let ((end (+ (float-time) 3))) (while (< (float-time) end)))", timeout=15))
    time.sleep(0.5)
    hc_core.hc("kill", "--json", address)
    busy.result()
    wait_until(lambda: titles(emacs_daemon) == "", timeout=5)
