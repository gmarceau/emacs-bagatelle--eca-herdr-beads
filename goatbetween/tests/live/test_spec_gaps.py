"""Layer 3: what goatbetween.allium asks for and the code does not do yet.

Each test states the intended behaviour, so it fails today: `gap` marks
it as an expected failure, with the bead that will fix it.  The marks
are strict: once a gap is fixed its test passes, which fails the run
until the mark is removed.  Move the test to the file of its subject then.
"""

import json
import time
from pathlib import Path

import pytest

from eca_herdr_goatbetween.chat import ChatError, Chats
from eca_herdr_goatbetween.emacs import Emacs
from tests.live.test_goatbetween_resume import titles
from tests.live.test_goatbetween_send import open_chat, prompts
from tests.live.test_goatbetween_tab import start
from tests.support import Background, HcCore, wait_until


def gap(bead: str) -> pytest.MarkDecorator:
    """Mark a test of behaviour that BEAD is to bring."""
    return pytest.mark.xfail(raises=AssertionError, strict=True, reason=bead)


def refusal(emacs: Emacs, chat: str, cwd: str) -> str | None:
    """Attach to `chat` from `cwd`; return why Emacs refused, None if it did not."""
    try:
        Chats(emacs).attach(chat, cwd)
    except ChatError as err:
        return str(err)
    return None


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


def folders_with_chats(emacs: Emacs) -> str:
    """Return the folders of the sessions that have a chat, as Emacs prints them."""
    return emacs.eval("(mapcan (lambda (s) (when (fake-eca-session-chats s)"
                      " (copy-sequence (fake-eca-session-folders s))))"
                      " (eca-vals eca--sessions))")


@gap("dotfiles-smc.3")
def test_a_session_does_not_hold_a_sibling_folder(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.CreateChatForNewTitle
    emacs_daemon.eval('(fake-eca-add-session "/w/foobar")')
    emacs_daemon.eval('(fake-eca-add-session "/w/foo")')
    assert refusal(emacs_daemon, "T", "/w/foobar") is None
    assert folders_with_chats(emacs_daemon) == '("/w/foobar")'


@gap("dotfiles-smc.3")
def test_a_new_chat_outside_every_session_is_refused(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseNewChatOutsideEverySession
    # obligation: rule-failure.CreateChatForNewTitle.4
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    assert refusal(emacs_daemon, "T", "/elsewhere") is not None
    assert titles(emacs_daemon) == ""


@gap("dotfiles-smc.4")
def test_a_saved_chat_is_reopened_by_title(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReopenSavedChat
    # obligation: rule-failure.CreateChatForNewTitle.3
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Fix the tests")
    assert Chats(emacs_daemon).attach("Fix the tests", "/w") == chat_id


@gap("dotfiles-smc.4")
def test_a_title_given_to_a_new_chat_survives_its_closing(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.CreateChatForNewTitle
    # obligation: rule-success.ReopenSavedChat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chats = Chats(emacs_daemon)
    chat_id = chats.attach("Given title", "/w")
    assert chats.close(chat_id)
    assert chats.attach(chat_id, "/w") == chat_id
    assert titles(emacs_daemon) == "Given title"


@gap("dotfiles-smc.4")
def test_a_title_of_an_open_and_a_saved_chat_is_refused(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseAmbiguousTitle
    # obligation: rule-failure.AttachToOpenChat.2
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    saved = saved_chat(emacs_daemon, "Twice")
    emacs_daemon.eval('(fake-eca-add-chat "Twice")')
    why = refusal(emacs_daemon, "Twice", "/w")
    assert why is not None and saved in why


@gap("dotfiles-smc.4")
def test_a_title_is_refused_when_a_server_does_not_answer(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseWhenSavedChatsCannotBeSearched
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    break_server(emacs_daemon, "/down")
    assert refusal(emacs_daemon, "New or not?", "/w") is not None
    assert titles(emacs_daemon) == ""


@gap("dotfiles-smc.4")
def test_an_id_is_found_although_another_server_fails(emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReopenSavedChat
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = saved_chat(emacs_daemon, "Fix the tests")
    break_server(emacs_daemon, "/down")
    # From /down, so that the server that fails is asked first.
    assert refusal(emacs_daemon, chat_id, "/down") is None
    assert titles(emacs_daemon) == "Fix the tests"


@gap("dotfiles-smc.5")
def test_a_second_tab_for_a_chat_is_refused(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.RefuseChatThatHasATab
    # obligation: rule-failure.AttachToOpenChat.4
    # obligation: entity-relationship.Chat.tab
    chat_id, first = open_chat(hc_core, emacs_daemon, "One tab")
    second = start(hc_core, emacs_daemon, chat_id, name="second")
    wait_until(lambda: hc_core.get(second)["state"] == "finished"
               or "eca.chat" in hc_core.get(second)["labels"], timeout=15)
    got = hc_core.get(second)
    assert (got["state"], got["exit_code"]) == ("finished", 1)
    assert first in hc_core.hc("read", second)
    assert hc_core.get(first)["state"] == "live"


def lose_a_message(hc_core: HcCore, emacs: Emacs) -> tuple[str, str]:
    """Send "first" to a chat while Emacs cannot pass it on; return chat id and tab."""
    chat_id, address = open_chat(hc_core, emacs, "Lossy")
    emacs.eval("(advice-add 'eca-chat--send-prompt :override"
               " (lambda (&rest _) (error \"cannot send\")) '((name . broken)))")
    hc_core.send(address, "first")
    time.sleep(2)  # several polls
    emacs.eval("(advice-remove 'eca-chat--send-prompt 'broken)")
    return chat_id, address


@gap("dotfiles-smc.1")
def test_a_lost_message_keeps_the_tab_in_error(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.LoseMessageLoudly
    # obligation: transition-edge.Message.waiting.undelivered
    _, address = lose_a_message(hc_core, emacs_daemon)
    assert hc_core.get(address)["status"]["state"] == "error"


@gap("dotfiles-smc.1")
def test_a_lost_message_is_not_joined_to_the_next(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-entity-creation.DeliverMessage.1
    # obligation: transition-terminal.Message.status
    chat_id, address = lose_a_message(hc_core, emacs_daemon)
    hc_core.send(address, "second")
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == ["second"]


@gap("dotfiles-smc.2")
def test_a_hung_emacs_is_an_error_within_seconds(hc_core: HcCore, emacs_daemon: Emacs) -> None:
    # obligation: rule-success.ReportTrouble
    # obligation: config-default.emacs_timeout
    _, address = open_chat(hc_core, emacs_daemon, "Hung")
    hang = Background(lambda: emacs_daemon.eval(
        "(let ((start (float-time))) (while (< (- (float-time) start) 16)) t)"))
    states: set[str] = set()
    while hang.running() and "error" not in states:
        states.add(str(hc_core.get(address)["status"]["state"]))
        time.sleep(0.5)
    hang.result(timeout=20)
    assert "error" in states


@gap("dotfiles-smc.6")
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
