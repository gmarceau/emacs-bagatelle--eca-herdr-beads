"""Layer 1: the goatbetween's own herdr tab, labelled through a fake hc."""

from typing import Any

import pytest
from plumbum import LocalPath, local

from eca_herdr_goatbetween import herdr
from eca_herdr_goatbetween.errors import HerdrError, NoHerdrLayout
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


# A fake hc for show_in_herdr: `hc get` prints the terminal, with GOT's
# labels; every call is appended to `calls`, one line, socket first.
SHOWING_HC = """#!/bin/sh
echo "$HC_SOCKET $*" >> "$(dirname "$0")/calls"
case "$1" in
  get) printf '%s' '{{"address": "t7", "labels": {got}}}'; exit {get_code} ;;
  *) printf '{{}}'; exit {label_code} ;;
esac
"""


def showing_hc(tmp: LocalPath, got: str = "{}", get_code: int = 0, label_code: int = 0) -> str:
    """Write a fake hc whose `hc get` gives labels `got`; see SHOWING_HC."""
    return script(tmp / "hc", SHOWING_HC.format(got=got, get_code=get_code,
                                                label_code=label_code))


def calls(tmp: LocalPath) -> list[str]:
    """The fake hc's calls, in order."""
    return (tmp / "calls").read_text().splitlines()


def fake_space(monkeypatch: pytest.MonkeyPatch, answer: str | Exception = "spc9") -> list[str]:
    """Stand in for herdr.space; return where each call was asked, and on which socket."""
    asked: list[str] = []

    def space(cwd: str, on: str | None, layout_timeout: float) -> str:
        asked.append(f"{local.env.get('HC_SOCKET')} {cwd} {on} {layout_timeout:g}")
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(herdr, "space", space)
    return asked


def test_a_tab_herdr_does_not_show_gets_the_projects_space(
        tmp: LocalPath, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = fake_space(monkeypatch)
    own = OwnTab("t7", "/s/hc.sock", showing_hc(tmp, got='{"ws": "dotfiles"}'),
                 timeout=HC_TIMEOUT)
    assert own.show_in_herdr("/repo/sub", 4) == "spc9"
    assert asked == ["/s/hc.sock /repo/sub None 4"]
    assert calls(tmp) == ["/s/hc.sock get --json t7",
                          "/s/hc.sock label --json t7 herdr.space=spc9 herdr.tab=tab-t7"]


def test_a_tab_herdr_shows_keeps_its_place(
        tmp: LocalPath, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = fake_space(monkeypatch)
    got = '{"herdr.space": "spc1", "herdr.tab": "tab-w1"}'
    own = OwnTab("t7", "/s/hc.sock", showing_hc(tmp, got=got), timeout=HC_TIMEOUT)
    assert own.show_in_herdr("/repo", 4) is None
    assert asked == []
    assert calls(tmp) == ["/s/hc.sock get --json t7"]


@pytest.mark.parametrize(("hc_kw", "space", "match"), [
    ({"get_code": 1}, "spc9", "hc get exited 1"),
    ({"got": '"nonsense"'}, "spc9", "hc get printed no terminal"),
    ({}, HerdrError("cannot read the Herdr layout"), "cannot find the Herdr space of /repo"),
    ({"label_code": 2}, "spc9", "hc label exited 2"),
], ids=["get fails", "get unreadable", "no layout", "label fails"])
def test_show_in_herdr_raises_when_it_cannot(
        tmp: LocalPath, monkeypatch: pytest.MonkeyPatch, hc_kw: dict[str, Any],
        space: str | Exception, match: str) -> None:
    fake_space(monkeypatch, space)
    with pytest.raises(HcError, match=match):
        OwnTab("t7", "/s/hc.sock", showing_hc(tmp, **hc_kw),
               timeout=HC_TIMEOUT).show_in_herdr("/repo", 4)


def test_a_core_herdr_never_ran_on_gets_no_place(
        tmp: LocalPath, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_space(monkeypatch, NoHerdrLayout("no Herdr layout"))
    own = OwnTab("t7", "/s/hc.sock", showing_hc(tmp), timeout=HC_TIMEOUT)
    assert own.show_in_herdr("/repo", 4) is None
    assert calls(tmp) == ["/s/hc.sock get --json t7"]
