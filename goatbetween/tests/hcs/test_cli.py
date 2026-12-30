"""CLI tests for the extensionless hcs script (bead sk-gyv.8, findings T5+T6).

Scope: ``main``/plumbum dispatch plus the ``launch`` and ``finish``
branches. The ``hcs`` fixture loads a fresh module per test and the autouse
fixture points HOME at tmp_path. Tests never spawn the real ``hc`` binary:
they monkeypatch module attributes (herdr.hc, herdr.write_template, herdr.space)
with recording stubs. hc error JSON always has the shape
``{'error': {'kind': ..., 'message': ...}}``; usage errors exit with code 2.
launch and finish raise what failed: the helpers of the same names run them
through hcs.outcome, as main does, for what the user would see.
"""

import inspect
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from plumbum import CommandNotFound, cli, local

from eca_herdr_goatbetween import bd, harness, herdr
from eca_herdr_goatbetween.chat import ChatError, Choices
from eca_herdr_goatbetween.emacs import EmacsError
from eca_herdr_goatbetween.errors import (BdError, HarnessError, HcFailed, HerdrError,
                                          ModelLineError)
from tests.support import HCS as HCS_PATH
from tests.support import (HCS_SETTINGS, FakeEmacsclient, FakeRunHc, FinishCall, LaunchCall, b64,
                           emacs)


def said(hcs: ModuleType, command: Callable[[], object]) -> int:
    """`command`'s exit code, what failed said as hcs's main says it."""
    return int(hcs.outcome(lambda: command() or 0))


def launch(hcs: ModuleType, *args: Any) -> int:
    """hcs.launch(*args) with the shipped settings: its exit code (see said)."""
    return said(hcs, lambda: hcs.launch(*args, settings=HCS_SETTINGS))


def finish(hcs: ModuleType, *args: Any, **kwargs: Any) -> int:
    """hcs.finish(*args, **kwargs): its exit code (see said)."""
    return said(hcs, lambda: hcs.finish(*args, **kwargs))


class FakeHC:
    """Stand-in for the module's ``hc``: the real binary is never run.

    Build with either a sequence of JSON replies, popped once per call in
    order, or a mapping from the first arg (hc's command, e.g. ``'kill'``) to
    that command's JSON reply; commands absent from a mapping reply ``{}``,
    and ``get`` the terminal's address alone.
    Every call is recorded as the ``(*args)`` tuple it received.
    """

    def __init__(self, replies: Iterable[dict[str, Any]] | Mapping[str, dict[str, Any]] = ()
                 ) -> None:
        self.calls: list[tuple[str, ...]] = []
        self._fifo = None if isinstance(replies, Mapping) else list(replies)
        self._by_cmd = replies if isinstance(replies, Mapping) else {}

    def __call__(self, *args: str) -> dict[str, Any]:
        self.calls.append(args)
        if self._fifo is not None:
            return self._fifo.pop(0)
        if args[0] == "get" and "get" not in self._by_cmd:
            return {"address": args[-1]}  # a terminal hc knows, in no state
        return self._by_cmd.get(args[0], {})


@dataclass
class Launched:
    """What run_launch saw: see its docstring."""

    hc: FakeHC
    written: list[str] = field(default_factory=list)
    claimed: list[tuple[str, str]] = field(default_factory=list)
    pushed: list[tuple[str, str]] = field(default_factory=list)
    spaces_asked: list[tuple[str, str | None]] = field(default_factory=list)
    returned: int | None = None
    out: str = ""
    err: str = ""


def run_launch(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
               capsys: pytest.CaptureFixture[str], *, harness_name: str | None = None,
               given: Mapping[str, str] | None = None,
               replies: Iterable[dict[str, Any]], beads: Iterable[str] = ("bd-1",),
               shown: Mapping[str, dict[str, Any]] | None = None,
               cwd: str = "/tmp/proj", space: str = "s1", on: str | None = None,
               missing: str | None = None, claim_fails: str | None = None,
               on_path: Callable[[], bool] | None = None,
               read: Callable[[str, str], bd.Bead] | None = None) -> Launched:
    """Run hcs.launch from caller t9 ($HC_TERMINAL_ID) with every hc and bd
    touchpoint stubbed.

    `given` are the child options on the command line (`harness_name` is short for
    {'harness': harness_name}); `shown` is what bd show gives for each bead ({} for
    one left out: no title, no Model: line). Returns hc's recorded calls, the
    template names write_template wrote, the (template, machine) pairs
    push_template pushed, the (cwd, bead) pairs claimed, the (cwd, on) pairs
    space() was asked for, what launch printed and its exit code. space is
    the Herdr space id space() returns; on is launch's machine; missing,
    when given, says the goatbetween is not on the core's PATH;
    claim_fails is why every claim fails (None: they succeed); on_path, when
    given, stands for harness.goatbetween_on_path, and read for bd.read_bead.
    """
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    run = Launched(FakeHC(replies))
    monkeypatch.setattr(herdr, "hc", run.hc)
    monkeypatch.setattr(bd, "read_bead", read or (lambda cwd_, bead: (
        as_bead((shown or {}).get(bead, {}), bead) or bd.Bead(id=bead))))

    def claim(cwd_: str, bead: str, timeout: float) -> None:
        run.claimed.append((cwd_, bead))
        if claim_fails:
            raise BdError("update --claim", claim_fails)

    monkeypatch.setattr(bd, "claim", claim)
    monkeypatch.setattr(herdr, "write_template", lambda name, text: run.written.append(name))
    monkeypatch.setattr(herdr, "push_template",
                        lambda name, text, on_: run.pushed.append((name, on_)))
    monkeypatch.setattr(harness, "goatbetween_on_path", on_path or (lambda: missing is None))

    def ask_space(cwd_: str, on_: str | None, timeout: float) -> str:
        run.spaces_asked.append((cwd_, on_))
        return space

    monkeypatch.setattr(herdr, "space", ask_space)
    options = {**(given or {}), **({"harness": harness_name} if harness_name else {})}
    run.returned = launch(hcs, list(beads), cwd, options, on)
    run.out, run.err = capsys.readouterr()
    return run


# ---------------------------- main / plumbum.cli ----------------------------


def test_help_exits_zero(hcs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """``-h`` prints help built from the docstring and exits 0."""
    assert hcs.main(["hcs", "-h"]) == 0
    out = capsys.readouterr().out
    assert str(inspect.getdoc(hcs.Hcs)) in out and "Usage:" in out


def test_skill_prints_skill_md_without_frontmatter(
    hcs: ModuleType, capsys: pytest.CaptureFixture[str],
) -> None:
    """``--skill`` prints SKILL.md beside the script, minus its frontmatter,
    and exits 0 without a subcommand."""
    with pytest.raises(SystemExit) as exc:
        hcs.main(["hcs", "--skill"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    skill_md = (Path(hcs.HERE) / "SKILL.md").read_text()
    assert out.startswith("# Subagents run in herdr tabs")
    assert "name: eca-herdr" not in out
    assert skill_md.endswith(out)


def test_skill_through_a_symlink(tmp_path: Path) -> None:
    """Run as a symlink (as on PATH), hcs still finds the SKILL.md beside its real file."""
    link = tmp_path / "hcs"
    link.symlink_to(HCS_PATH)
    done = subprocess.run([sys.executable, str(link), "--skill"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("# Subagents run in herdr tabs")


BAD_ARGV = [
    [],  # no subcommand
    ["frobnicate", "b1"],  # unknown command
    ["launch"],  # missing beads
    ["launch", "--cwd", "/x"],  # --cwd but no bead
    ["launch", "--harness", "bogus", "b1"],  # unknown harness
    ["launch", "--effort", "bogus", "b1"],  # unknown effort level
    ["wait", "b1"],  # hc wait --children replaces it
    ["hold", "b1"],  # gone: the agent just does not close a herdr tab being read
    ["resume"],  # missing bead
    ["resume", "b1", "hi", "b2"],  # one bead, one message
    ["done"],  # missing beads
]


def prog_of(argv: list[str]) -> str:
    """The command a usage error in `argv` is said for: hcs, or its subcommand."""
    return f"hcs {argv[0]}" if argv and argv[0] in ("launch", "done", "register", "resume") else "hcs"


@pytest.mark.parametrize("argv", BAD_ARGV, ids=lambda argv: " ".join(argv) or "<empty>")
def test_bad_argv_exits_two(
    hcs: ModuleType, argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    """A usage error exits 2, said in two lines on stderr: the error, then
    where the help is; nothing on stdout."""
    assert hcs.main(["hcs", *argv]) == 2
    out, err = capsys.readouterr()
    prog = prog_of(argv)
    assert out == ""
    error, see = err.splitlines()
    assert error.startswith(f"{prog}: error: ") and error != f"{prog}: error: "
    assert see == f"see {prog} --help"


@pytest.mark.parametrize(("argv", "said"), [
    ([], "hcs: error: no subcommand given"),
    (["frobnicate", "b1"], "hcs: error: unknown subcommand 'frobnicate'"),
    (["--bogus"], "hcs: error: Unknown switch --bogus"),
    (["launch", "--bogus", "b1"], "hcs launch: error: Unknown switch --bogus"),
    (["launch", "--model"], "hcs launch: error: Switch --model requires an argument"),
    (["launch", "--harness", "bogus", "b1"],
     "hcs launch: error: Argument of harness expected to be {claude, eca}, not 'bogus'"),
    (["done"], "hcs done: error: Expected at least 1 positional argument, got []"),
], ids=lambda case: " ".join(case) if isinstance(case, list) else None)
def test_a_usage_error_says_what_is_wrong(
    hcs: ModuleType, argv: list[str], said: str, capsys: pytest.CaptureFixture[str],
) -> None:
    """plumbum's errors and hcs's own are said alike, in one line."""
    assert hcs.main(["hcs", *argv]) == 2
    assert capsys.readouterr().err.splitlines()[0] == said


@pytest.mark.parametrize("argv", [["-h"], ["--help-all"], ["-v"], ["launch", "-h"]])
def test_meta_switches_still_print_on_stdout(
    hcs: ModuleType, argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    """--help and the like are SwitchErrors to plumbum too: they are no usage error."""
    assert hcs.main(["hcs", *argv]) == 0
    out, err = capsys.readouterr()
    assert out and err == ""


@pytest.mark.parametrize(("method", "args"), [
    ("_parse_args", (["--bogus"],)),
    ("_validate_args", ({}, [])),
])
def test_plumbum_still_raises_switch_errors(method: str, args: tuple[Any, ...]) -> None:
    """hcs's _Command overrides these two private steps of plumbum's, to turn
    their SwitchError into a UsageError: a plumbum that renames them, or
    stops raising there, fails here instead of printing on stdout again."""

    class Plain(cli.Application):
        """A plain plumbum application: one word."""

        def main(self, word: str) -> None:
            """Takes one word."""

    with pytest.raises(cli.SwitchError):
        getattr(Plain("plain"), method)(*args)


def test_main_launch_routes_deduped_beads(hcs: ModuleType, launches: list[LaunchCall]) -> None:
    """main dedupes beads (first occurrence kept) before calling launch."""
    assert hcs.main(["hcs", "launch", "--cwd", "/tmp/x", "b2", "b1", "b2"]) == 0
    assert launches == [LaunchCall(["b2", "b1"], "/tmp/x", {}, None, None)]


def test_main_launch_takes_the_options_given_and_only_those(
    hcs: ModuleType, launches: list[LaunchCall],
) -> None:
    """An option not given is left out, so a bead's Model: line can give it;
    --harness claude given is told from no --harness."""
    assert hcs.main(["hcs", "launch", "--harness", "eca", "--model", "m", "--agent", "plan",
                     "b1"]) == 0
    assert hcs.main(["hcs", "launch", "--model", "opus", "--effort", "medium", "b1"]) == 0
    assert hcs.main(["hcs", "launch", "--harness", "claude", "b1"]) == 0
    assert [call.given for call in launches] == [
        {"harness": "eca", "model": "m", "agent": "plan"},
        {"model": "opus", "effort": "medium"}, {"harness": "claude"}]


@pytest.mark.parametrize("argv", [["--effort", "huge"], ["--harness", "pi"]])
def test_main_launch_refuses_an_unknown_effort_or_harness(
    hcs: ModuleType, argv: list[str],
) -> None:
    assert hcs.main(["hcs", "launch", *argv, "b1"]) == 2


def test_main_launch_passes_machine(hcs: ModuleType, launches: list[LaunchCall]) -> None:
    """--on reaches launch as its machine."""
    assert hcs.main(["hcs", "launch", "--on", "vm", "b1"]) == 0
    assert [(call.beads, call.on) for call in launches] == [(["b1"], "vm")]


def test_main_done_addresses_beads_on_machine(
    hcs: ModuleType, finishes: list[FinishCall],
) -> None:
    """With --on, done gets MACHINE/bead addresses, deduped, in order, each
    bead followed by its reviewer, which may be missing: hc finds a
    machine's terminals only by that form."""
    assert hcs.main(["hcs", "done", "--on", "vm", "b2", "b1", "b2"]) == 0
    assert hcs.main(["hcs", "done", "--force", "b1"]) == 0
    assert finishes == [
        FinishCall(["vm/b2", "vm/b2-reviewer", "vm/b1", "vm/b1-reviewer"], False,
                   {"vm/b2-reviewer", "vm/b1-reviewer"}),
        FinishCall(["b1", "b1-reviewer"], True, {"b1-reviewer"})]


def test_address_is_bare_name_without_machine(hcs: ModuleType) -> None:
    assert herdr.address("b1", None) == "b1"
    assert herdr.address("b1", "vm") == "vm/b1"


def test_push_template_writes_file_on_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The child's template text goes to the machine's templates folder, by a
    path relative to its home, through hc file write's stdin: the same text as
    on the host, and no link, which a VM could not follow."""
    run = FakeRunHc()
    monkeypatch.setattr(herdr, "run_hc", run)
    child = harness.Child("claude", "opus")
    herdr.push_template(child.template(), harness.template_text(child), "vm")
    [(args, stdin)] = run.calls
    assert args == ["hc", "file", "write", "--on", "vm",
                    ".config/herdr-core/templates/subagent-claude-opus.md", "--json"]
    assert stdin == harness.template_text(child)


def test_push_template_crashes_on_failure(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(herdr, "run_hc", FakeRunHc(code=1, err="no machine"))
    with pytest.raises(HerdrError, match="no machine"):
        herdr.push_template("subagent-claude", "text", "vm")


def test_main_done_calls_finish(hcs: ModuleType, finishes: list[FinishCall]) -> None:
    """done routes to finish, again with an order-preserving dedupe."""
    assert hcs.main(["hcs", "done", "x", "x", "y"]) == 0
    assert [call.terminals for call in finishes] == [["x", "x-reviewer", "y", "y-reviewer"]]


# ---------------------------------- launch ----------------------------------


TASK = "Your name: bd-1\nBead: bd-1"
RUN_CALL = ("run", "--bg", "--name", "bd-1", "--cwd", "/tmp/proj",
            "--label", "herdr.space=s1", "--label", "herdr.tab=tab-bd-1", "subagent-claude", TASK)


def test_launch_hc_error_prints_failed(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A hc run error reports 'launch failed'; no files are written anywhere."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"error": {"kind": "unknown", "message": "herdr says no"}}])
    assert run.out == "bd-1: launch failed: herdr says no\n"
    assert run.hc.calls == [RUN_CALL]
    assert run.written == ["subagent-claude"]
    assert list(tmp_path.iterdir()) == []


def test_launch_claude_sent_prints_started(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A sent message means plain 'started', with hc run the only hc call and
    no state kept on disk (the herdr tab's name and template are its state)."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.out == "bd-1: started a1 as claude\n"
    assert run.returned == 0
    assert len(run.hc.calls) == 1
    assert list(tmp_path.iterdir()) == []
    assert run.claimed == [("/tmp/proj", "bd-1")]


def test_launch_not_sent_prints_reason(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """hcs never sends a task itself; hc's first_message reason is shown
    as-is, after the started line, and the launch exits 1."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1",
                               "first_message": {"sent": False, "reason": "denied"}}])
    assert run.out == ("bd-1: started a1 as claude\n"
                       "bd-1: task NOT sent (denied); check `hc read bd-1` before resending\n")
    assert run.returned == 1


def test_launch_labels_tab_with_space(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The Herdr space and herdr tab --label args come before the template."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.hc.calls == [RUN_CALL]


def test_launch_on_machine_pushes_template_and_runs_there(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """--on copies the template to the machine (never links it locally) and
    passes --on to hc run; the terminal is still named after the bead."""
    run = run_launch(hcs, monkeypatch, capsys, on="vm",
                     replies=[{"address": "vm/t3", "first_message": {"sent": True}}])
    assert run.pushed == [("subagent-claude", "vm")]
    assert run.written == []
    assert run.hc.calls == [("run", "--bg", "--on", "vm", "--name", "bd-1", "--cwd", "/tmp/proj",
                             "--label", "herdr.space=s1", "--label", "herdr.tab=tab-bd-1",
                             "subagent-claude", TASK)]
    assert run.out == "bd-1: started vm/t3 as claude\n"


def test_launch_without_machine_never_pushes(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.pushed == []


def test_launch_on_machine_addresses_follow_ups_by_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The 'task NOT sent' hint names MACHINE/bead, which is the only form hc
    resolves for a machine's terminals."""
    run = run_launch(hcs, monkeypatch, capsys, on="vm",
                     replies=[{"address": "vm/t3",
                               "first_message": {"sent": False, "reason": "exited"}}])
    assert run.out == ("bd-1: started vm/t3 as claude\n"
                       "bd-1: task NOT sent (exited); check `hc read vm/bd-1` before resending\n")


def test_launch_asks_space_once_for_its_cwd_and_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Every bead of one launch goes to the space of --cwd on --on, asked once."""
    run = run_launch(hcs, monkeypatch, capsys, beads=("bd-1", "bd-2"), on="vm",
                     replies=[{"address": "vm/t3", "first_message": {"sent": True}}] * 2)
    assert run.spaces_asked == [("/tmp/proj", "vm")]


@pytest.mark.usefixtures("finishes")
def test_main_line_buffers_stdout(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """main switches stdout to line buffering, so every command's lines reach
    a piped caller as they're printed."""
    got: list[dict[str, Any]] = []

    class Out:
        def reconfigure(self, **kwargs: Any) -> None:
            got.append(kwargs)

    monkeypatch.setattr(hcs.sys, "stdout", Out())
    assert hcs.main(["hcs", "done", "b1"]) == 0
    assert got == [{"line_buffering": True}]


# --------------------------------- finish ------------------------------------


@pytest.mark.parametrize("kill_err,rm_err,expected", [
    (None, None, "bd-1: removed"),
    ("the tab is dead", None, "bd-1: kill: the tab is dead"),
    (None, "no such tab", "bd-1: rm: no such tab"),
    ("the tab is dead", "no such tab", "bd-1: kill: the tab is dead\nbd-1: rm: no such tab"),
], ids=["clean", "kill-error", "rm-error", "both-errors"])
def test_finish_reports_kill_and_rm_errors(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    kill_err: str | None, rm_err: str | None, expected: str,
) -> None:
    """finish looks the herdr tab up, then runs kill then rm even when kill fails,
    and says each error in its line; done exits 1 then."""
    replies: dict[str, dict[str, Any]] = {
        command: {"error": {"kind": "runtime", "message": err}}
        for command, err in (("kill", kill_err), ("rm", rm_err)) if err}
    fake_hc = FakeHC(replies)
    monkeypatch.setattr(herdr, "hc", fake_hc)
    assert finish(hcs, ["bd-1"]) == (1 if kill_err or rm_err else 0)
    assert capsys.readouterr().out == expected + "\n"
    assert fake_hc.calls == [("get", "bd-1"), ("kill", "bd-1"), ("rm", "bd-1")]


def test_finish_says_a_terminal_hc_cannot_get_and_goes_on(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """An hc error answer to get: that terminal is not closed (no kill, no
    rm), the next one is; done exits 1."""
    calls: list[tuple[str, ...]] = []

    def hc(*args: str) -> dict[str, Any]:
        calls.append(args)
        if args == ("get", "bd-1"):
            return {"error": {"kind": "runtime", "message": "busy"}}
        return {"address": args[-1]} if args[0] == "get" else {}

    monkeypatch.setattr(herdr, "hc", hc)
    assert finish(hcs, ["bd-1", "bd-2"]) == 1
    assert capsys.readouterr().out == "bd-2: removed\nbd-1: not closed: busy\n"
    assert calls == [("get", "bd-1"), ("get", "bd-2"), ("kill", "bd-2"), ("rm", "bd-2")]


def test_finish_stops_when_the_focus_cannot_be_told(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A Herdr view that can't be read: closing a live herdr tab might close
    the one the user reads, so nothing more is closed; done exits 2."""
    view = tmp_path / ".config" / "herdr-app" / "view.json"
    view.parent.mkdir(parents=True)
    view.write_text("{not json")
    fake_hc = FakeHC({"get": {"state": "live", "address": "t1"}})
    monkeypatch.setattr(herdr, "hc", fake_hc)
    assert finish(hcs, ["bd-1"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("hcs: cannot tell which herdr tab is focused, from ")
    assert fake_hc.calls == [("get", "bd-1")]


def test_finish_handles_each_bead(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """One get+kill+rm per bead and one line each, in order, with no wait
    before closing."""
    fake_hc = FakeHC({"kill": {}, "rm": {}})
    monkeypatch.setattr(herdr, "hc", fake_hc)
    finish(hcs, ["bd-2", "bd-3"])
    assert capsys.readouterr().out == "bd-2: removed\nbd-3: removed\n"
    assert fake_hc.calls == [("get", "bd-2"), ("kill", "bd-2"), ("rm", "bd-2"),
                             ("get", "bd-3"), ("kill", "bd-3"), ("rm", "bd-3")]


def test_finish_skips_the_focused_tab_unless_forced(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The live herdr tab the user is looking at stays open; --force closes it
    too. Another herdr tab is closed either way."""
    monkeypatch.setattr(herdr, "focused_terminal", lambda _timeout: "t1")
    gets = {"bd-1": {"state": "live", "address": "t1"},
            "bd-2": {"state": "live", "address": "t2"}}
    monkeypatch.setattr(herdr, "hc", lambda command, terminal: gets[terminal] if command == "get" else {})
    finish(hcs, ["bd-1", "bd-2"])
    assert capsys.readouterr().out == ("bd-1: focused (the user is reading it); skipped\n"
                                       "bd-2: removed\n")
    finish(hcs, ["bd-1"], force=True)
    assert capsys.readouterr().out == "bd-1: removed\n"


def test_finish_a_machine_tab_matches_the_views_machine_prefix(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(herdr, "focused_terminal", lambda _timeout: "vm/t3")
    monkeypatch.setattr(herdr, "hc", lambda command, terminal:
                        {"state": "live", "address": "t3"} if command == "get" else {})
    finish(hcs, ["vm/bd-1"])
    assert capsys.readouterr().out == "vm/bd-1: focused (the user is reading it); skipped\n"


# ------------------------------ reports by hc send ---------------------------


def test_launch_adds_nothing_to_the_task(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The task is the bead line alone: the template asks for the REPORT by
    hc send, and hc's envelope names the caller."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.hc.calls[0][-1] == TASK


PRELUDE_LINES = [
    "You are a subagent working with the user in a team: load the skill",
    "team-of-n-agents. Your name below gives your role. Agents on your machine",
    "reach each other by name with `hc send`. Work with your reviewer,",
    "integrator, and orchestrator as appropriate (if present).",
    "",
    "Leave the bead open: the user reviews the work with you before it is",
    "closed. When done, add a `REPORT:` note to the bead, including what you did",
    "not verify; the parent reads it instead of your diff. Then run",
    "`hc send <address> 'REPORT: done — <one line>'`, with the address from the",
    "`<hc>` tag around this message.",
]


def test_every_template_has_the_same_protocol(hcs: ModuleType) -> None:
    """One prelude for every child, written once beside hcs: the bead stays
    open, the report goes on it, and the REPORT line is sent to the parent by
    hc send. hc appends the task (the child's name and bead) after it."""
    prelude = "\n".join(PRELUDE_LINES) + "\n"
    assert (Path(hcs.HERE) / "prelude.md").read_text() == prelude
    for child in (harness.Child(), harness.Child("claude", "opus", "medium", "allium:tend"),
                  harness.Child("eca", "m", "", "plan")):
        assert harness.template_text(child) == (
            f"---\nname: {child.template()}\ndescription: {child.description()}\n"
            f"command: {child.command()}\n---\n{prelude}")


ONE_BEAD = "that does one bead (task = its name, the bead id and title)"


@pytest.mark.parametrize("child, name, command, description", [
    (("claude",), "subagent-claude", "claude --permission-mode auto",
     f"Claude Code subagent {ONE_BEAD}"),
    (("claude", "opus", "medium"), "subagent-claude-opus-medium",
     "claude --permission-mode auto --model opus --effort medium",
     f"Claude Code subagent (model opus, effort medium) {ONE_BEAD}"),
    (("claude", "", "", "allium:tend"), "subagent-claude-agent-allium-tend",
     "claude --permission-mode auto --agent allium:tend",
     f"Claude Code subagent (agent allium:tend) {ONE_BEAD}"),
    (("eca",), "subagent-eca", "eca-herdr-goatbetween --new",
     "ECA chat as a herdr subagent, in a goatbetween (its herdr tab) on a new chat. "
     "Task: its name, '<bead id>: <title>'"),
    (("eca", "inco/glm-5.3-flash:fast", "", "plan"),
     "subagent-eca-inco-glm-5.3-flash-fast-agent-plan",
     "eca-herdr-goatbetween --new --model inco/glm-5.3-flash:fast --agent plan",
     "ECA chat as a herdr subagent, in a goatbetween (its herdr tab) on a new chat "
     "(model inco/glm-5.3-flash:fast, agent plan). Task: its name, '<bead id>: <title>'"),
])
def test_a_childs_template_is_made_of_its_choices(
    hcs: ModuleType, child: tuple[str, ...], name: str, command: str, description: str,
) -> None:
    """No table: the template's name, command and description come from the
    harness and the --model, --effort and --agent given."""
    made = harness.Child(*child)
    assert (made.template(), made.command(), made.description()) == (name, command, description)


def test_a_command_quotes_what_the_shell_would_split(hcs: ModuleType) -> None:
    """hc runs the command line with a shell."""
    assert harness.Child("claude", "my model; rm").command() == \
        "claude --permission-mode auto --model 'my model; rm'"


def templates_dir(home: Path) -> Path:
    return home / ".config" / "herdr-core" / "templates"


def test_write_template_writes_the_file_hc_reads(hcs: ModuleType, tmp_path: Path) -> None:
    """With no templates folder yet: made, and the file holds the text, alone."""
    child = harness.Child("claude", "sonnet")
    herdr.write_template(child.template(), harness.template_text(child))
    assert [p.name for p in templates_dir(tmp_path).iterdir()] == ["subagent-claude-sonnet.md"]
    assert (templates_dir(tmp_path) / "subagent-claude-sonnet.md").read_text() == \
        harness.template_text(child)


@pytest.mark.parametrize("dangling", [False, True])
def test_write_template_replaces_an_old_link_without_writing_through_it(
    hcs: ModuleType, tmp_path: Path, dangling: bool,
) -> None:
    """An older hcs linked its template files into hc's folder: the link is
    replaced by a plain file, and the file it pointed to (an old checkout's
    template) is left as it was; a dangling link is replaced too."""
    old = tmp_path / "old-checkout" / "subagent-claude-opus.md"
    old.parent.mkdir()
    if not dangling:
        old.write_text("old template\n")
    templates_dir(tmp_path).mkdir(parents=True)
    dest = templates_dir(tmp_path) / "subagent-claude-opus.md"
    dest.symlink_to(old)
    child = harness.Child("claude", "opus")
    herdr.write_template(child.template(), harness.template_text(child))
    assert not dest.is_symlink()
    assert dest.read_text() == harness.template_text(child)
    assert old.exists() is not dangling
    if not dangling:
        assert old.read_text() == "old template\n"
    assert sorted(p.name for p in templates_dir(tmp_path).iterdir()) == ["subagent-claude-opus.md"]


def test_write_template_overwrites_a_stale_file(hcs: ModuleType, tmp_path: Path) -> None:
    """An edited prelude reaches hc at the next launch."""
    templates_dir(tmp_path).mkdir(parents=True)
    (templates_dir(tmp_path) / "subagent-claude.md").write_text("stale\n")
    herdr.write_template(harness.Child().template(), harness.template_text(harness.Child()))
    assert (templates_dir(tmp_path) / "subagent-claude.md").read_text() == \
        harness.template_text(harness.Child())


@pytest.mark.usefixtures("launch_env")
def test_launch_leaves_the_old_links_alone_and_writes_its_own_file(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """hcs launch on the host, with hc's folder still holding an older hcs's
    links (subagent.md, subagent-opus.md, ...): the launch writes its own
    template beside them and starts the bead; the old links are not touched."""
    old = tmp_path / "subagent.md"
    old.write_text("old template\n")
    templates_dir(tmp_path).mkdir(parents=True)
    (templates_dir(tmp_path) / "subagent.md").symlink_to(old)
    fake_hc = FakeHC([{"address": "a1", "first_message": {"sent": True}}])
    monkeypatch.setattr(herdr, "hc", fake_hc)
    assert launch(hcs, ["bd-1"], "/tmp/proj", {}) == 0
    dest = templates_dir(tmp_path) / "subagent-claude.md"
    assert not dest.is_symlink() and dest.read_text() == harness.template_text(harness.Child())
    assert (templates_dir(tmp_path) / "subagent.md").is_symlink()
    assert old.read_text() == "old template\n"
    assert fake_hc.calls == [RUN_CALL]


@pytest.mark.usefixtures("launch_env")
def test_launch_on_a_machine_pushes_the_generated_template(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """--on writes the generated text with hc file write, and leaves the
    host's templates folder alone."""
    run = FakeRunHc()
    monkeypatch.setattr(herdr, "run_hc", run)
    monkeypatch.setattr(herdr, "hc", FakeHC([{"address": "vm/t3", "first_message": {"sent": True}}]))
    child = harness.Child("claude", "sonnet")
    assert launch(hcs, ["bd-1"], "/tmp/proj", {"model": "sonnet"}, "vm") == 0
    [(args, stdin)] = [call for call in run.calls if call[0][:3] == ["hc", "file", "write"]]
    assert args[-2:] == [".config/herdr-core/templates/subagent-claude-sonnet.md", "--json"]
    assert stdin == harness.template_text(child)
    assert not templates_dir(tmp_path).exists()


# ------------------------- checking the choices first -------------------------


def test_claude_agents_lists_the_names_hc_exec_prints(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The listing runs on the children's machine (hc exec --on), with the
    project as $1; quotes around a name: are dropped."""
    fake_hc = FakeHC([{"code": 0, "stdout": b64("reviewer\n'quoted'\nallium:tend\n")}])
    monkeypatch.setattr(herdr, "hc", fake_hc)
    assert harness.claude_agents("/w", "vm") == ["allium:tend", "quoted", "reviewer"]
    [call] = fake_hc.calls
    assert call[:4] == ("exec", "--on", "vm", "sh") and call[-2:] == ("sh", "/w")


def test_claude_agents_sh_finds_home_project_and_plugin_agents(
    hcs: ModuleType, tmp_path: Path,
) -> None:
    """The real listing script, by sh, on a fake home and project."""
    home, project = tmp_path / "home", tmp_path / "proj"
    for folder, name, text in [
        (home / ".claude" / "agents", "a.md", "---\nname: reviewer\nmodel: opus\n---\nname: no\n"),
        (project / ".claude" / "agents", "b.md", "---\nname: tester\n---\n"),
        (home / ".claude" / "plugins" / "cache" / "mkt" / "allium" / "3.17.0" / "agents",
         "tend.md", "---\nname: tend\n---\n"),
    ]:
        folder.mkdir(parents=True)
        (folder / name).write_text(text)
    out = subprocess.run(["sh", "-c", harness.CLAUDE_AGENTS_SH, "sh", str(project)],
                         env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
                         capture_output=True, text=True, check=True)
    assert sorted(out.stdout.split()) == ["allium:tend", "reviewer", "tester"]


def test_claude_agents_sh_with_no_agents_prints_nothing(hcs: ModuleType, tmp_path: Path) -> None:
    out = subprocess.run(["sh", "-c", harness.CLAUDE_AGENTS_SH, "sh", str(tmp_path)],
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
                         capture_output=True, text=True, check=True)
    assert out.stdout == ""


@pytest.mark.parametrize("child, on, why", [
    (("claude", "anything-at-all", "high"), None, None),  # Claude's model is not checked
    (("claude", "", "", "reviewer"), None, None),
    (("claude", "", "", "nope"), None, "no Claude Code agent nope; there are: allium:tend, reviewer"),
    (("claude", "", "", "nope"), "vm",
     "no Claude Code agent nope on vm; there are: allium:tend, reviewer"),
    (("eca",), "vm", "no ECA children on a machine: use --harness claude"),
    (("eca", "", "high"), None, "no --effort with --harness eca: ECA's variants differ per model"),
    (("eca", "m2", "", "plan"), None, None),
    (("eca", "m9"), None, "no ECA model m9; ECA's session for /w has: m1, m2"),
    (("eca", "", "", "email"), None, "no ECA agent email; ECA's session for /w has: code, plan"),
])
def test_check_checks_the_agent_and_ecas_model(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, child: tuple[str, ...],
    on: str | None, why: str | None,
) -> None:
    monkeypatch.setattr(harness, "claude_agents", lambda cwd, on_: ["allium:tend", "reviewer"])
    monkeypatch.setattr(harness, "eca_choices", lambda cwd, emacs_: Choices(
        models=["m1", "m2"], agents=["code", "plan"], model="m1", agent="code"))
    assert refusal(harness.Child(*child), "/w", on) == why


def refusal(child: harness.Child, cwd: str, on: str | None) -> str | None:
    """What harness.check says against `child`, or None when it passes."""
    try:
        harness.check(child, cwd, on, emacs())
    except HarnessError as err:
        return str(err)
    return None


MANY = [f"m{i:02d}" for i in range(20)] + ["inco/glm-5.3-flash", "openrouter/z-ai/GLM-5.3"]


@pytest.mark.parametrize("value, known, shown", [
    ("x", ["code", "plan"], "code, plan"),
    ("x", [], "none"),
    ("glm", MANY, "inco/glm-5.3-flash, openrouter/z-ai/GLM-5.3 (closest of 22)"),
    ("m2x", MANY, "m00, m01, m02, m03, m04 (closest of 22)"),
])
def test_close_to_shows_a_short_list_whole_else_the_closest(
    hcs: ModuleType, value: str, known: list[str], shown: str,
) -> None:
    """The same rule as the Emacs side's: hundreds of ECA models are not all
    printed for one typo."""
    assert harness.close_to(value, known) == shown


def test_close_to_takes_at_most_ten_holding_it(hcs: ModuleType) -> None:
    assert harness.close_to("m", MANY) == ", ".join(MANY[:10]) + " (closest of 22)"
    assert harness.close_to("n19", MANY).startswith("m19")


@pytest.mark.parametrize("a, b, distance", [("", "abc", 3), ("kitten", "sitting", 3),
                                            ("same", "same", 0)])
def test_edit_distance(hcs: ModuleType, a: str, b: str, distance: int) -> None:
    assert harness.edit_distance(a, b) == distance


def test_refusal_of_an_eca_model_shows_only_the_closest(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(harness, "eca_choices",
                        lambda cwd, emacs_: Choices(models=MANY, agents=["code"]))
    assert refusal(harness.Child("eca", "glm-5.3-flah"), "/w", None) == (
        "no ECA model glm-5.3-flah; ECA's session for /w has: "
        f"{harness.close_to('glm-5.3-flah', MANY)}")
    why = refusal(harness.Child("eca", "glm"), "/w", None)
    assert why is not None and "m19" not in why


def test_refusal_asks_nothing_when_nothing_is_to_check(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plain launch starts as fast as before: no hc exec, no emacsclient."""
    def boom(*_args: Any) -> None:
        raise AssertionError("asked")

    monkeypatch.setattr(harness, "claude_agents", boom)
    monkeypatch.setattr(harness, "eca_choices", boom)
    assert refusal(harness.Child("claude", "opus", "low"), "/w", None) is None
    assert refusal(harness.Child("eca"), "/w", None) is None


def test_a_bead_whose_ecas_lists_cannot_be_had_is_refused(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """harness.check lets Emacs's error go; the launch refuses the bead, saying it."""
    def no_session(cwd: str, emacs_: Any) -> Choices:
        raise ChatError("No ECA session holds /w")

    monkeypatch.setattr(harness, "eca_choices", no_session)
    run = run_launch(hcs, monkeypatch, capsys, given={"harness": "eca", "model": "m1"},
                     replies=[])
    assert run.out == ("bd-1: refused: cannot ask ECA which models and agents it has: "
                       "No ECA session holds /w\n")
    assert run.returned == 1


def test_a_bead_whose_emacsclient_is_missing_is_refused_saying_so(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """plumbum's own CommandNotFound for emacsclient, in hcs's words."""
    with local.env(PATH=str(tmp_path)):
        run = run_launch(hcs, monkeypatch, capsys, given={"harness": "eca", "model": "m1"},
                         replies=[])
    assert run.out == ("bd-1: refused: cannot ask ECA which models and agents it has: "
                       "emacsclient not found on PATH\n")
    assert run.returned == 1


def test_eca_choices_asks_emacs(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, fake_emacsclient: FakeEmacsclient,
) -> None:
    """One emacsclient call, the cwd an Elisp string; Emacs answers base64 JSON."""
    fake_emacsclient.answer_json("goatbetween-choices", {
        "models": ["m1"], "agents": ["plan"], "model": "m1", "agent": None})
    assert harness.eca_choices('/w/"x"', emacs(fake_emacsclient.path)) == Choices(models=["m1"], agents=["plan"], model="m1",
                                                    agent=None)
    assert fake_emacsclient.calls() == [["-e",
                                         '(gm/bagatelle-goatbetween-choices "/w/\\"x\\"")']]


def test_eca_choices_passes_on_emacsclients_error(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, fake_emacsclient: FakeEmacsclient,
) -> None:
    fake_emacsclient.unreachable("goatbetween-choices")
    with pytest.raises(EmacsError, match="can't find socket"):
        harness.eca_choices("/w", emacs(fake_emacsclient.path))


@pytest.mark.usefixtures("launch_env")
def test_a_refused_launch_starts_nothing_and_exits_1(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    started: list[Any] = []
    monkeypatch.setattr(harness, "claude_agents", lambda cwd, on: [])
    monkeypatch.setattr(herdr, "write_template", lambda *args: started.append(args))
    monkeypatch.setattr(herdr, "space", lambda *args: started.append(args))
    monkeypatch.setattr(hcs, "start", lambda *args: started.append(args))
    assert hcs.main(["hcs", "launch", "--agent", "nope", "b1"]) == 1
    assert started == []
    assert capsys.readouterr().out == "b1: refused: no Claude Code agent nope; there are: none\n"


def test_launch_without_address_fails_before_any_tab(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """No HC_TERMINAL_ID: nothing could collect a report, so launch starts
    nothing and exits 1."""
    started = []
    monkeypatch.setattr(herdr, "hc", lambda *args: started.append(args))
    monkeypatch.setattr(herdr, "write_template", lambda *args: started.append(args))
    assert hcs.main(["hcs", "launch", "b1"]) == 1
    assert started == []
    assert "no HC_TERMINAL_ID" in capsys.readouterr().out


def run_eca_launch(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                   capsys: pytest.CaptureFixture[str], replies: Iterable[dict[str, Any]],
                   on: str | None = None, missing: str | None = None) -> Launched:
    return run_launch(hcs, monkeypatch, capsys, harness_name="eca", replies=replies, on=on,
                      missing=missing)


def test_launch_eca_gives_the_task_to_hc_run_in_one_step(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """subagent-eca's body is the protocol: hc run carries the task, and hc
    holds it until the goatbetween has its chat. Nothing is sent after it."""
    run = run_eca_launch(hcs, monkeypatch, capsys,
                         [{"address": "t5", "first_message": {"sent": True}}])
    assert run.hc.calls == [("run", "--bg", "--name", "bd-1", "--cwd", "/tmp/proj",
                             "--label", "herdr.space=s1", "--label", "herdr.tab=tab-bd-1",
                             "subagent-eca", TASK)]
    assert run.written == ["subagent-eca"]
    assert run.out == "bd-1: started t5 as eca\n"


@pytest.mark.parametrize("reason", [
    "it exited before it was ready",
    "it never reported its status, so it may be showing a dialog; check its screen",
])
def test_launch_eca_says_when_hc_did_not_send_the_task(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    reason: str,
) -> None:
    """hc run exits 0 even then: only first_message.sent tells."""
    run = run_eca_launch(hcs, monkeypatch, capsys,
                         [{"address": "t5", "first_message": {"sent": False, "reason": reason}}])
    assert [call[0] for call in run.hc.calls] == ["run"]
    assert f"task NOT sent ({reason})" in run.out


def test_launch_eca_whose_goatbetween_is_missing_says_how_to_install_it(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The herdr tab's shell can't find the goatbetween: hc says the task was not
    sent, and hcs adds why and how to fix it."""
    run = run_eca_launch(hcs, monkeypatch, capsys,
                         [{"address": "t5", "first_message": {
                             "sent": False, "reason": "it exited before it was ready"}}],
                         missing="yes")
    assert run.returned == 1
    hint = run.out.splitlines()[-1]
    assert hint.startswith("eca-herdr-goatbetween is not on the hc core's PATH, so no herdr "
                           "tab can start it: install it (uv tool install")
    assert "#subdirectory=goatbetween" in hint


def test_a_launch_that_sent_every_task_never_looks_for_the_goatbetween(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = run_eca_launch(hcs, monkeypatch, capsys,
                         [{"address": "t5", "first_message": {"sent": True}}],
                         missing="never printed")
    assert "never printed" not in run.out


@pytest.mark.parametrize("reply, found", [
    ({"code": 0, "stdout": "L2Jpbi9scwo="}, True),
    ({"code": 1, "stdout": ""}, False),
])
def test_goatbetween_on_path_asks_the_core_with_hc_exec(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any], found: bool,
) -> None:
    """hc exec runs `which` with the core's PATH, the one the template's
    command gets."""
    fake_hc = FakeHC([reply])
    monkeypatch.setattr(herdr, "hc", fake_hc)
    assert harness.goatbetween_on_path() is found
    assert fake_hc.calls == [("exec", "which", "eca-herdr-goatbetween")]


def test_a_launch_that_cannot_tell_where_the_goatbetween_is_says_why(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """hc exec failing is no hint: it is said on stderr, and the launch
    exits 2 after the started line."""
    def no_core() -> bool:
        raise HcFailed("exec", "usage", "no core")

    run = run_launch(hcs, monkeypatch, capsys, harness_name="eca", on_path=no_core,
                     replies=[{"address": "t5", "first_message": {"sent": False, "reason": "x"}}])
    assert run.returned == 2
    assert run.out.splitlines()[0] == "bd-1: started t5 as eca"
    assert run.err == "hcs: hc exec failed: no core\n"


def test_launch_eca_refuses_a_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A goatbetween needs the host's Emacs: nothing is started or pushed."""
    run = run_eca_launch(hcs, monkeypatch, capsys, [], on="vm")
    assert run.hc.calls == [] and run.pushed == []
    assert "no ECA children on a machine" in run.out


SENT = {"address": "t5", "first_message": {"sent": True}}
FAILED = {"error": {"kind": "unknown", "message": "no"}}
UNSENT = {"address": "t5", "first_message": {"sent": False, "reason": "gone"}}


@pytest.mark.parametrize("replies, outcomes, code", [
    ([SENT, SENT], ["b1: started t5 as claude", "b2: started t5 as claude"], 0),
    ([FAILED, SENT], ["b2: started t5 as claude", "b1: launch failed: no"], 1),
    ([SENT, UNSENT], ["b1: started t5 as claude", "b2: started t5 as claude",
                      "b2: task NOT sent (gone); check `hc read b2` before resending"], 1),
    # hc run printing what hcs can't read fails its bead alone too.
    ([{"no": "address"}, SENT],
     ["b2: started t5 as claude",
      "b1: launch failed: hc run printed an unexpected answer: {'no': 'address'}"], 1),
])
def test_launch_exits_1_when_a_bead_did_not_get_its_task(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    replies: list[dict[str, Any]], outcomes: list[str], code: int,
) -> None:
    """The other beads are still launched and claimed; the started lines
    come as they start, what failed after them."""
    run = run_launch(hcs, monkeypatch, capsys, beads=("b1", "b2"), replies=replies)
    assert run.out.splitlines() == outcomes
    assert run.returned == code


def test_launch_eca_on_a_machine_exits_1(hcs: ModuleType) -> None:
    assert hcs.main(["hcs", "launch", "--on", "vm", "--harness", "eca", "b1"]) == 1


# ------------------- a bead's Model: line, and its claim -------------------


def as_bead(shown: Mapping[str, str], bead: str = "b1") -> bd.Bead | None:
    """The bead bd show gives with the fields `shown`; None for none."""
    return bd.Bead.model_validate({"id": bead, **shown}) if shown else None


def model(line: str, field: str = "description") -> dict[str, str]:
    """What bd show gives for a bead with `line` in its `field`."""
    return {"title": "a title", field: f"Some words.\n{line}\nMore words.\n"}


@pytest.mark.parametrize("shown, options", [
    ({}, {}),
    (model("No line here."), {}),
    (model("Model: --model opus --effort medium"), {"model": "opus", "effort": "medium"}),
    (model("- **Model:** --harness eca --agent plan"), {"harness": "eca", "agent": "plan"}),
    # Prose that quotes a Model: line mid-line, or after a quote mark, is no line.
    (model('a line such as \'Model: --model opus\', or "Model: Opus. x" read'), {}),
    (model('"Model: Opus. <prose>": a model name'), {}),
    # The same line twice is one line.
    (model("Model: --model opus\nMore.\nModel: --model opus"), {"model": "opus"}),
])
def test_bead_options_reads_the_model_line(
    hcs: ModuleType, shown: dict[str, str], options: dict[str, str],
) -> None:
    assert hcs.bead_options(as_bead(shown)) == options


@pytest.mark.parametrize("line, why", [
    ("Model: Opus. hc uninstall, then delete", "it does not start with an option"),
    ("Model: Fable (mostly writing).", "it does not start with an option"),
    ("Model:", "it does not start with an option"),
    ("Model: --effort huge",
     "Argument of effort expected to be {low, medium, high, xhigh, max}, not 'huge')"),
    ("Model: --harness pi", "Argument of harness expected to be {claude, eca}, not 'pi')"),
    ("Model: --model opus, with Guillaume",
     "Expected at most 0 positional arguments, got ['with', 'Guillaume']"),
    ("Model: --bogus x", "Unknown switch --bogus"),
    ("Model: --model", "Switch --model requires an argument"),
    ("Model: --model 'opus", "No closing quotation"),
    ("Model: --help", "--help, --help-all, -v, --version and --completions are no child options"),
])
def test_a_model_line_that_is_not_options_alone_is_refused_quoting_it(
    hcs: ModuleType, line: str, why: str,
) -> None:
    """Never a guess, never the default: the message quotes the line, says
    what is wrong and names the options a Model: line takes."""
    with pytest.raises(ModelLineError) as err:
        hcs.bead_options(as_bead(model(line)))
    message = hcs.describe(err.value)
    assert message.startswith(f"its line '{line}' is not hcs options (")
    assert why in message
    assert ("a Model: line holds only hcs launch's options: --harness claude|eca, --model M, "
            "--effort low|medium|high|xhigh|max, --agent A") in message


def test_model_lines_that_differ_are_refused(hcs: ModuleType) -> None:
    with pytest.raises(ModelLineError) as err:
        hcs.bead_options(as_bead(model("Model: --model opus\nWords.\n"
                                       "Model: --model sonnet --effort low")))
    assert hcs.describe(err.value) == ("its Model: lines differ: 'Model: --model opus'; "
                                       "'Model: --model sonnet --effort low'")


@pytest.mark.parametrize("field", ["design", "notes", "comments"])
def test_the_model_line_is_read_from_the_description_only(hcs: ModuleType, field: str) -> None:
    """dotfiles-uzn: prose in the design, notes or comments that starts with
    'Model:', as agents write about hcs itself, neither refuses the bead nor
    gives its options. bd show --json gives comments as a list."""
    prose: Any = "Model: line refusals use plumbum's wording.\nModel: --model sonnet\n"
    shown = {"id": "b1", "description": "Model: --model opus\nWords.",
             field: [{"text": prose}] if field == "comments" else prose}
    assert hcs.bead_options(bd.Bead.model_validate(shown)) == {"model": "opus"}
    assert hcs.bead_options(bd.Bead.model_validate({**shown, "description": "No line."})) == {}


def test_each_option_comes_from_the_command_line_else_the_model_line_else_the_default(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """One launch, three beads, three children: --effort low from the command
    line applies to each, and replaces only the line's --effort."""
    monkeypatch.setattr(harness, "claude_agents", lambda cwd, on: ["reviewer"])
    run = run_launch(hcs, monkeypatch, capsys, given={"effort": "low"},
                     beads=("b1", "b2", "b3"), replies=[SENT] * 3, shown={
                         "b1": model("Model: --model opus --effort medium"),
                         "b2": {"title": "no line"},
                         "b3": model("Model: --model sonnet --agent reviewer")})
    assert run.out.splitlines() == ["b1: started t5 as claude --model opus --effort low",
                                    "b2: started t5 as claude --effort low",
                                    "b3: started t5 as claude --model sonnet --effort low "
                                    "--agent reviewer"]
    assert run.written == ["subagent-claude-opus-low", "subagent-claude-low",
                           "subagent-claude-sonnet-low-agent-reviewer"]
    assert [call[-2:] for call in run.hc.calls] == [
        ("subagent-claude-opus-low", "Your name: b1\nBead: b1: a title"),
        ("subagent-claude-low", "Your name: b2\nBead: b2: no line"),
        ("subagent-claude-sonnet-low-agent-reviewer", "Your name: b3\nBead: b3: a title")]
    assert run.returned == 0


def test_the_command_line_harness_wins_over_the_line(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """--harness claude given is not the default: it replaces the line's eca."""
    run = run_launch(hcs, monkeypatch, capsys, given={"harness": "claude"}, replies=[SENT],
                     shown={"bd-1": model("Model: --harness eca --model m1")})
    assert run.out == "bd-1: started t5 as claude --model m1\n"


def test_the_merged_choices_are_checked_like_the_command_lines(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The line's --harness eca with the command line's --effort: refused, as
    `hcs launch --harness eca --effort low` is; the other bead starts, and
    the launch exits 1."""
    run = run_launch(hcs, monkeypatch, capsys, given={"effort": "low"}, beads=("b1", "b2"),
                     replies=[SENT], shown={"b1": model("Model: --harness eca")})
    assert run.out.splitlines() == [
        "b2: started t5 as claude --effort low",
        "b1: refused: no --effort with --harness eca: ECA's variants differ per model"]
    assert run.written == ["subagent-claude-low"]
    assert run.claimed == [("/tmp/proj", "b2")]
    assert run.returned == 1


def test_a_bad_model_line_refuses_only_its_bead(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Even with options on the command line: the line is wrong, and the
    lead should know before a child starts on it."""
    run = run_launch(hcs, monkeypatch, capsys, given={"model": "opus"}, beads=("b1", "b2"),
                     replies=[SENT], shown={"b1": model("Model: Opus. More prose.")})
    lines = run.out.splitlines()
    assert lines[0] == "b2: started t5 as claude --model opus"
    assert lines[1].startswith("b1: refused: its line 'Model: Opus. More prose.' is not hcs "
                               "options (it does not start with an option); a Model: line")
    assert len(lines) == 2
    assert [call[2:4] for call in run.hc.calls] == [("--name", "b2")]
    assert run.claimed == [("/tmp/proj", "b2")]
    assert run.returned == 1


def test_a_launch_whose_every_bead_is_refused_starts_and_writes_nothing(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = run_launch(hcs, monkeypatch, capsys, replies=[],
                     shown={"bd-1": model("Model: Sonnet.")})
    assert run.out.startswith("bd-1: refused: its line 'Model: Sonnet.'")
    assert (run.hc.calls, run.written, run.spaces_asked, run.claimed) == ([], [], [], [])
    assert run.returned == 1


def test_each_child_is_checked_once_and_before_any_tab_starts(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Two beads with the same agent ask for the agents once; the bead whose
    agent is not there is refused, though it comes after one that started."""
    asked: list[str] = []

    def agents(cwd: str, on: str | None) -> list[str]:
        asked.append(cwd)
        return ["reviewer"]

    monkeypatch.setattr(harness, "claude_agents", agents)
    run = run_launch(hcs, monkeypatch, capsys, beads=("b1", "b2", "b3"), replies=[SENT] * 2,
                     shown={"b1": model("Model: --agent reviewer"),
                            "b2": model("Model: --agent reviewer"),
                            "b3": model("Model: --agent nope")})
    assert asked == ["/tmp/proj", "/tmp/proj"]  # reviewer once, nope once
    assert run.out.splitlines()[-1] == "b3: refused: no Claude Code agent nope; there are: reviewer"
    assert [call[3] for call in run.hc.calls] == ["b1", "b2"]


@pytest.mark.usefixtures("launch_env")
def test_a_started_bead_is_claimed_after_its_tab_started(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    order: list[str] = []

    def hc(*args: str) -> dict[str, Any]:
        order.append(args[0])
        return SENT

    monkeypatch.setattr(herdr, "hc", hc)
    monkeypatch.setattr(bd, "claim", lambda cwd, bead, timeout: order.append(f"claim {bead}"))
    monkeypatch.setattr(herdr, "write_template", lambda name, text: None)
    assert launch(hcs, ["bd-1"], "/tmp/proj", {}) == 0
    assert order == ["run", "claim bd-1"]


def test_a_failed_launch_claims_nothing(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"error": {"kind": "unknown", "message": "herdr says no"}}])
    assert run.out == "bd-1: launch failed: herdr says no\n"
    assert run.claimed == []


def test_a_bead_started_without_its_task_is_still_claimed(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Its child runs, and the lead resends the task to it."""
    run = run_launch(hcs, monkeypatch, capsys,
                     replies=[{"address": "a1", "first_message": {"sent": False, "reason": "x"}}])
    assert run.claimed == [("/tmp/proj", "bd-1")]


def test_a_failed_claim_is_said_after_the_started_line_and_the_child_runs_on(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The other beads go on; the launch exits 1."""
    run = run_launch(hcs, monkeypatch, capsys, replies=[SENT, SENT], beads=("bd-1", "bd-2"),
                     claim_fails="Error: issue is claimed by someone-else")
    assert run.out == ("bd-1: started t5 as claude\nbd-2: started t5 as claude\n"
                       "bd-1: bead NOT claimed: Error: issue is claimed by someone-else\n"
                       "bd-2: bead NOT claimed: Error: issue is claimed by someone-else\n")
    assert [call[0] for call in run.hc.calls] == ["run", "run"]  # nothing killed
    assert run.returned == 1


def test_claim_runs_bd_update_claim_in_the_childrens_cwd(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], str]] = []

    def run_bd(args: list[str], cwd: str, timeout: float | None = None) -> tuple[int, str, str]:
        calls.append((["bd", *args], cwd))
        return 0, "", ""

    monkeypatch.setattr(bd, "run_bd", run_bd)
    assert bd.claim("/w", "b1", 60) is None  # type: ignore[func-returns-value]
    assert calls == [(["bd", "update", "b1", "--claim"], "/w")]


@pytest.mark.parametrize("reply, why", [
    ((1, "", "\nError: no issue b1\nHint: x\n"), "Error: no issue b1"),
    # bd's first-run notice comes before the error.
    ((1, "", "Thanks for using bd! Quick heads-up:\n   metrics\n\n"
             "Error: no beads database found\nHint: run 'bd where'\n"),
     "Error: no beads database found"),
    ((1, "", "panic: x\nsomething broke\n"), "something broke"),
    ((3, "", ""), "bd exited 3"),
    # bd show --json: why on stderr, then a hint; the error again on stdout, as JSON.
    ((1, '{\n  "error": "no issues found"\n}\n',
      "Issue b1 not found\nHint: this ID may have never existed\n"),
     "Issue b1 not found"),
])
def test_claim_says_why_it_failed_in_one_line(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, reply: tuple[int, str, str], why: str,
) -> None:
    monkeypatch.setattr(bd, "run_bd", lambda *_a, **_k: reply)
    with pytest.raises(BdError) as err:
        bd.claim("/w", "b1", 60)
    assert str(err.value) == why


def test_claim_without_bd_says_so(hcs: ModuleType, tmp_path: Path) -> None:
    """No bd on PATH: plumbum's own CommandNotFound, said in hcs's words."""
    with local.env(PATH=str(tmp_path)), pytest.raises(CommandNotFound) as err:
        bd.claim(str(tmp_path), "b1", 60)
    assert hcs.describe(err.value) == "bd not found on PATH"


def test_a_cwd_this_host_does_not_have_refuses_the_bead_in_words(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """The real bd.read_bead, in a --cwd that is not there: no traceback."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    missing = str(tmp_path / "nowhere")
    assert launch(hcs, ["zz-1"], missing, {}) == 1
    assert capsys.readouterr().out == \
        f"zz-1: refused: cannot read its bead: No such file or directory: {missing}\n"


def test_read_bead_gives_bd_shows_bead_or_raises(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bd, "run_bd", lambda *_a, **_k: (
        0, '[{"id": "b1", "title": "T", "description": "Model: --model opus", "notes": "x"}]',
        ""))
    assert bd.read_bead("/w", "b1") == bd.Bead(id="b1", title="T",
                                               description="Model: --model opus")

    monkeypatch.setattr(bd, "run_bd", lambda *_a, **_k: (1, "", "Error: no issue b1\nHint: x"))
    with pytest.raises(BdError, match="^Error: no issue b1$"):
        bd.read_bead("/w", "b1")

    monkeypatch.setattr(bd, "run_bd", lambda *_a, **_k: (0, '[{"title": "no id"}]', ""))
    with pytest.raises(BdError, match="bd show printed no bead"):
        bd.read_bead("/w", "b1")


def test_a_bead_bd_cannot_show_is_refused_and_the_others_start(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Without the bead, hcs can't know its Model: line: no guess."""
    def show(cwd: str, bead: str) -> bd.Bead:
        if bead == "b1":
            raise BdError("show", "Error: no issue b1")
        return bd.Bead(id=bead)

    run = run_launch(hcs, monkeypatch, capsys, beads=("b1", "b2"), replies=[SENT], read=show)
    assert run.out == ("b2: started t5 as claude\n"
                       "b1: refused: cannot read its bead: Error: no issue b1\n")
    assert run.claimed == [("/tmp/proj", "b2")]
    assert run.returned == 1


def test_task_text_is_the_name_then_the_id_and_title(hcs: ModuleType) -> None:
    assert hcs.task_text("b1", "b1", bd.Bead(id="b1", title="Do it")) == \
        "Your name: b1\nBead: b1: Do it"
    assert hcs.task_text("b1-reviewer", "b1", None) == "Your name: b1-reviewer\nBead: b1"
    assert hcs.task_text("b1-reviewer", "b1", bd.Bead(id="b1")) == \
        "Your name: b1-reviewer\nBead: b1"
    assert hcs.task_text("integrator", None, None) == "Your name: integrator\nBead: none"


def test_launch_help_says_the_order_of_precedence(
    hcs: ModuleType, capsys: pytest.CaptureFixture[str],
) -> None:
    assert hcs.main(["hcs", "launch", "--help"]) == 0
    out = " ".join(capsys.readouterr().out.split())
    assert ("is for every bead named; else it comes from the Model: line in the bead's "
            "description") in out
    assert "else from the default" in out


# ------------------------------- a team: --name -------------------------------


def test_main_launch_passes_the_name(hcs: ModuleType, launches: list[LaunchCall]) -> None:
    assert hcs.main(["hcs", "launch", "--name", "b1-reviewer", "b1"]) == 0
    assert hcs.main(["hcs", "launch", "--name", "integrator"]) == 0
    assert hcs.main(["hcs", "launch", "--name", "b1-reviewer", "b1", "b1"]) == 0
    assert [(call.beads, call.name) for call in launches] == [
        (["b1"], "b1-reviewer"), ([], "integrator"), (["b1"], "b1-reviewer")]


@pytest.mark.parametrize("argv", [["--name", "x", "b1", "b2"], []],
                         ids=["name-with-two-beads", "no-bead-no-name"])
def test_main_launch_refuses_two_beads_with_a_name_or_none_without(
    hcs: ModuleType, argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    assert hcs.main(["hcs", "launch", *argv]) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("hcs launch: error: ")


@pytest.mark.usefixtures("launch_env")
def test_a_reviewer_is_named_tabbed_and_tasked_as_itself_and_claims_nothing(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """--name gives the herdr tab its name and Herdr tab; the bead's Model:
    line and title still count; the author's bead is not claimed."""
    run = Launched(FakeHC([SENT]))
    monkeypatch.setattr(herdr, "hc", run.hc)
    monkeypatch.setattr(bd, "read_bead", lambda cwd, bead: bd.Bead(
        id=bead, title="Fix it", description="Model: --model sonnet"))
    monkeypatch.setattr(bd, "claim", lambda cwd, bead, timeout: run.claimed.append((cwd, bead)))
    monkeypatch.setattr(herdr, "write_template", lambda name, text: run.written.append(name))
    assert launch(hcs, ["b1"], "/tmp/proj", {}, None, "b1-reviewer") == 0
    assert run.hc.calls == [("run", "--bg", "--name", "b1-reviewer", "--cwd", "/tmp/proj",
                             "--label", "herdr.space=s1", "--label", "herdr.tab=tab-b1-reviewer",
                             "subagent-claude-sonnet", "Your name: b1-reviewer\nBead: b1: Fix it")]
    assert run.claimed == []
    assert capsys.readouterr().out == "b1-reviewer: started t5 as claude --model sonnet\n"


@pytest.mark.usefixtures("launch_env")
def test_the_integrator_has_no_bead_to_read_or_claim(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = Launched(FakeHC([SENT]))
    monkeypatch.setattr(herdr, "hc", run.hc)
    monkeypatch.setattr(bd, "read_bead", lambda cwd, bead: pytest.fail("no bead to read"))
    monkeypatch.setattr(bd, "claim", lambda cwd, bead, timeout: pytest.fail("no bead to claim"))
    monkeypatch.setattr(herdr, "push_template", lambda name, text, on: run.pushed.append((name, on)))
    assert launch(hcs, [], "/w", {"model": "opus"}, "vm", "integrator") == 0
    assert run.hc.calls == [("run", "--bg", "--on", "vm", "--name", "integrator", "--cwd", "/w",
                             "--label", "herdr.space=s1", "--label", "herdr.tab=tab-integrator",
                             "subagent-claude-opus", "Your name: integrator\nBead: none")]
    assert run.pushed == [("subagent-claude-opus", "vm")]
    assert capsys.readouterr().out == "integrator: started t5 as claude --model opus\n"


def test_finish_skips_a_missing_reviewer_without_a_line(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A bead's reviewer is closed like its author when there is one; when
    hc can't find it, nothing is said. A missing author still says so."""
    gone = {"error": {"kind": "not_found", "message": "no such terminal"}}
    fake_hc = FakeHC({"get": gone})
    monkeypatch.setattr(herdr, "hc", fake_hc)
    finish(hcs, ["b1", "b1-reviewer"], optional={"b1-reviewer"})
    assert capsys.readouterr().out == "b1: already closed\n"
    live = FakeHC({"get": {"state": "finished", "address": "t4"}})
    monkeypatch.setattr(herdr, "hc", live)
    finish(hcs, ["b1-reviewer"], optional={"b1-reviewer"})
    assert capsys.readouterr().out == "b1-reviewer: removed\n"
    assert live.calls == [("get", "b1-reviewer"), ("rm", "b1-reviewer")]
