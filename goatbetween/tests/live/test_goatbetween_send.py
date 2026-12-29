"""Layer 3: hc send into a goatbetween reaches a (fake) ECA chat in real Emacs."""

import base64
import json
import time

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_tab import start
from tests.support import Background, HcCore, wait_for, wait_until


def open_chat(hc_core: HcCore, emacs: Emacs, title: str) -> tuple[str, str]:
    """Add a fake chat `title` and its herdr tab; return the chat id and the tab's address.

    Return once the herdr tab has the chat, as its label says.
    """
    emacs.eval('(fake-eca-add-session "/w")')
    chat_id = str(json.loads(emacs.eval(f'(fake-eca-add-chat "{title}")')))
    address = start(hc_core, emacs, title)
    wait_until(lambda: hc_core.get(address)["labels"].get("eca.chat") == chat_id, timeout=15)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=15)
    return chat_id, address


def prompts(emacs: Emacs, chat_id: str) -> list[str]:
    """Return the prompts the fake chat `chat_id` got, oldest first."""
    printed = emacs.eval(f'(fake-eca-prompts "{chat_id}")').strip('"')
    return [str(p) for p in json.loads(base64.b64decode(printed).decode("utf-8"))]


def queued(emacs: Emacs, chat_id: str) -> str:
    """Return the prompt ECA holds for when the chat's turn ends, as Emacs prints it."""
    return emacs.eval("(buffer-local-value (quote eca-chat--queued-prompt)"
                      f' (fake-eca--buffer "{chat_id}"))')


def finish_turn(emacs: Emacs, chat_id: str) -> None:
    """End the fake chat's turn, as ECA does when the model is done."""
    emacs.eval(f'(fake-eca-finish "{chat_id}")')


def turns_ended(hc_core: HcCore, address: str) -> int:
    """Return hc's turn of `address`: how many of its turns ended."""
    return int(hc_core.get(address)["turn"])


def test_a_send_becomes_the_chats_prompt_and_wait_ends_with_its_turn(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.TextArrivesUnchanged
    # obligation: surface-guarantee.HerdrTabForAgents.WaitFollowsTheTurn
    # obligation: rule-success.DeliverMessage
    chat_id, address = open_chat(hc_core, emacs_daemon, "Fix the tests")
    text = '<hc from="t9 lead">Run «the» tests,\nthen "report" \\ back</hc>'

    send = Background(lambda: hc_core.send("--wait", address, text))
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == [text]
    assert hc_core.find("goat", "working")
    time.sleep(0.5)  # a few polls: the wait does not end before the turn
    assert send.running()

    finish_turn(emacs_daemon, chat_id)
    result = send.result()
    assert result["started"] is True
    assert (result["wait"]["reason"], result["wait"]["status"]) == ("status", "idle")


def test_sends_to_a_busy_chat_are_queued_and_each_turn_ends_in_hc(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    # obligation: rule-success.ReportTurnEndBeforeQueuedTurn
    # obligation: entity-relationship.Chat.prompts
    # obligation: rule-success.QueueMessageForBusyChat
    # obligation: rule-success.SendQueueAsOnePrompt
    # obligation: entity-relationship.Prompt.messages
    # obligation: entity-relationship.Chat.queue
    # obligation: entity-optional.Message.queued_in
    # obligation: entity-optional.Message.prompt
    chat_id, address = open_chat(hc_core, emacs_daemon, "Busy")
    hc_core.send(address, "first")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    ended = turns_ended(hc_core, address)

    # hc types the next sends even though the herdr tab works; ECA queues them,
    # joined, as one prompt.
    hc_core.send(address, "second")
    wait_until(lambda: queued(emacs_daemon, chat_id) == '"second"', timeout=10)
    hc_core.send(address, "third")
    # Emacs prints the newline that joins them as \n.
    wait_until(lambda: queued(emacs_daemon, chat_id) == '"second\\nthird"', timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first"]

    # The first turn ends and ECA sends the queued prompt at once.
    finish_turn(emacs_daemon, chat_id)
    wait_until(lambda: turns_ended(hc_core, address) == ended + 1, timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first", "second\nthird"]
    assert hc_core.find("goat", "working")

    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    assert turns_ended(hc_core, address) == ended + 2
