"""Layer 3: hc send into a goatbetween tab reaches a (fake) ECA chat in real Emacs."""

import base64
import json
import time

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_tab import start
from tests.support import Background, HcCore, wait_for, wait_until


def open_chat(hc_core: HcCore, emacs: Emacs, title: str) -> tuple[str, str]:
    """Add a fake chat `title` and its tab; return the chat id and the tab's address."""
    emacs.eval('(fake-eca-add-session "/w")')
    chat_id = str(json.loads(emacs.eval(f'(fake-eca-add-chat "{title}")')))
    address = start(hc_core, emacs, title)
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
    chat_id, address = open_chat(hc_core, emacs_daemon, "Fix the tests")
    text = '<hc from="t9 lead">Run «the» tests,\nthen "report" \\ back</hc>'

    send = Background(lambda: hc_core.send("--wait", address, text))
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == [text]
    assert hc_core.find("goat", "working")
    time.sleep(1)
    assert send.running()

    finish_turn(emacs_daemon, chat_id)
    wait = send.result()["wait"]
    assert (wait["reason"], wait["status"]) == ("status", "idle")


def test_sends_to_a_busy_chat_are_queued_and_each_turn_ends_in_hc(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    chat_id, address = open_chat(hc_core, emacs_daemon, "Busy")
    hc_core.send(address, "first")
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    ended = turns_ended(hc_core, address)

    # hc types the second send even though the tab works; ECA queues it.
    hc_core.send(address, "second")
    wait_until(lambda: queued(emacs_daemon, chat_id) == '"second"', timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first"]

    # The first turn ends and ECA sends the queued prompt at once.
    finish_turn(emacs_daemon, chat_id)
    wait_until(lambda: turns_ended(hc_core, address) == ended + 1, timeout=10)
    assert prompts(emacs_daemon, chat_id) == ["first", "second"]
    assert hc_core.find("goat", "working")

    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("goat", "idle"), timeout=10)
    assert turns_ended(hc_core, address) == ended + 2


def lose_a_message(hc_core: HcCore, emacs: Emacs) -> tuple[str, str]:
    """Send "first" to a chat while Emacs cannot pass it on; return chat id and tab."""
    chat_id, address = open_chat(hc_core, emacs, "Lossy")
    emacs.eval("(advice-add 'eca-chat--send-prompt :override"
               " (lambda (&rest _) (error \"cannot send\")) '((name . broken)))")
    hc_core.send(address, "first")
    time.sleep(2)  # several polls
    emacs.eval("(advice-remove 'eca-chat--send-prompt 'broken)")
    return chat_id, address


def test_a_lost_message_keeps_the_tab_in_error(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.LoseMessageLoudly
    # obligation: transition-edge.Message.waiting.undelivered
    _, address = lose_a_message(hc_core, emacs_daemon)
    assert hc_core.get(address)["status"]["state"] == "error"


def test_a_lost_message_is_not_joined_to_the_next(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-entity-creation.DeliverMessage.1
    # obligation: transition-terminal.Message.status
    chat_id, address = lose_a_message(hc_core, emacs_daemon)
    hc_core.send(address, "second")
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == ["second"]


def test_a_hung_emacs_is_an_error_within_seconds(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReportTrouble
    # obligation: config-default.emacs_timeout
    _, address = open_chat(hc_core, emacs_daemon, "Hung")
    # The tab reports idle before it has its chat: wait for its label.
    wait_until(lambda: "eca.chat" in hc_core.get(address)["labels"], timeout=15)
    hang = Background(lambda: emacs_daemon.eval(
        "(let ((start (float-time))) (while (< (- (float-time) start) 16)) t)", timeout=30))
    states: set[str] = set()
    while hang.running() and "error" not in states:
        states.add(str(hc_core.get(address)["status"]["state"]))
        time.sleep(0.5)
    hang.result(timeout=20)
    assert "error" in states
    wait_until(lambda: hc_core.get(address)["status"]["state"] == "idle", timeout=15)
