"""Layer 3: a goatbetween tab on a real core shows a (fake) ECA chat in real Emacs."""

import json
import shutil
import sys
from pathlib import Path

from eca_herdr_goatbetween.emacs import Emacs
from tests.support import HcCore, Terminal, wait_for

GOATBETWEEN = str(Path(sys.executable).parent / "eca-herdr-goatbetween")


def start(hc_core: HcCore, emacs: Emacs, chat: str, name: str = "goat") -> str:
    """Run the goatbetween for `chat` in a new tab `name`; return its address."""
    assert emacs.socket is not None
    out = hc_core.hc(
        "run", "--bg", "--json", "--name", name, GOATBETWEEN,
        "--emacsclient", shutil.which("emacsclient") or "emacsclient",
        "--socket", emacs.socket, "--cwd", "/w", "--interval", "0.2", chat,
    )
    return str(json.loads(out)["address"])


def tab(hc_core: HcCore, status: str, name: str = "goat") -> Terminal | None:
    """Return the tab `name` once hc ls lists it as agent eca with `status`."""
    return next((t for t in hc_core.ls()
                 if t.name == name and t.agent == "eca" and t.status == status), None)


def test_the_tab_follows_the_chat_until_its_buffer_dies(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "Fix the tests")'))
    address = start(hc_core, emacs_daemon, "Fix the tests")
    wait_for(lambda: tab(hc_core, "idle"), timeout=15)
    assert 'ECA chat "Fix the tests" · idle' in hc_core.hc("read", address)

    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote running))')
    wait_for(lambda: tab(hc_core, "working"), timeout=10)
    emacs_daemon.eval(f'(fake-eca-set-status "{chat_id}" (quote waiting-answer))')
    wait_for(lambda: tab(hc_core, "blocked"), timeout=10)
    assert hc_core.get(address)["status"]["kind"] == "question"

    emacs_daemon.eval(f'(fake-eca-kill "{chat_id}")')
    wait_for(lambda: None if any(t.name == "goat" for t in hc_core.ls()) else True,
             timeout=10)


def test_a_chat_named_by_id_or_created_when_missing(
    hc_core: HcCore, emacs_daemon: Emacs,
) -> None:
    emacs_daemon.eval('(fake-eca-add-session "/w")')
    chat_id = json.loads(emacs_daemon.eval('(fake-eca-add-chat "By id")'))
    start(hc_core, emacs_daemon, chat_id, name="byid")
    start(hc_core, emacs_daemon, "Brand new", name="new")
    wait_for(lambda: tab(hc_core, "idle", name="byid"), timeout=15)
    wait_for(lambda: tab(hc_core, "idle", name="new"), timeout=15)
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == "By id|Brand new"
