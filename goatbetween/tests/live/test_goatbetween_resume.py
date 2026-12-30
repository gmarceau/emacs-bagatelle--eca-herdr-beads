"""Layer 3: a goatbetween given a chat's id reopens it after its herdr tab ended.

Ending a herdr tab (`hc kill`) kills its chat buffer; ECA keeps the chat
on its server.  A new goatbetween for the chat's id must reopen that
chat, history and all, not make a new one titled with the id.

How Emacs finds a chat (unknown ids, slow or failing servers, titles
that are saved, taken twice or new) is tested on mocks, in the ERT
tests of goatbetween-attach; tests/live/test_fake_eca.py checks the
fake ECA's server against a real one.
"""

import json

from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_send import finish_turn, open_chat, prompts
from tests.live.test_goatbetween_tab import start
from tests.support import HcCore, wait_for, wait_until


def titles(emacs: Emacs) -> str:
    """Return the titles of the live fake chats, joined by |."""
    return str(json.loads(emacs.eval("(fake-eca-titles)")))


def test_a_killed_tab_resumes_by_id_with_its_history(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: transition-edge.Chat.open.saved
    # obligation: transition-edge.Chat.saved.open
    # obligation: rule-success.ReopenSavedChat
    # obligation: rule-success.KillClosesTheChat
    # obligation: config-default.show_chats
    # obligation: invariant.NoChatIsTitledWithAnId
    chat_id, address = open_chat(hc_core, emacs_daemon, "Fix the tests")
    hc_core.send(address, "go")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    hc_core.hc("kill", "--json", address)
    assert titles(emacs_daemon) == ""

    again = start(hc_core, emacs_daemon, chat_id, name="again")
    # The herdr tab labels itself with the chat it found.
    wait_until(lambda: hc_core.get(again).get("labels", {}).get("eca.chat") == chat_id,
               timeout=15)
    wait_for(lambda: hc_core.find("again", "idle"), timeout=10)
    assert titles(emacs_daemon) == "Fix the tests"
    assert prompts(emacs_daemon, chat_id) == ["go"]
    # Reopened in the background, as gm/bagatelle-goatbetween-display-chats is nil.
    assert emacs_daemon.eval("fake-eca-shown") == "0"


def saved_chat(emacs: Emacs, title: str) -> str:
    """Add a chat that ECA titled `title` and close it, so that only ECA keeps it."""
    chat_id = str(json.loads(emacs.eval(f'(fake-eca-add-chat "{title}")')))
    assert Chats(emacs).close(chat_id, 10)
    return chat_id


def test_a_title_given_to_a_new_chat_survives_its_closing(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.CreateChatForNewTitle
    # obligation: rule-success.ReopenSavedChat
    # obligation: when-set.CreateChatForNewTitle.HerdrTab.chat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chats = Chats(emacs_daemon)
    chat_id = chats.attach("Given title", "/w")
    # ECA's server learns of a chat at its first prompt: Emacs tells it
    # the title once a turn has ended.
    chats.submit(chat_id, "hi")
    emacs_daemon.eval(f'(fake-eca-finish "{chat_id}")')
    assert chats.close(chat_id, 10)
    assert chats.attach(chat_id, "/w") == chat_id
    assert titles(emacs_daemon) == "Given title"
