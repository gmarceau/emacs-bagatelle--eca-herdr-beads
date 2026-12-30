"""Layer 3: ECA's module gm/eca-herdr on a real ECA server and a real hc core.

The goatbetween (on the fake emacsclient, as chat c1) labels its herdr tab;
the module, in a real `eca server` (no model: see eca_server.py), finds
that herdr tab for chat c1's shell commands.  The module's /hc-tab command
runs a shell command through ECA, so it shows what the chat's `hc`
commands would get.  A chatStart hook runs the chat's own commands.
Skipped when the ECA server ($ECA, default ~/.emacs.d/eca/eca) is
missing.
"""

import os
import shlex
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.contract.test_goatbetween_send import open_tab
from tests.live.eca_server import ECA, EcaServer
from tests.support import REPO, FakeEmacsclient, HcCore, wait_until

MODULE = REPO / "goatbetween" / "eca-module" / "gm_eca_herdr.clj"


def require_eca() -> None:
    """Skip when there is no ECA server."""
    if not Path(ECA).exists():
        pytest.skip(f"no ECA server at {ECA}")


@pytest.fixture
def eca_server(hc_core: HcCore, tmp_path: Path) -> Iterator[EcaServer]:
    """A real ECA server with the module, reaching the throwaway core.

    It runs as if Emacs were started in a herdr tab of that core (t99), whose
    identity a chat with no herdr tab of its own must not take.
    """
    require_eca()
    server = EcaServer(tmp_path / "eca", MODULE, {
        "HC_SOCKET": hc_core.socket,
        "HC_TERMINAL_ID": "t99", "HC_TERMINAL_SOCKET": hc_core.socket})
    try:
        server.start()
        yield server
    finally:
        server.stop()


def test_a_chat_with_a_tab_runs_its_commands_as_the_tab(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, eca_server: EcaServer,
) -> None:
    # obligation: rule-success.ChatSendsAsItsHerdrTab
    # obligation: rule-failure.ChatWithNoHerdrTabSendsAsNobody.1
    address = open_tab(hc_core, fake_emacsclient, "idle")
    # The herdr tab labels itself with the chat it found.
    wait_until(lambda: "eca.chat" in hc_core.get(address).get("labels", {}), timeout=10)
    assert eca_server.command("c1", "/hc-tab") == (
        f"HC_TERMINAL_ID={address} HC_TERMINAL_SOCKET={hc_core.socket}")


def test_a_chat_without_a_tab_runs_its_commands_as_no_tab(
    hc_core: HcCore, eca_server: EcaServer,
) -> None:
    # obligation: rule-success.ChatWithNoHerdrTabSendsAsNobody
    # obligation: rule-failure.ChatSendsAsItsHerdrTab.1
    # obligation: rule-failure.WhatTheChatStartsIsTheHerdrTabsChild.1
    assert eca_server.command("c2", "/hc-tab") == "HC_TERMINAL_ID= HC_TERMINAL_SOCKET="


def chat_start_hook(command: str, out: Path) -> dict[str, Any]:
    """ECA hooks that run `command` as each chat starts, its output going to `out`."""
    return {"chat-commands": {"type": "chatStart", "actions": [
        {"type": "shell", "shell": f"{{ {command}; }} > {shlex.quote(str(out))} 2>&1"}]}}


@pytest.mark.parametrize(("fake_hc", "why"), [
    ('echo "the core is unavailable" >&2; exit 5', "the core is unavailable"),
    ("echo not JSON", "printed no JSON"),
    # A herdr tab labelled with the chat, but not with its core's socket.
    ('case "$1" in ls) echo \'{"terminals": [{"address": "t1"}]}\';;'
     ' get) echo \'{"labels": {"eca.chat": "c3"}}\';; *) exit 9;; esac',
     "herdr tab t1 has no eca.socket label"),
], ids=["hc fails", "hc prints no JSON", "tab has no socket label"])
def test_a_chat_whose_tab_cannot_be_looked_up_has_its_hc_commands_fail(
    tmp_path: Path, fake_hc: str, why: str,
) -> None:
    # obligation: rule-success.RefuseToSendWhenTheHerdrTabIsUnknown
    """Its hc commands fail and say why; its other commands still run."""
    require_eca()
    fake = tmp_path / "bin" / "hc"
    fake.parent.mkdir()
    fake.write_text(f"#!/bin/sh\n{fake_hc}\n")
    fake.chmod(0o755)
    out = tmp_path / "chat-commands.out"
    server = EcaServer(
        tmp_path / "eca", MODULE, {"PATH": f"{fake.parent}:{os.environ['PATH']}"},
        hooks=chat_start_hook('hc send t1 hi; echo "hc: $?"; echo "other: ran"', out))
    try:
        server.start()
        shown = server.command("c3", "/hc-tab")
        wait_until(lambda: out.exists() and "other:" in out.read_text(), timeout=10)
    finally:
        server.stop()
    said = out.read_text()
    assert "gm/eca-herdr" in said and "chat c3" in said and why in said
    assert "hc: 1" in said
    assert "other: ran" in said
    assert "gm/eca-herdr" in shown and why in shown
