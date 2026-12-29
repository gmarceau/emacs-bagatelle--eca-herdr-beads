"""Layer 3: a goatbetween given a chat's id reopens it after its tab ended.

Ending a tab (`hc kill`) kills its chat buffer; ECA keeps the chat on
its server.  A new goatbetween for the chat's id must reopen that chat,
history and all, not make a new one titled with the id.
"""

import json
import uuid
from typing import Any

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_send import finish_turn, open_chat, prompts
from tests.live.test_goatbetween_tab import start
from tests.support import HcCore, wait_for, wait_until


def titles(emacs: Emacs) -> str:
    """Return the titles of the live fake chats, joined by |."""
    return str(json.loads(emacs.eval("(fake-eca-titles)")))


def finished(hc_core: HcCore, address: str) -> dict[str, Any]:
    """Wait until the tab `address` ends; return its `hc get`."""
    def probe() -> dict[str, Any] | None:
        got = hc_core.get(address)
        return got if got["state"] == "finished" else None
    return wait_for(probe, timeout=15)


def test_a_killed_tab_resumes_by_id_with_its_history(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    chat_id, address = open_chat(hc_core, emacs_daemon, "Fix the tests")
    hc_core.send(address, "go")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    hc_core.hc("kill", "--json", address)
    assert titles(emacs_daemon) == ""

    again = start(hc_core, emacs_daemon, chat_id, name="again")
    wait_for(lambda: hc_core.find("again", "idle"), timeout=15)
    wait_until(lambda: hc_core.get(again).get("labels", {}).get("eca.chat") == chat_id,
               timeout=10)
    assert titles(emacs_daemon) == "Fix the tests"
    assert prompts(emacs_daemon, chat_id) == ["go"]
    # Reopened in the background, as gm/bagatelle-eca-herdr-display-chats is nil.
    assert emacs_daemon.eval("fake-eca-shown") == "0"


def test_an_unknown_id_is_an_error_not_a_new_chat(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    address = start(hc_core, emacs_daemon, str(uuid.uuid4()), name="nobody")
    got = finished(hc_core, address)
    assert got["exit_code"] == 1
    assert titles(emacs_daemon) == ""


def test_a_server_that_never_opens_the_chat_fails_in_bounded_time(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    chat_id, address = open_chat(hc_core, emacs_daemon, "Slow")
    hc_core.hc("kill", "--json", address)
    emacs_daemon.eval("(setq fake-eca-slow t gm/bagatelle-eca-herdr-open-timeout 1)")

    again = start(hc_core, emacs_daemon, chat_id, name="again")
    got = finished(hc_core, again)
    assert got["exit_code"] == 1
    assert titles(emacs_daemon) == ""
    assert emacs_daemon.eval("(+ 1 1)") == "2"
