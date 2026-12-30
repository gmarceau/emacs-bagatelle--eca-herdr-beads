"""Unit tests of `hcs resume` (dotfiles-lqr): a bead's child, its herdr tab
closed, comes back on its saved session, in a new herdr tab named after
the bead, with its parent the caller.

hc is never run: herdr.hc is a stub answering by hc command. bd, the Herdr
space and the saved sessions are stubbed too. resume raises when it
refuses: `resumed` runs it through hcs.outcome, as main does."""

import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from plumbum import local

from eca_herdr_goatbetween import bd, harness, herdr, sessions
from eca_herdr_goatbetween.errors import HcFailed
from tests.support import HCS_SETTINGS

SESSION = sessions.Session("0b5e-55", datetime(2026, 12, 30, 20, 2, tzinfo=UTC),
                           local.path("/x.jsonl"))
SENT = {"address": "t7", "first_message": {"sent": True}}


@dataclass
class Resumed:
    """What `run_resume` saw: hc's calls, the templates written, the exit code
    and what was printed."""

    calls: list[tuple[str, ...]] = field(default_factory=list)
    written: dict[str, str] = field(default_factory=dict)
    code: int = 0
    out: str = ""
    err: str = ""

    def runs(self) -> list[tuple[str, ...]]:
        return [call for call in self.calls if call[0] == "run"]


def run_resume(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
               capsys: pytest.CaptureFixture[str], *, bead: str = "bd-1",
               message: str | None = None, given: Mapping[str, str] | None = None,
               on: str | None = None, terminal: Mapping[str, Any] | None = None,
               run: Mapping[str, Any] = SENT, description: str = "",
               claude: sessions.Session | None = SESSION,
               eca: sessions.Session | None = None) -> Resumed:
    """Run hcs.resume from caller t9 with hc, bd and the sessions stubbed:
    `terminal` is what hc get gives for the bead (None: hc has none),
    `description` the bead's, `claude` and `eca` the sessions found."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    seen = Resumed()

    def hc(*args: str) -> Mapping[str, Any]:
        seen.calls.append(args)
        if args[0] == "get":
            if terminal is None:
                raise HcFailed("get", "not_found", "no such terminal")
            return terminal
        if args[0] == "run":
            return run
        raise AssertionError(f"unexpected hc call {args}")

    monkeypatch.setattr(herdr, "hc", hc)
    monkeypatch.setattr(herdr, "space", lambda cwd, on_, timeout: "s1")
    monkeypatch.setattr(herdr, "write_template",
                        lambda name, text: seen.written.__setitem__(name, text))
    monkeypatch.setattr(harness, "goatbetween_on_path", lambda: True)
    monkeypatch.setattr(bd, "read_bead",
                        lambda cwd, one: bd.Bead(id=one, title="Fix it", description=description))
    monkeypatch.setattr(bd, "claim", lambda *args: pytest.fail("resume claims nothing"))
    monkeypatch.setattr(sessions, "claude_session", lambda cwd, one: claude)
    monkeypatch.setattr(sessions, "eca_chat", lambda one: eca)
    seen.code = int(hcs.outcome(lambda: hcs.resume(
        bead, message, "/tmp/proj", dict(given or {}), on, settings=HCS_SETTINGS) or 0))
    seen.out, seen.err = capsys.readouterr()
    return seen


def test_resume_runs_the_resume_template_on_the_session(
        hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """The child of the bead's Model: line, its resume template, named after
    the bead in its Herdr space, labelled with the session; its task the
    message; a line saying what it resumed."""
    seen = run_resume(hcs, monkeypatch, capsys, message="see my comments",
                      description="Model: --model opus", terminal={"address": "t3",
                                                                   "state": "finished"})
    assert seen.code == 0, seen.out + seen.err
    assert seen.runs() == [(
        "run", "--bg", "--name", "bd-1", "--cwd", "/tmp/proj", "--label", "herdr.space=s1",
        "--label", "herdr.tab=tab-bd-1", "--label", "hcs.resume=0b5e-55",
        "subagent-claude-opus-resume", "see my comments")]
    assert list(seen.written) == ["subagent-claude-opus-resume"]
    assert "--resume" in seen.written["subagent-claude-opus-resume"]
    assert seen.out == ("bd-1: resumed t7 as claude --model opus, session 0b5e-55 "
                        "(last worked 2026-12-30 20:02 UTC)\n")


def test_resume_default_message(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                                capsys: pytest.CaptureFixture[str]) -> None:
    """No message: the child waits for the user."""
    seen = run_resume(hcs, monkeypatch, capsys)
    assert seen.runs()[0][-1] == hcs.RESUME_MESSAGE


def test_resume_eca_uses_the_saved_chat(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    """--harness eca: ECA's saved chat, not Claude's session."""
    chat = sessions.Session("c-1", SESSION.last, SESSION.path)
    seen = run_resume(hcs, monkeypatch, capsys, given={"harness": "eca"}, eca=chat,
                      claude=None)
    assert seen.code == 0, seen.out + seen.err
    assert "hcs.resume=c-1" in seen.runs()[0]
    assert seen.runs()[0][-2] == "subagent-eca-resume"


@pytest.mark.parametrize(("kwargs", "said"), [
    ({"terminal": {"address": "t3", "state": "live"}},
     "bd-1 has a live herdr tab, t3: hc send it instead"),
    ({"claude": None}, "bd-1: no session to resume: none of Claude Code's transcripts"),
    ({"on": "vm1"}, "hcs resume resumes children on this host only, for now: no --on"),
    ({"description": "Model: Opus."}, "bd-1: refused: its line 'Model: Opus.'"),
])
def test_resume_refuses_and_starts_nothing(
        hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
        kwargs: dict[str, Any], said: str) -> None:
    """A live herdr tab, no session, --on, a bad Model: line: exit 1, said on
    stdout, no herdr tab started, never a new child."""
    seen = run_resume(hcs, monkeypatch, capsys, **kwargs)
    assert seen.code == 1
    assert seen.out.startswith(said), seen.out
    assert seen.runs() == []


def test_resume_needs_a_caller(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                               capsys: pytest.CaptureFixture[str]) -> None:
    """No HC_TERMINAL_ID: no one to report to."""
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
    code = hcs.outcome(lambda: hcs.resume("bd-1", None, "/tmp", {}, settings=HCS_SETTINGS))
    assert code == 1
    assert capsys.readouterr().out.startswith("no HC_TERMINAL_ID")


def test_resume_message_unsent(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                               capsys: pytest.CaptureFixture[str]) -> None:
    """The herdr tab started but hc did not send the message: said, exit 1."""
    seen = run_resume(hcs, monkeypatch, capsys,
                      run={"address": "t7", "first_message": {"sent": False,
                                                              "reason": "no status"}})
    assert seen.code == 1
    assert "bd-1: message NOT sent (no status)" in seen.out


def test_resume_command_line(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """hcs resume BEAD [MESSAGE] with launch's child options and --cwd."""
    calls: list[tuple[Any, ...]] = []
    monkeypatch.setattr(hcs, "resume", lambda *args, settings: calls.append(args))
    assert hcs.main(["hcs", "resume", "--effort", "low", "--cwd", "/tmp", "bd-1", "hi"]) == 0
    assert calls == [("bd-1", "hi", "/tmp", {"effort": "low"}, None)]
    assert hcs.main(["hcs", "resume", "bd-2"]) == 0
    assert calls[-1][:2] == ("bd-2", None)


@pytest.mark.parametrize(("child", "expected"), [
    (harness.Child(model="opus"), "claude --permission-mode auto --model opus --resume 0b5e-55"),
    (harness.Child(harness="eca"), f"{harness.GOATBETWEEN} 0b5e-55"),
])
def test_resume_command_reads_the_label(tmp_path: Path, child: harness.Child,
                                        expected: str) -> None:
    """The resume template's command, run by sh as hc runs it, finds the
    session id in its herdr tab's label: a fake hc prints the terminal,
    and fake claude and goatbetween print their words."""
    for program in ("claude", harness.GOATBETWEEN):
        fake = tmp_path / program
        fake.write_text(f'#!/bin/sh\necho {program} "$@"\n')
        fake.chmod(0o755)
    (tmp_path / "hc").write_text(
        '#!/bin/sh\n[ "$1 $2 $3" = "get t7 --json" ] || exit 9\n'
        'echo \'{"address":"t7","labels":{"herdr.space":"s1","hcs.resume":"0b5e-55",'
        '"herdr.tab":"tab-bd-1"},"state":"live"}\'\n')
    (tmp_path / "hc").chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "HC_TERMINAL_ID": "t7"}
    ran = subprocess.run(["sh", "-c", child.resume_command()], env=env, capture_output=True,
                         text=True, check=True)
    assert ran.stdout.strip() == expected
