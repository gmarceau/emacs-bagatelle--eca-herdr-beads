"""Layer 3: a goatbetween tab on a real core shows a (fake) ECA chat in real Emacs."""

import json
import shutil

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.emacs import Emacs
from tests.support import GOATBETWEEN, HcCore, wait_for, wait_until


def start(hc_core: HcCore, emacs: Emacs, chat: str, name: str = "goat") -> str:
    """Run the goatbetween for `chat` in a new tab `name`; return its address."""
    assert emacs.socket is not None
    out = hc_core.hc(
        "run", "--bg", "--json", "--name", name, GOATBETWEEN,
        "--emacsclient", shutil.which("emacsclient") or "emacsclient",
        "--socket", emacs.socket, "--cwd", "/w", "--interval", "0.2", chat,
    )
    return str(json.loads(out)["address"])


def refusal(emacs: Emacs, chat: str, cwd: str) -> str | None:
    """Attach to `chat` from `cwd`; return why Emacs refused, None if it did not."""
    try:
        Chats(emacs).attach(chat, cwd)
    except ChatError as err:
        return str(err)
    return None


def folders_with_chats(emacs: Emacs) -> str:
    """Return the folders of the sessions that have a chat, as Emacs prints them."""
    return emacs.eval("(mapcan (lambda (s) (when (fake-eca-session-chats s)"
                      " (copy-sequence (fake-eca-session-folders s))))"
                      " (eca-vals eca--sessions))")


def test_the_tab_follows_the_chat_until_its_buffer_dies(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "Fix the tests")'))
    address = start(hc_core, emacs_daemon, "Fix the tests")
    # The tab reports idle before it has its chat; its screen tells them apart.
    wait_until(lambda: 'ECA chat "Fix the tests" · idle' in hc_core.hc("read", address),
               timeout=15)
    assert hc_core.find("goat", "idle")

    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote running))')
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)
    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote waiting-answer))')
    wait_for(lambda: hc_core.find("goat", "blocked"), timeout=10)
    assert hc_core.get(address)["status"]["kind"] == "question"

    emacs_daemon.eval(f'(fake-eca-kill "{chat_id}")')
    wait_for(lambda: hc_core.gone("goat"), timeout=10)


def test_a_chat_named_by_id_or_created_when_missing(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "By id")'))
    start(hc_core, emacs_daemon, chat_id, name="byid")
    start(hc_core, emacs_daemon, "Brand new", name="new")
    wait_for(lambda: hc_core.find("byid", "idle"), timeout=15)
    wait_for(lambda: hc_core.find("new", "idle"), timeout=15)
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == "By id|Brand new"


def test_a_session_does_not_hold_a_sibling_folder(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.CreateChatForNewTitle
    emacs_daemon.eval('(fake-eca-add-session "/w/foobar")')
    emacs_daemon.eval('(fake-eca-add-session "/w/foo")')
    assert refusal(emacs_daemon, "T", "/w/foobar") is None
    assert folders_with_chats(emacs_daemon) == '("/w/foobar")'


def test_a_new_chat_outside_every_session_is_refused(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseNewChatOutsideEverySession
    # obligation: rule-failure.CreateChatForNewTitle.4
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    assert refusal(emacs_daemon, "T", "/elsewhere") is not None
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == ""


def test_a_second_tab_for_a_chat_is_refused(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseChatThatHasATab
    # obligation: rule-failure.AttachToOpenChat.4
    # obligation: entity-relationship.Chat.tab
    from tests.live.test_goatbetween_send import open_chat

    chat_id, first = open_chat(hc_core, emacs_daemon, "One tab")
    # A tab reports idle before it has its chat: wait for its label.
    wait_until(lambda: "eca.chat" in hc_core.get(first)["labels"], timeout=15)
    second = start(hc_core, emacs_daemon, chat_id, name="second")
    wait_until(lambda: hc_core.get(second)["state"] == "finished"
               or "eca.chat" in hc_core.get(second)["labels"], timeout=15)
    got = hc_core.get(second)
    assert (got["state"], got["exit_code"]) == ("finished", 1)
    assert f"this chat already has tab {first}" in hc_core.hc("read", second)
    # Ending the refused tab left the chat open, and its first tab live.
    assert hc_core.get(first)["state"] == "live"
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == "One tab"
