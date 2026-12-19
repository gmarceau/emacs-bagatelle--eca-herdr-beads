"""Layer 3: a (fake) ECA chat in real Emacs is woken by the note of a child it ran.

The chat's `hc run` goes out as its goatbetween tab, as ECA's module
gm/eca-herdr runs it (tests/live/test_eca_module.py checks the module
itself on a real ECA server).  When the child exits, the core types its
note into the tab, and the goatbetween hands it to the chat as a new
prompt: the chat starts a turn, and hc sees the tab working.
"""

import json

from eca_herdr_goatbetween.emacs import Emacs
from tests.contract.test_goatbetween_identity import as_the_chat
from tests.live.test_goatbetween_send import finish_turn, open_chat, prompts
from tests.support import HcCore, wait_for, wait_until


def test_a_child_note_wakes_the_chat_with_a_new_turn(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    chat_id, address = open_chat(hc_core, emacs_daemon, "Lead")
    wait_until(lambda: hc_core.get(address).get("labels", {}).get("eca.chat") == chat_id,
               timeout=10)
    chat = as_the_chat(hc_core, chat_id)

    child = json.loads(chat.hc("run", "--bg", "--json", "--name", "kid", "sh", "-c",
                               "echo all tests pass; sleep 1; exit 0"))
    assert child["parent"] == address
    assert prompts(emacs_daemon, chat_id) == []

    note = wait_for(lambda: next(iter(prompts(emacs_daemon, chat_id)), None), timeout=15)
    assert note.startswith(f"<hc>{child['address']} kid exited (exit 0).")
    assert "all tests pass" in note
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)

    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
