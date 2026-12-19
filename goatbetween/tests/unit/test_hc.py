"""Layer 1: the goatbetween's own tab, labelled through a fake hc."""

import stat
from pathlib import Path

import pytest

from eca_herdr_goatbetween.hc import HcError, OwnTab

FAKE_HC = """#!/bin/sh
printf '%s\\n' "$HC_SOCKET" "$@" > "$(dirname "$0")/calls"
exit {code}
"""


def fake_hc(tmp_path: Path, code: int = 0) -> str:
    """Write a fake hc that records its socket and arguments and exits `code`."""
    path = tmp_path / "hc"
    path.write_text(FAKE_HC.format(code=code))
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


def test_the_tab_comes_from_the_cores_variables() -> None:
    env = {"HC_TERMINAL_ID": "t7", "HC_TERMINAL_SOCKET": "/s/hc.sock"}
    assert OwnTab.of(env, "myhc") == OwnTab("t7", "/s/hc.sock", "myhc")
    assert OwnTab.of({"HC_TERMINAL_ID": "t7"}) is None
    assert OwnTab.of({"HC_TERMINAL_ID": "", "HC_TERMINAL_SOCKET": ""}) is None


def test_label_names_the_chat_and_the_socket_on_that_core(tmp_path: Path) -> None:
    OwnTab("t7", "/s/hc.sock", fake_hc(tmp_path)).label("chat-1")
    assert (tmp_path / "calls").read_text().splitlines() == [
        "/s/hc.sock", "label", "--json", "t7", "eca.chat=chat-1", "eca.socket=/s/hc.sock"]


def test_a_failed_label_raises(tmp_path: Path) -> None:
    with pytest.raises(HcError, match="exited 3"):
        OwnTab("t7", "/s/hc.sock", fake_hc(tmp_path, code=3)).label("chat-1")
    with pytest.raises(HcError, match="not found"):
        OwnTab("t7", "/s/hc.sock", str(tmp_path / "nohc")).label("chat-1")
