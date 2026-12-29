"""Layer 3: hc interrupt and hc kill on a goatbetween tab reach a (fake) ECA chat in real Emacs."""

import json
import time
from pathlib import Path

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_resume import saved_chat, titles
from tests.live.test_goatbetween_send import open_chat
from tests.live.test_goatbetween_tab import start
from tests.support import HcCore, wait_for, wait_until


def stops(emacs: Emacs, chat_id: str) -> int:
    """Return how many times the fake chat `chat_id`'s turn was stopped."""
    return int(emacs.eval("(buffer-local-value (quote fake-eca-stops)"
                          f' (fake-eca--buffer "{chat_id}"))'))


def test_hc_interrupt_stops_the_turn_and_hc_kill_closes_the_chat(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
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
