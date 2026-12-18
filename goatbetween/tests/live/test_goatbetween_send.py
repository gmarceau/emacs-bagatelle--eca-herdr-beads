"""Layer 3: hc send into a goatbetween tab reaches a (fake) ECA chat in real Emacs."""

import base64
import json
import threading
import time
from typing import Any

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_tab import start, tab
from tests.support import HcCore, wait_for


def prompts(emacs: Emacs, chat_id: str) -> list[str]:
    """Return the prompts the fake chat `chat_id` got, oldest first."""
    printed = emacs.eval(f'(fake-eca-prompts "{chat_id}")').strip('"')
    return [str(p) for p in json.loads(base64.b64decode(printed).decode("utf-8"))]


def test_a_send_becomes_the_chats_prompt_and_wait_ends_with_its_turn(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "Fix the tests")'))
    address = start(hc_core, emacs_daemon, "Fix the tests")
    wait_for(lambda: tab(hc_core, "idle"), timeout=15)

    text = '<hc from="t9 lead">Run «the» tests,\nthen "report" \\ back</hc>'
    result: dict[str, Any] = {}
    thread = threading.Thread(
        target=lambda: result.update(hc_core.send("--wait", address, text)))
    thread.start()
    wait_for(lambda: prompts(emacs_daemon, chat_id) or None, timeout=15)
    assert prompts(emacs_daemon, chat_id) == [text]
    assert tab(hc_core, "working")
    time.sleep(1)
    assert thread.is_alive()

    emacs_daemon.eval(f'(fake-eca-finish "{chat_id}")')
    thread.join(timeout=15)
    assert result["wait"]["reason"] == "status"
    assert result["wait"]["status"] == "idle"


def test_sends_to_a_busy_chat_are_queued_and_each_turn_ends_in_hc(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "Busy")'))
    address = start(hc_core, emacs_daemon, "Busy")
    wait_for(lambda: tab(hc_core, "idle"), timeout=15)

    hc_core.send(address, "first")
    wait_for(lambda: tab(hc_core, "working"), timeout=10)
    ended = hc_core.get(address)["turn"]
    hc_core.send(address, "second")
    # hc types the second send even though the tab works; ECA queues it.
    wait_for(lambda: True if emacs_daemon.eval(
        f'(buffer-local-value (quote eca-chat--queued-prompt) (fake-eca--buffer "{chat_id}"))'
    ) == '"second"' else None, timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first"]

    # The first turn ends and ECA sends the queued prompt at once.
    emacs_daemon.eval(f'(fake-eca-finish "{chat_id}")')
    wait_for(lambda: True if hc_core.get(address)["turn"] == ended + 1 else None, timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first", "second"]
    assert tab(hc_core, "working")

    emacs_daemon.eval(f'(fake-eca-finish "{chat_id}")')
    wait_for(lambda: tab(hc_core, "idle"), timeout=10)
    assert hc_core.get(address)["turn"] == ended + 2
