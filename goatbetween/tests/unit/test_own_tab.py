"""Layer 1: the goatbetween's own herdr tab, labelled through a fake hc."""


import pytest
from plumbum import LocalPath

from eca_herdr_goatbetween.own_tab import HcError, OwnTab
from tests.support import HC_TIMEOUT, script

FAKE_HC = """#!/bin/sh
printf '%s\\n' "$HC_SOCKET" "$@" > "$(dirname "$0")/calls"
printf '%s' '{out}'
exit {code}
"""


def fake_hc(tmp: LocalPath, code: int = 0, out: str = "") -> str:
    """Write a fake hc that records its socket and arguments, prints `out` and exits `code`."""
    return script(tmp / "hc", FAKE_HC.format(code=code, out=out))


def test_the_tab_comes_from_the_cores_variables() -> None:
    env = {"HC_TERMINAL_ID": "t7", "HC_TERMINAL_SOCKET": "/s/hc.sock"}
    assert OwnTab.of(env, HC_TIMEOUT, "myhc") == OwnTab("t7", "/s/hc.sock", "myhc",
                                                        timeout=HC_TIMEOUT)
    assert OwnTab.of({"HC_TERMINAL_ID": "t7"}, HC_TIMEOUT) is None
    assert OwnTab.of({"HC_TERMINAL_ID": "", "HC_TERMINAL_SOCKET": ""}, HC_TIMEOUT) is None


def test_label_names_the_chat_and_the_socket_on_that_core(tmp: LocalPath) -> None:
    OwnTab("t7", "/s/hc.sock", fake_hc(tmp), timeout=HC_TIMEOUT).label("chat-1")
    assert (tmp / "calls").read_text().splitlines() == [
        "/s/hc.sock", "label", "--json", "t7", "eca.chat=chat-1", "eca.socket=/s/hc.sock"]


def test_label_none_takes_both_labels_off(tmp: LocalPath) -> None:
    OwnTab("t7", "/s/hc.sock", fake_hc(tmp), timeout=HC_TIMEOUT).label(None)
    assert (tmp / "calls").read_text().splitlines() == [
        "/s/hc.sock", "label", "--json", "t7", "eca.chat=", "eca.socket="]


def test_a_failed_label_raises(tmp: LocalPath) -> None:
    with pytest.raises(HcError, match="exited 3"):
        OwnTab("t7", "/s/hc.sock", fake_hc(tmp, code=3), timeout=HC_TIMEOUT).label("chat-1")
    with pytest.raises(HcError, match="not found"):
        OwnTab("t7", "/s/hc.sock", str(tmp / "nohc"), timeout=HC_TIMEOUT).label("chat-1")


def test_others_lists_the_chats_live_tabs_but_this_one(tmp: LocalPath) -> None:
    out = '{"terminals": [{"address": "t5"}, {"address": "t7"}]}'
    own = OwnTab("t7", "/s/hc.sock", fake_hc(tmp, out=out), timeout=HC_TIMEOUT)
    assert own.others("chat-1") == ["t5"]
    assert (tmp / "calls").read_text().splitlines() == [
        "/s/hc.sock", "ls", "--json", "--label", "eca.chat=chat-1"]


@pytest.mark.parametrize(("code", "out"), [
    (1, ""), (0, "nonsense"), (0, '{"terms": []}'),
    (0, '{"terminals": [{"name": "no address"}]}'), (0, '{"terminals": "t5"}'),
])
def test_others_raises_when_hc_cannot_tell(tmp: LocalPath, code: int, out: str) -> None:
    with pytest.raises(HcError):
        OwnTab("t7", "/s/hc.sock", fake_hc(tmp, code=code, out=out),
               timeout=HC_TIMEOUT).others("chat-1")


def hanging_hc(tmp: LocalPath) -> str:
    """Write a fake hc that never answers."""
    return script(tmp / "hc", "#!/bin/sh\nexec sleep 30\n")


def test_a_label_that_hangs_raises_in_time(tmp: LocalPath) -> None:
    with pytest.raises(HcError, match="no answer within 0.3 s"):
        OwnTab("t7", "/s/hc.sock", hanging_hc(tmp), timeout=0.3).label("chat-1")


def test_others_that_hangs_raises_in_time(tmp: LocalPath) -> None:
    with pytest.raises(HcError, match="no answer within 0.3 s"):
        OwnTab("t7", "/s/hc.sock", hanging_hc(tmp), timeout=0.3).others("chat-1")
