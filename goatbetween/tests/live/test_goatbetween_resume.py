"""Layer 3: a goatbetween given a chat's id reopens it after its tab ended.

Ending a tab (`hc kill`) kills its chat buffer; ECA keeps the chat on
its server.  A new goatbetween for the chat's id must reopen that chat,
history and all, not make a new one titled with the id.
"""

import json
import uuid
from typing import Any

from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_send import finish_turn, open_chat, prompts
from tests.live.test_goatbetween_tab import refusal, start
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


def saved_chat(emacs: Emacs, title: str) -> str:
    """Add a chat that ECA titled `title` and close it, so that only ECA keeps it."""
    chat_id = str(json.loads(emacs.eval(f'(fake-eca-add-chat "{title}")')))
    assert Chats(emacs).close(chat_id)
    return chat_id


def break_server(emacs: Emacs, folder: str) -> None:
    """Add a session on `folder` whose server fails every request."""
    emacs.eval(f'(fake-eca-add-session "{folder}")')
    emacs.eval("(advice-add 'eca-api-request-sync :before (lambda (session &rest _)"
               f' (when (equal (fake-eca-session-folders session) \'("{folder}"))'
               ' (error "server down"))))')


def test_a_saved_chat_is_reopened_by_title(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReopenSavedChat
    # obligation: rule-failure.CreateChatForNewTitle.3
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Fix the tests")
    assert Chats(emacs_daemon).attach("Fix the tests", "/w") == chat_id


def test_a_title_given_to_a_new_chat_survives_its_closing(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.CreateChatForNewTitle
    # obligation: rule-success.ReopenSavedChat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chats = Chats(emacs_daemon)
    chat_id = chats.attach("Given title", "/w")
    # ECA's server learns of a chat at its first prompt: Emacs tells it
    # the title once a turn has ended.
    chats.submit(chat_id, "hi")
    emacs_daemon.eval(f'(fake-eca-finish "{chat_id}")')
    assert chats.close(chat_id)
    assert chats.attach(chat_id, "/w") == chat_id
    assert titles(emacs_daemon) == "Given title"


def test_a_title_of_an_open_and_a_saved_chat_is_refused(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseAmbiguousTitle
    # obligation: rule-failure.AttachToOpenChat.2
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    saved = saved_chat(emacs_daemon, "Twice")
    emacs_daemon.eval('(fake-eca-add-chat "Twice")')
    why = refusal(emacs_daemon, "Twice", "/w")
    assert why is not None and saved in why


def test_a_title_is_refused_when_a_server_does_not_answer(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseWhenSavedChatsCannotBeSearched
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    break_server(emacs_daemon, "/down")
    assert refusal(emacs_daemon, "New or not?", "/w") is not None
    assert titles(emacs_daemon) == ""


def test_an_id_is_found_although_another_server_fails(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReopenSavedChat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Fix the tests")
    break_server(emacs_daemon, "/down")
    # From /down, so that the server that fails is asked first.
    assert refusal(emacs_daemon, chat_id, "/down") is None
    assert titles(emacs_daemon) == "Fix the tests"
