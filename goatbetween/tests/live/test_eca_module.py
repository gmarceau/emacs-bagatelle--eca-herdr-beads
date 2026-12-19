"""Layer 3: ECA's module gm/eca-herdr on a real ECA server and a real hc core.

The goatbetween (on the fake emacsclient, as chat c1) labels its tab;
the module, in a real `eca server` (no model: see eca_server.py), finds
that tab for chat c1's shell commands.  The module's /hc-tab command
runs a shell command through ECA, so it shows what the chat's `hc`
commands would get.  Skipped when the ECA server ($ECA, default
~/.emacs.d/eca/eca) is missing.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.contract.test_goatbetween_send import open_tab
from tests.live.eca_server import ECA, EcaServer
from tests.support import REPO, FakeEmacsclient, HcCore, wait_until

MODULE = REPO / "eca-module" / "gm_eca_herdr.clj"


@pytest.fixture
def eca_server(hc_core: HcCore, tmp_path: Path) -> Iterator[EcaServer]:
    """A real ECA server with the module, reaching the throwaway core.

    It runs as if Emacs were started in a tab of that core (t99), whose
    identity a chat with no tab of its own must not take.
    """
    if not Path(ECA).exists():
        pytest.skip(f"no ECA server at {ECA}")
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
    address = open_tab(hc_core, fake_emacsclient, "idle")
    wait_until(lambda: bool(hc_core.get(address).get("labels")), timeout=10)
    assert eca_server.command("c1", "/hc-tab") == (
        f"HC_TERMINAL_ID={address} HC_TERMINAL_SOCKET={hc_core.socket}")


def test_a_chat_without_a_tab_runs_its_commands_as_no_tab(
    hc_core: HcCore, eca_server: EcaServer,
) -> None:
    assert eca_server.command("c2", "/hc-tab") == "HC_TERMINAL_ID= HC_TERMINAL_SOCKET="
