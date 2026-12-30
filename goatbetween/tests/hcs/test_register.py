"""Unit tests of `hcs register` (dotfiles-5px.31, dotfiles-yim): an ECA chat
gives itself a herdr tab, a goatbetween, and the output says what was done.

hc is never run: herdr.hc is a stub answering by hc command, with a list of
answers for `get` (one per poll). space() and goatbetween_on_path() are
stubbed too; time.sleep does nothing. register raises when it refuses:
`give` runs it through hcs.outcome, as main does, for what the user sees.
"""

from collections.abc import Mapping
from types import ModuleType
from typing import Any

import pytest

from eca_herdr_goatbetween import harness, herdr
from tests.support import HCS_SETTINGS

LS_EMPTY: dict[str, Any] = {"terminals": []}
RUN_OK: dict[str, Any] = {"address": "t5"}
LIVE: dict[str, Any] = {"address": "t5", "state": "live", "labels": {}}
LABELLED: dict[str, Any] = {"address": "t5", "state": "live",
                             "labels": {"eca.chat": "c1"}}


class StubHC:
    """herdr.hc: answers by command; `ls` with --label answers `chat_ls`,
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
    monkeypatch.setattr(herdr, "space", lambda cwd, on, timeout: "s1")
    monkeypatch.setattr(harness, "goatbetween_on_path", lambda: True)
    monkeypatch.setattr(hcs.time, "sleep", lambda seconds: None)
    return hcs


def give(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
         stub: StubHC, name: str = "orchestrator", **settings: Any) -> tuple[bool, str]:
    """Run register from /proj with hc stubbed by `stub`, and the shipped
    settings but for `settings`; whether it registered, and what it printed."""
    monkeypatch.setattr(herdr, "hc", stub)
    given = HCS_SETTINGS.model_copy(update=settings)
    code = hcs.outcome(lambda: hcs.register(name, "/proj", given) or 0)
    return code == 0, capsys.readouterr().out


def test_main_routes_register(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """`hcs register` needs no argument: name orchestrator, cwd here; exit 1 on refusal."""
    got: list[tuple[str, str]] = []

    def register(name: str, cwd: str, settings: Any) -> None:
        got.append((name, cwd))
        if len(got) == 1:
            raise hcs.Refusal("no")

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
    assert out.startswith("registered ECA chat c1: herdr tab t5 (orchestrator)")
    assert "but this command had" not in out


def test_the_output_explains_what_this_run_did(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Success states, from this run's facts, the tab, its name and space,
    what it runs and why, what works now, and where to read more."""
    _, out = give(chat, monkeypatch, capsys, StubHC())
    assert out == (
        "registered ECA chat c1: herdr tab t5 (orchestrator), space s1 (for --cwd /proj)\n"
        "- t5 runs eca-herdr-goatbetween, labelled eca.chat=c1: "
        "hc send t5 becomes a prompt in this chat\n"
        "- ECA module gm/eca-herdr sets HC_TERMINAL_ID=t5 for this chat's next shell commands: "
        "hcs launch works; REPORTs arrive as prompts once your turn ends\n"
        "more: hcs --skill (ECA chats); "
        "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"
        "/blob/main/docs/goatbetween.md\n")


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
    assert "herdr tab t5 (orchestrator-3; orchestrator was taken)" in out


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
    monkeypatch.setattr(harness, "goatbetween_on_path", lambda: False)
    stub = StubHC()
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out.startswith("eca-herdr-goatbetween is not on the hc core's PATH, so no herdr "
                          "tab can start it: install it (uv tool install")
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
    monkeypatch.setattr(herdr, "last_lines", lambda terminal: f"  screen of {terminal}")
    stub = StubHC(gets=[LIVE, {"address": "t5", "state": "finished", "labels": {}}])
    returned, out = give(chat, monkeypatch, capsys, stub)
    assert not returned
    assert out == "herdr tab t5 (orchestrator) ended before it found this chat:\n  screen of t5\n"


def test_gives_up_after_the_timeout(
    chat: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    stub = StubHC(gets=[LIVE])
    returned, out = give(chat, monkeypatch, capsys, stub, register_timeout=0)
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
