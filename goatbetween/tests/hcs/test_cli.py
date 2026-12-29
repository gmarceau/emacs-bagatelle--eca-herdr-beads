"""CLI tests for the extensionless hcs script (bead sk-gyv.8, findings T5+T6).

Scope: ``main``/argparse dispatch plus the ``launch`` and ``finish``
branches. The ``hcs`` fixture loads a fresh module per test and the autouse
fixture points HOME at tmp_path. Tests never spawn the real ``hc`` binary:
they monkeypatch module attributes (hcs.hc, hcs.write_template, hcs.space)
with recording stubs. hc error JSON always has the shape
``{'error': {'kind': ..., 'message': ...}}``; argparse errors exit with code 2.
"""

import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from tests.support import HCS as HCS_PATH


class FakeHC:
    """Stand-in for the module's ``hc``: the real binary is never run.

    Build with either a sequence of JSON replies, popped once per call in
    order, or a mapping from the first arg (hc's command, e.g. ``'kill'``) to
    that command's JSON reply; commands absent from a mapping reply ``{}``.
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
        return self._by_cmd.get(args[0], {})


@dataclass
class Launched:
    """What run_launch saw: see its docstring."""

    hc: FakeHC
    written: list[str] = field(default_factory=list)
    pushed: list[tuple[str, str]] = field(default_factory=list)
    spaces_asked: list[tuple[str, str | None]] = field(default_factory=list)
    returned: bool | None = None
    out: str = ""
    err: str = ""


def run_launch(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
               capsys: pytest.CaptureFixture[str], *, agent: str,
               replies: Iterable[dict[str, Any]], beads: Iterable[str] = ("bd-1",),
               cwd: str = "/tmp/proj", space: str = "s1", on: str | None = None,
               missing: str | None = None) -> Launched:
    """Run hcs.launch from caller t9 ($HC_TERMINAL_ID) with every hc
    touchpoint stubbed.

    Returns hc's recorded calls, the agents passed to write_template, the
    (agent, machine) pairs passed to push_template, the (cwd, on) pairs space()
    was asked for, what launch printed and what it returned. space is the
    Herdr space id space() returns; on is launch's machine; missing is what
    missing_goatbetween() answers (None: the goatbetween is on the core's PATH).
    """
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    run = Launched(FakeHC(replies))
    monkeypatch.setattr(hcs, "hc", run.hc)
    monkeypatch.setattr(hcs, "write_template", run.written.append)
    monkeypatch.setattr(hcs, "push_template", lambda name, on_: run.pushed.append((name, on_)))
    monkeypatch.setattr(hcs, "missing_goatbetween", lambda: missing)

    def ask_space(cwd_: str, on_: str | None) -> str:
        run.spaces_asked.append((cwd_, on_))
        return space

    monkeypatch.setattr(hcs, "space", ask_space)
    run.returned = hcs.launch(list(beads), cwd, agent, on)
    run.out, run.err = capsys.readouterr()
    return run


# ------------------------------ main / argparse ------------------------------


def test_help_exits_zero(hcs: ModuleType, capsys: pytest.CaptureFixture[str]) -> None:
    """``-h`` prints help built from the docstring and exits 0."""
    with pytest.raises(SystemExit) as exc:
        hcs.main(["hcs", "-h"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: hcs")
    assert out.rstrip().endswith("Agent? Run: hcs --skill")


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
    ["launch", "--agent", "bogus", "b1"],  # unknown agent
    ["launch", "--agent", "opencode", "b1"],  # opencode children are gone
    ["wait", "b1"],  # hc wait --children replaces it
    ["hold", "b1"],  # gone: the agent just does not close a tab being read
    ["resume", "b1"],  # gone: launch a new child on the bead
    ["done"],  # missing beads
]


@pytest.mark.parametrize("argv", BAD_ARGV, ids=lambda argv: " ".join(argv) or "<empty>")
def test_bad_argv_exits_two(
    hcs: ModuleType, argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    """Parser errors raise SystemExit(2) with usage text on stderr."""
    with pytest.raises(SystemExit) as exc:
        hcs.main(["hcs", *argv])
    assert exc.value.code == 2
    assert "usage: hcs" in capsys.readouterr().err


def test_main_launch_routes_deduped_beads(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """main dedupes beads (first occurrence kept) before calling launch."""
    got: list[tuple[list[str], str, str, str | None]] = []

    def launch(beads: list[str], cwd: str, agent: str, on: str | None) -> bool:
        got.append((list(beads), cwd, agent, on))
        return True

    monkeypatch.setattr(hcs, "launch", launch)
    assert hcs.main(["hcs", "launch", "--cwd", "/tmp/x", "b2", "b1", "b2"]) == 0
    assert got == [(["b2", "b1"], "/tmp/x", "claude", None)]


def test_main_launch_passes_machine(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """--on reaches launch as its machine."""
    got: list[tuple[list[str], str | None]] = []

    def launch(beads: list[str], cwd: str, agent: str, on: str | None) -> bool:
        got.append((list(beads), on))
        return True

    monkeypatch.setattr(hcs, "launch", launch)
    assert hcs.main(["hcs", "launch", "--on", "vm", "b1"]) == 0
    assert got == [(["b1"], "vm")]


def test_main_done_addresses_beads_on_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With --on, done gets MACHINE/bead addresses, deduped, in order: hc
    finds a machine's terminals only by that form."""
    finished: list[tuple[list[str], bool]] = []
    monkeypatch.setattr(hcs, "finish", lambda beads, force=False: finished.append((list(beads), force)))
    assert hcs.main(["hcs", "done", "--on", "vm", "b2", "b1", "b2"]) == 0
    assert hcs.main(["hcs", "done", "--force", "b1"]) == 0
    assert finished == [(["vm/b2", "vm/b1"], False), (["b1"], True)]


def test_address_is_bare_name_without_machine(hcs: ModuleType) -> None:
    assert hcs.address("b1", None) == "b1"
    assert hcs.address("b1", "vm") == "vm/b1"


class FakeRun:
    """Stand-in for subprocess.run that records its call and replies with a
    fixed CompletedProcess-like object."""

    def __init__(self, returncode: int = 0, stderr: str = "") -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self._reply = SimpleNamespace(returncode=returncode, stdout="{}", stderr=stderr)

    def __call__(self, args: list[str], **kwargs: Any) -> SimpleNamespace:
        self.calls.append((args, kwargs))
        return self._reply


def test_push_template_writes_file_on_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The agent's template text goes to the machine's templates folder, by a
    path relative to its home, through hc file write's stdin: the same text as
    on the host, and no link, which a VM could not follow."""
    run = FakeRun()
    monkeypatch.setattr(hcs.subprocess, "run", run)
    hcs.push_template("claude-opus", "vm")
    [(args, kwargs)] = run.calls
    assert args == ["hc", "file", "write", "--on", "vm",
                    ".config/herdr-core/templates/subagent-opus.md", "--json"]
    assert kwargs["input"] == hcs.template_text("claude-opus")


def test_push_template_crashes_on_failure(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hcs.subprocess, "run", FakeRun(returncode=1, stderr="no machine"))
    with pytest.raises(RuntimeError, match="no machine"):
        hcs.push_template("claude", "vm")


def test_main_done_calls_finish(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """done routes to finish, again with an order-preserving dedupe."""
    got: list[list[str]] = []
    monkeypatch.setattr(hcs, "finish", lambda beads, force=False: got.append(list(beads)))
    assert hcs.main(["hcs", "done", "x", "x", "y"]) == 0
    assert got == [["x", "y"]]


# ---------------------------------- launch ----------------------------------


TASK = "bd-1"
RUN_CALL = ("run", "--bg", "--name", "bd-1", "--cwd", "/tmp/proj",
            "--label", "herdr.space=s1", "--label", "herdr.tab=tab-bd-1", "subagent", TASK)


def test_launch_hc_error_prints_failed(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A hc run error reports 'launch failed'; no files are written anywhere."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"error": {"kind": "unknown", "message": "herdr says no"}}])
    assert run.out == "bd-1: launch failed: herdr says no\n"
    assert run.hc.calls == [RUN_CALL]
    assert run.written == ["claude"]
    assert list(tmp_path.iterdir()) == []


def test_launch_claude_sent_prints_started(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A sent message means plain 'started', with hc run the only hc call and
    no state kept on disk (the tab's name and template are its state)."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.out == "bd-1: started a1\n"
    assert run.returned is True
    assert len(run.hc.calls) == 1
    assert list(tmp_path.iterdir()) == []


def test_launch_not_sent_prints_reason(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """hcs never sends a task itself; hc's first_message reason is shown as-is."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"address": "a1",
                               "first_message": {"sent": False, "reason": "denied"}}])
    assert run.out == ("bd-1: started a1 but task NOT sent (denied); "
                       "check `hc read bd-1` before resending\n")
    assert run.returned is False


def test_launch_labels_tab_with_space(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The Herdr space and tab --label args come before the template."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.hc.calls == [RUN_CALL]


def test_launch_on_machine_pushes_template_and_runs_there(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """--on copies the template to the machine (never links it locally) and
    passes --on to hc run; the terminal is still named after the bead."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude", on="vm",
                     replies=[{"address": "vm/t3", "first_message": {"sent": True}}])
    assert run.pushed == [("claude", "vm")]
    assert run.written == []
    assert run.hc.calls == [("run", "--bg", "--on", "vm", "--name", "bd-1", "--cwd", "/tmp/proj",
                             "--label", "herdr.space=s1", "--label", "herdr.tab=tab-bd-1",
                             "subagent", TASK)]
    assert run.out == "bd-1: started vm/t3\n"


def test_launch_without_machine_never_pushes(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.pushed == []


def test_launch_on_machine_addresses_follow_ups_by_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The 'task NOT sent' hint names MACHINE/bead, which is the only form hc
    resolves for a machine's terminals."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude", on="vm",
                     replies=[{"address": "vm/t3",
                               "first_message": {"sent": False, "reason": "exited"}}])
    assert run.out == ("bd-1: started vm/t3 but task NOT sent (exited); "
                       "check `hc read vm/bd-1` before resending\n")


def test_launch_asks_space_once_for_its_cwd_and_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Every bead of one launch goes to the space of --cwd on --on, asked once."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude", beads=("bd-1", "bd-2"), on="vm",
                     replies=[{"address": "vm/t3", "first_message": {"sent": True}}] * 2)
    assert run.spaces_asked == [("/tmp/proj", "vm")]


def test_main_line_buffers_stdout(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """main switches stdout to line buffering, so every command's lines reach
    a piped caller as they're printed."""
    got: list[dict[str, Any]] = []

    class Out:
        def reconfigure(self, **kwargs: Any) -> None:
            got.append(kwargs)

    monkeypatch.setattr(hcs.sys, "stdout", Out())
    monkeypatch.setattr(hcs, "finish", lambda beads, force=False: None)
    assert hcs.main(["hcs", "done", "b1"]) == 0
    assert got == [{"line_buffering": True}]


# --------------------------------- finish ------------------------------------


@pytest.mark.parametrize("kill_err,rm_err,expected", [
    (None, None, "bd-1: removed"),
    ("the tab is dead", None, "bd-1: kill: the tab is dead"),
    (None, "no such tab", "bd-1: rm: no such tab"),
    ("the tab is dead", "no such tab", "bd-1: kill: the tab is dead; rm: no such tab"),
], ids=["clean", "kill-error", "rm-error", "both-errors"])
def test_finish_reports_kill_and_rm_errors(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    kill_err: str | None, rm_err: str | None, expected: str,
) -> None:
    """finish looks the tab up, then runs kill then rm even when kill fails,
    and reports their errors joined with '; '."""
    replies: dict[str, dict[str, Any]] = {}
    if kill_err:
        replies["kill"] = {"error": {"kind": "runtime", "message": kill_err}}
    if rm_err:
        replies["rm"] = {"error": {"kind": "runtime", "message": rm_err}}
    fake_hc = FakeHC(replies)
    monkeypatch.setattr(hcs, "hc", fake_hc)
    hcs.finish(["bd-1"])
    assert capsys.readouterr().out == expected + "\n"
    assert fake_hc.calls == [("get", "bd-1"), ("kill", "bd-1"), ("rm", "bd-1")]


def test_finish_handles_each_bead(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """One get+kill+rm per bead and one line each, in order, with no wait
    before closing."""
    fake_hc = FakeHC({"kill": {}, "rm": {}})
    monkeypatch.setattr(hcs, "hc", fake_hc)
    hcs.finish(["bd-2", "bd-3"])
    assert capsys.readouterr().out == "bd-2: removed\nbd-3: removed\n"
    assert fake_hc.calls == [("get", "bd-2"), ("kill", "bd-2"), ("rm", "bd-2"),
                             ("get", "bd-3"), ("kill", "bd-3"), ("rm", "bd-3")]


def test_finish_skips_the_focused_tab_unless_forced(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The live tab the user is looking at stays open; --force closes it too.
    Another tab is closed either way."""
    monkeypatch.setattr(hcs, "focused_terminal", lambda: "t1")
    gets = {"bd-1": {"state": "live", "address": "t1"},
            "bd-2": {"state": "live", "address": "t2"}}
    monkeypatch.setattr(hcs, "hc", lambda command, terminal: gets[terminal] if command == "get" else {})
    hcs.finish(["bd-1", "bd-2"])
    assert capsys.readouterr().out == ("bd-1: focused (the user is reading it); skipped\n"
                                       "bd-2: removed\n")
    hcs.finish(["bd-1"], force=True)
    assert capsys.readouterr().out == "bd-1: removed\n"


def test_finish_a_machine_tab_matches_the_views_machine_prefix(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(hcs, "focused_terminal", lambda: "vm/t3")
    monkeypatch.setattr(hcs, "hc", lambda command, terminal:
                        {"state": "live", "address": "t3"} if command == "get" else {})
    hcs.finish(["vm/bd-1"])
    assert capsys.readouterr().out == "vm/bd-1: focused (the user is reading it); skipped\n"


# ------------------------------ reports by hc send ---------------------------


def test_launch_adds_nothing_to_the_task(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """The task is the bead line alone: the template asks for the REPORT by
    hc send, and hc's envelope names the caller."""
    run = run_launch(hcs, monkeypatch, capsys, agent="claude",
                     replies=[{"address": "a1", "first_message": {"sent": True}}])
    assert run.hc.calls[0][-1] == TASK


PRELUDE_LINES = [
    "You are a subagent, working with the user. Do the bead below.",
    "Leave it open: the user reviews the work with you before it is closed.",
    "",
    "When done, add a `REPORT:` note to the bead, including what you did not verify;",
    "the parent reads it instead of your diff. Then run",
    "`hc send <address> 'REPORT: done — <one line>'`, with the address from the",
    "`<hc>` tag around this message.",
    "",
    "Bead:",
]


def test_every_template_has_the_same_protocol(hcs: ModuleType) -> None:
    """One prelude for every agent, written once beside hcs: the bead stays
    open, the report goes on it, and the REPORT line is sent to the parent by
    hc send. hc appends the task after 'Bead:'."""
    prelude = "\n".join(PRELUDE_LINES) + "\n"
    assert (Path(hcs.HERE) / "prelude.md").read_text() == prelude
    for agent, (name, command, description) in hcs.AGENTS.items():
        assert hcs.template_text(agent) == (f"---\nname: {name}\ndescription: {description}\n"
                                            f"command: {command}\n---\n{prelude}"), agent


@pytest.mark.parametrize("agent, name, command, description", [
    ("claude", "subagent", "claude --permission-mode auto",
     "Claude Code subagent that does one bead (task = the bead id: its title)"),
    ("claude-opus", "subagent-opus", "claude --permission-mode auto --model opus",
     "Claude Code subagent (Opus) that does one bead (task = the bead id: its title)"),
    ("claude-opus-medium", "subagent-opus-medium",
     "claude --permission-mode auto --model opus --effort medium",
     "Claude Code subagent (Opus, medium effort) that does one bead (task = the bead id: its title)"),
    ("claude-sonnet", "subagent-sonnet", "claude --permission-mode auto --model sonnet",
     "Claude Code subagent (Sonnet) that does one bead (task = the bead id: its title)"),
    ("claude-fable-high", "subagent-fable-high",
     "claude --permission-mode auto --model fable --effort high",
     "Claude Code subagent (Fable, high effort) that does one bead (task = the bead id: its title)"),
    ("claude-fable-medium", "subagent-fable-medium",
     "claude --permission-mode auto --model fable --effort medium",
     "Claude Code subagent (Fable, medium effort) that does one bead (task = the bead id: its title)"),
    ("claude-fable-low", "subagent-fable-low",
     "claude --permission-mode auto --model fable --effort low",
     "Claude Code subagent (Fable, low effort) that does one bead (task = the bead id: its title)"),
    ("eca", "subagent-eca", "eca-herdr-goatbetween --new",
     "ECA chat as a herdr subagent, in a goatbetween (its herdr tab) on a new chat. "
     "Task: '<bead id>: <title>'"),
])
def test_each_agent_keeps_its_template_name_command_and_description(
    hcs: ModuleType, agent: str, name: str, command: str, description: str,
) -> None:
    """The agents and templates of the 8 template files hcs had before it wrote
    them itself, unchanged: `hc run NAME` by hand still finds the same one."""
    assert hcs.template_text(agent).split("\n---\n", 1)[0] == (
        f"---\nname: {name}\ndescription: {description}\ncommand: {command}")


def test_the_agent_table_is_every_agent(hcs: ModuleType) -> None:
    """--agent offers exactly AGENTS, and no two agents share a template."""
    assert len({agent.template for agent in hcs.AGENTS.values()}) == len(hcs.AGENTS) == 8
    with pytest.raises(SystemExit):
        hcs.parse_args(["launch", "--agent", "subagent-opus", "b1"])


def templates_dir(home: Path) -> Path:
    return home / ".config" / "herdr-core" / "templates"


def test_write_template_writes_the_file_hc_reads(hcs: ModuleType, tmp_path: Path) -> None:
    """With no templates folder yet: made, and the file holds the text, alone."""
    hcs.write_template("claude-sonnet")
    assert [p.name for p in templates_dir(tmp_path).iterdir()] == ["subagent-sonnet.md"]
    assert (templates_dir(tmp_path) / "subagent-sonnet.md").read_text() == \
        hcs.template_text("claude-sonnet")


@pytest.mark.parametrize("dangling", [False, True])
def test_write_template_replaces_an_old_link_without_writing_through_it(
    hcs: ModuleType, tmp_path: Path, dangling: bool,
) -> None:
    """An older hcs linked its template files into hc's folder: the link is
    replaced by a plain file, and the file it pointed to (an old checkout's
    template) is left as it was; a dangling link is replaced too."""
    old = tmp_path / "old-checkout" / "subagent-opus.md"
    old.parent.mkdir()
    if not dangling:
        old.write_text("old template\n")
    templates_dir(tmp_path).mkdir(parents=True)
    dest = templates_dir(tmp_path) / "subagent-opus.md"
    dest.symlink_to(old)
    hcs.write_template("claude-opus")
    assert not dest.is_symlink()
    assert dest.read_text() == hcs.template_text("claude-opus")
    assert old.exists() is not dangling
    if not dangling:
        assert old.read_text() == "old template\n"
    assert sorted(p.name for p in templates_dir(tmp_path).iterdir()) == ["subagent-opus.md"]


def test_write_template_overwrites_a_stale_file(hcs: ModuleType, tmp_path: Path) -> None:
    """An edited prelude reaches hc at the next launch."""
    templates_dir(tmp_path).mkdir(parents=True)
    (templates_dir(tmp_path) / "subagent.md").write_text("stale\n")
    hcs.write_template("claude")
    assert (templates_dir(tmp_path) / "subagent.md").read_text() == hcs.template_text("claude")


def test_launch_writes_the_template_over_an_old_link(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """hcs launch on the host, with hc's folder still holding an older hcs's
    link: the link becomes the template, then hc run starts the bead."""
    old = tmp_path / "subagent.md"
    old.write_text("old template\n")
    templates_dir(tmp_path).mkdir(parents=True)
    (templates_dir(tmp_path) / "subagent.md").symlink_to(old)
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    fake_hc = FakeHC([{"address": "a1", "first_message": {"sent": True}}])
    monkeypatch.setattr(hcs, "hc", fake_hc)
    monkeypatch.setattr(hcs, "space", lambda cwd, on: "s1")
    assert hcs.launch(["bd-1"], "/tmp/proj", "claude") is True
    dest = templates_dir(tmp_path) / "subagent.md"
    assert not dest.is_symlink() and dest.read_text() == hcs.template_text("claude")
    assert old.read_text() == "old template\n"
    assert fake_hc.calls == [RUN_CALL]


def test_launch_on_a_machine_pushes_the_generated_template(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """--on writes the generated text with hc file write, and leaves the
    host's templates folder (and any old link in it) alone."""
    templates_dir(tmp_path).mkdir(parents=True)
    (templates_dir(tmp_path) / "subagent-sonnet.md").symlink_to(tmp_path / "gone.md")
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    run = FakeRun()
    monkeypatch.setattr(hcs.subprocess, "run", run)
    monkeypatch.setattr(hcs, "hc", FakeHC([{"address": "vm/t3", "first_message": {"sent": True}}]))
    monkeypatch.setattr(hcs, "space", lambda cwd, on: "s1")
    assert hcs.launch(["bd-1"], "/tmp/proj", "claude-sonnet", "vm") is True
    [(args, kwargs)] = [call for call in run.calls if call[0][:3] == ["hc", "file", "write"]]
    assert args[-2:] == [".config/herdr-core/templates/subagent-sonnet.md", "--json"]
    assert kwargs["input"] == hcs.template_text("claude-sonnet")
    assert (templates_dir(tmp_path) / "subagent-sonnet.md").is_symlink()


def test_launch_without_address_fails_before_any_tab(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """No HC_TERMINAL_ID: nothing could collect a report, so launch starts
    nothing and exits 1."""
    started = []
    monkeypatch.setattr(hcs, "hc", lambda *args: started.append(args))
    monkeypatch.setattr(hcs, "write_template", lambda agent: started.append(agent))
    assert hcs.main(["hcs", "launch", "b1"]) == 1
    assert started == []
    assert "no HC_TERMINAL_ID" in capsys.readouterr().out


def run_eca_launch(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
                   capsys: pytest.CaptureFixture[str], replies: Iterable[dict[str, Any]],
                   on: str | None = None, missing: str | None = None) -> Launched:
    return run_launch(hcs, monkeypatch, capsys, agent="eca", replies=replies, on=on,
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
                             "subagent-eca", "bd-1")]
    assert run.written == ["eca"]
    assert run.out == "bd-1: started t5\n"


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
    """The tab's shell can't find the goatbetween: hc says the task was not
    sent, and hcs adds why and how to fix it."""
    run = run_eca_launch(hcs, monkeypatch, capsys,
                         [{"address": "t5", "first_message": {
                             "sent": False, "reason": "it exited before it was ready"}}],
                         missing="  eca-herdr-goatbetween is not on the hc core's PATH")
    assert run.returned is False
    assert run.out.splitlines()[-1] == "  eca-herdr-goatbetween is not on the hc core's PATH"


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
    ({"error": {"kind": "usage", "message": "no core"}}, True),  # can't tell: no hint
])
def test_missing_goatbetween_asks_the_core_with_hc_exec(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any], found: bool,
) -> None:
    """hc exec runs `which` with the core's PATH, the one the template's
    command gets; the hint names the program and how to install it."""
    fake_hc = FakeHC([reply])
    monkeypatch.setattr(hcs, "hc", fake_hc)
    hint = hcs.missing_goatbetween()
    assert fake_hc.calls == [("exec", "which", "eca-herdr-goatbetween")]
    if found:
        assert hint is None
    else:
        assert "eca-herdr-goatbetween is not on the hc core's PATH" in hint
        assert "uv tool install" in hint and "#subdirectory=goatbetween" in hint


def test_launch_eca_refuses_a_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A goatbetween needs the host's Emacs: nothing is started or pushed."""
    run = run_eca_launch(hcs, monkeypatch, capsys, [], on="vm")
    assert run.hc.calls == [] and run.pushed == []
    assert "no ECA children on a machine" in run.out


@pytest.mark.parametrize("outcomes, code", [
    (["b1: started t1", "b2: started t2"], 0),
    (["b1: launch failed: no", "b2: started t2"], 1),
    (["b1: started t1", "b2: started t2 but task NOT sent (gone); check"], 1),
])
def test_launch_exits_1_when_a_bead_did_not_get_its_task(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    outcomes: list[str], code: int,
) -> None:
    """The other beads are still launched, and every outcome is printed."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    monkeypatch.setattr(hcs, "write_template", lambda _agent: None)
    monkeypatch.setattr(hcs, "space", lambda cwd, on: "s1")
    replies = list(outcomes)
    monkeypatch.setattr(hcs, "start_bead", lambda *_args: replies.pop(0))
    assert hcs.main(["hcs", "launch", "b1", "b2"]) == code
    assert capsys.readouterr().out.splitlines() == outcomes


def test_launch_eca_on_a_machine_exits_1(hcs: ModuleType) -> None:
    assert hcs.main(["hcs", "launch", "--on", "vm", "--agent", "eca", "b1"]) == 1
