"""Layer 3: hc interrupt and hc kill on a goatbetween tab reach a (fake) ECA chat in real Emacs."""

import json

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_send import open_chat
from tests.support import HcCore, wait_for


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
