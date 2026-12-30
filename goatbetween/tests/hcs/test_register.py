"""Unit tests of `hcs register` (dotfiles-5px.31, dotfiles-yim): an ECA chat
gives itself a herdr tab, a goatbetween, and the output says what was done.

hc is never run: hcs.hc is a stub answering by hc command, with a list of
answers for `get` (one per poll). space() and missing_goatbetween() are
stubbed too; time.sleep does nothing.
"""

from collections.abc import Mapping
from types import ModuleType
from typing import Any

import pytest

LS_EMPTY: dict[str, Any] = {"terminals": []}
RUN_OK: dict[str, Any] = {"address": "t5"}
LIVE: dict[str, Any] = {"state": "live", "labels": {}}
LABELLED: dict[str, Any] = {"state": "live", "labels": {"eca.chat": "c1"}}


class StubHC:
    """hcs.hc: answers by command; `ls` with --label answers `chat_ls`,
    without it `all_ls`; `get` pops `gets` in order. Records every call."""

    def __init__(self, *, chat_ls: Mapping[str, Any] = LS_EMPTY,
                 all_ls: Mapping[str, Any] = LS_EMPTY, run: Mapping[str, Any] = RUN_OK,
                 gets: list[dict[str, Any]] | None = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.chat_ls, self.all_ls, self.run = chat_ls, all_ls, run
        self.gets = list(gets if gets is not None else [LIVE, LABELLED])

    def __call__(self, *args: str) -> Mapping[str, Any]:
        self.calls.append(args)
        if args[0] == "ls":
            return self.chat_ls if "--label" in args else self.all_ls
        if args[0] == "run":
            return self.run
        if args[0] == "get":
            return self.gets.pop(0) if len(self.gets) > 1 else self.gets[0]
        raise AssertionError(f"unexpected hc call {args}")

    def runs(self) -> list[tuple[str, ...]]:
        """The hc run calls."""
        return [call for call in self.calls if call[0] == "run"]


@pytest.fixture
def chat(monkeypatch: pytest.MonkeyPatch, hcs: ModuleType) -> ModuleType:
    """hcs as run from ECA chat c1 with no herdr tab: ECA_CHAT_ID=c1 and
    HC_TERMINAL_ID empty (as ECA's module sets it), space s1, the
    goatbetween installed, and no real sleeping."""
    monkeypatch.setenv("ECA_CHAT_ID", "c1")
    monkeypatch.setenv("HC_TERMINAL_ID", "")
    monkeypatch.setattr(hcs, "space", lambda cwd, on: "s1")
    monkeypatch.setattr(hcs, "missing_goatbetween", lambda: None)
    monkeypatch.setattr(hcs.time, "sleep", lambda seconds: None)
    return hcs


def give(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
         stub: StubHC, name: str = "orchestrator", **kwargs: Any) -> tuple[bool, str]:
    """Run register from /proj with hc stubbed by `stub`; what it returned and printed."""
    monkeypatch.setattr(hcs, "hc", stub)
    returned = hcs.register(name, "/proj", **kwargs)
    return returned, capsys.readouterr().out


def test_main_routes_register(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """`hcs register` needs no argument: name orchestrator, cwd here; exit 1 on refusal."""
    got: list[tuple[str, str]] = []

    def register(name: str, cwd: str) -> bool:
        got.append((name, cwd))
        return len(got) > 1

    monkeypatch.setattr(hcs, "register", register)
    assert hcs.main(["hcs", "register"]) == 1
    assert hcs.main(["hcs", "register", "--name", "boss", "--cwd", "/x"]) == 0
    assert got[0][0] == "orchestrator" and got[0][1].startswith("/")
    assert got[1] == ("boss", "/x")


def test_starts_a_goatbetween_for_this_chat_and_waits_for_its_label(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(gets=[LIVE, LIVE, LABELLED])
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert returned
    assert stub.runs() == [
        ("run", "--bg", "--no-parent", "--name", "orchestrator", "--cwd", "/proj",
         "--label", "herdr.space=s1", "--label", "herdr.tab=tab-orchestrator",
         "eca-herdr-goatbetween", "--cwd", "/proj", "c1")]
    assert sum(call[0] == "get" for call in stub.calls) == 3
    assert out.startswith("this chat's herdr tab: t5 (orchestrator)")
    assert "but this command had" not in out


def test_the_output_explains_what_this_run_did(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Success says, from this run's facts, what the tab is, its name and
    place, why the chat needed it, and what works now."""
    _, out = give(chat, monkeypatch, capsys, StubHC())
    flat = " ".join(out.split())
    for fact in ("named orchestrator, hc terminal t5",
                 "Herdr space of /proj's project (space s1)",
                 "eca-herdr-goatbetween, a goatbetween",
                 "ECA chat c1 (this chat)",
                 "labelled its tab eca.chat=c1",
                 "hc sends only to herdr tabs",
                 "HC_TERMINAL_ID=t5",
                 "`hcs launch` works",
                 "arrive here as new prompts"):
        assert fact in flat, fact
    assert "was taken" not in out
    assert "creates if it is not there yet" not in out


def test_the_output_says_when_herdr_makes_a_new_space(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(chat, "space", lambda cwd, on: "hcs-0123")
    _, out = give(chat, monkeypatch, capsys, StubHC())
    assert "(space hcs-0123, which Herdr creates if it is not there yet)" in " ".join(out.split())


def test_a_taken_name_gets_the_next_free_suffix(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(all_ls={"terminals": [{"address": "t1", "name": "orchestrator"},
                                        {"address": "t2", "name": "orchestrator-2"},
                                        {"address": "t3"}]})
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert returned
    [run] = stub.runs()
    assert run[run.index("--name") + 1] == "orchestrator-3"
    assert "herdr.tab=tab-orchestrator-3" in run
    assert "(orchestrator-3)" in out
    assert "named orchestrator-3 (orchestrator was taken)" in out


def test_refused_outside_an_eca_chat(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("ECA_CHAT_ID", raising=False)
    monkeypatch.setenv("HC_TERMINAL_ID", "t2")  # a herdr tab's shell, say
    stub = StubHC()
    returned, out = give(hcs, monkeypatch, capsys, stub)
    assert not returned
    assert out.startswith("not an ECA chat (no ECA_CHAT_ID)")
    assert stub.calls == []


def test_refused_when_the_chat_has_a_herdr_tab(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(chat_ls={"terminals": [{"address": "t4", "name": "orchestrator"}]})
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out == "this chat already has herdr tab t4: its shell commands send as it\n"
    assert stub.calls == [("ls", "--label", "eca.chat=c1")]


def test_refused_without_the_goatbetween(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(chat, "missing_goatbetween", lambda: "  it is not on the PATH")
    stub = StubHC()
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out == "it is not on the PATH\n"
    assert stub.runs() == []


def test_a_failed_run_says_so(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(run={"error": {"kind": "invalid", "message": "name taken"}})
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out == "herdr tab orchestrator: launch failed: name taken\n"


def test_a_goatbetween_that_ends_shows_its_last_lines(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(chat, "last_lines", lambda terminal: f"  screen of {terminal}")
    stub = StubHC(gets=[LIVE, {"state": "finished", "labels": {}}])
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out == "herdr tab t5 (orchestrator) ended before it found this chat:\n  screen of t5\n"


def test_gives_up_after_the_timeout(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(gets=[LIVE])
    returned, out = give(chat, monkeypatch, capsys, stub, timeout=0)
    assert not returned
    assert "has not found this chat within 0 s" in out
    assert "hc kill t5" in out


def test_warns_when_the_eca_module_did_not_set_hc_terminal_id(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A chat with no herdr tab gets HC_TERMINAL_ID empty from gm/eca-herdr;
    one set means the module did not run, so the tab would not be used."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t1")
    returned, out = give(chat, monkeypatch, capsys, StubHC())
    assert returned
    assert "but this command had HC_TERMINAL_ID=t1" in out
    assert "install:eca-module" in out
