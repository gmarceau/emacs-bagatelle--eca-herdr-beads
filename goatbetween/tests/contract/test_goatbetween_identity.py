"""Layer 2: an ECA chat sends as its goatbetween tab, on a real core and the fake emacsclient.

The goatbetween labels its tab eca.chat=<chat id> and eca.socket=<the
core's socket>.  ECA's module gm/eca-herdr finds the tab by that label
and runs the chat's shell commands with the tab's HC_TERMINAL_ID and
HC_TERMINAL_SOCKET; `as_the_chat` does the same here.  Pins what that
relies on: a send from the chat is tagged with the tab, what it runs is
the tab's child, and the note about a child that exits is typed into
the tab, which submits it to the chat.  Names do not work in
HC_TERMINAL_ID, and empty variables read as unset.
"""

import json
import sys
from pathlib import Path

from eca_herdr_goatbetween.osc import report
from tests.contract.test_goatbetween_send import open_tab
from tests.support import FakeEmacsclient, HcCore, wait_for, wait_until


# A tab that reports `argv[1]` and appends what is typed into it to the file `argv[2]`.
LOGGER = """
import os, sys, tty
sys.stdout.write(sys.argv[1]); sys.stdout.flush()
tty.setraw(0)
with open(sys.argv[2], "ab") as log:
    while chunk := os.read(0, 4096):
        log.write(chunk); log.flush()
"""


def as_the_chat(hc_core: HcCore, chat_id: str) -> HcCore:
    """Return hc as ECA's module runs it for chat `chat_id`: as the tab labelled with it."""
    listed = json.loads(hc_core.hc("ls", "--json", "--label", f"eca.chat={chat_id}"))
    address = listed["terminals"][0]["address"]
    socket = hc_core.get(address)["labels"]["eca.socket"]
    return HcCore(hc_core.socket, {**hc_core.env, "HC_TERMINAL_ID": address,
                                   "HC_TERMINAL_SOCKET": socket})


def test_the_tab_is_labelled_with_its_chat_and_the_cores_socket(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    address = open_tab(hc_core, fake_emacsclient, "idle")
    labels = wait_for(lambda: hc_core.get(address).get("labels") or None, timeout=10)
    assert labels == {"eca.chat": "c1", "eca.socket": hc_core.socket}
    assert as_the_chat(hc_core, "c1").env["HC_TERMINAL_ID"] == address


def test_what_the_chat_runs_is_the_tabs_child_and_its_exit_note_reaches_the_chat(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    address = open_tab(hc_core, fake_emacsclient, "idle")
    wait_until(lambda: bool(hc_core.get(address).get("labels")), timeout=10)
    chat = as_the_chat(hc_core, "c1")

    child = json.loads(chat.hc("run", "--bg", "--json", "--name", "kid", "sh", "-c",
                               "echo kid says bye; sleep 1; exit 3"))
    assert child["parent"] == address
    note = wait_for(lambda: next((t for t in fake_emacsclient.submitted()
                                  if "kid exited" in t), None), timeout=15)
    assert note.startswith(f"<hc>{child['address']} kid exited (exit 3).")
    assert f"hc read {child['address']}" in note


def test_a_send_from_the_chat_is_tagged_with_the_tab(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    address = open_tab(hc_core, fake_emacsclient, "idle")
    wait_until(lambda: bool(hc_core.get(address).get("labels")), timeout=10)
    chat = as_the_chat(hc_core, "c1")
    log = tmp_path / "typed"
    receiver = str(json.loads(hc_core.hc(
        "run", "--bg", "--json", "--name", "receiver", sys.executable, "-c", LOGGER,
        report("idle", app="claude"), str(log)))["address"])

    chat.send(receiver, "hello")
    # (hc does not tag a send a tab makes to itself.)
    wait_until(lambda: log.exists() and f'<hc from="{address} goat">hello</hc>'
               in log.read_text(errors="replace"), timeout=15)


def test_a_name_is_not_an_identity_and_empty_variables_are_none(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient,
) -> None:
    address = open_tab(hc_core, fake_emacsclient, "idle")
    for env in ({"HC_TERMINAL_ID": "goat", "HC_TERMINAL_SOCKET": hc_core.socket},
                {"HC_TERMINAL_ID": "", "HC_TERMINAL_SOCKET": ""}):
        caller = HcCore(hc_core.socket, {**hc_core.env, **env})
        child = json.loads(caller.hc("run", "--bg", "--json", "sh", "-c", "exit 0"))
        assert child.get("parent") is None
        caller.send(address, f"from {env['HC_TERMINAL_ID'] or 'nobody'}")
    wait_until(lambda: len(fake_emacsclient.submitted()) == 2, timeout=15)
    assert fake_emacsclient.submitted() == ["from goat", "from nobody"]
