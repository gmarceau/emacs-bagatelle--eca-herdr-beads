"""hcs: run beads as visible hc subagents, one herdr tab per bead. Its help
is the docstring of Hcs, below.

This module is hcs's command line: the only one that says anything. The
modules under it (herdr, bd, harness) raise. `outcome`, under `main`, is
the one place that says an error (in the words of `describe`); `attempt`
alone catches one below it, so that one child's failure leaves the
others going."""
import contextlib
import functools
import inspect
import os
import re
import shlex
import sys
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from importlib.metadata import version
from typing import Any, cast

import pydash as py_
from misty_config import ConfigError
from plumbum import CommandNotFound, cli, colors, local
from plumbum.cli.application import ShowCompletion, ShowHelp, ShowHelpAll, ShowVersion
from plumbum.commands.processes import ProcessTimedOut

from eca_herdr_goatbetween import bd, config, harness, herdr, sessions
from eca_herdr_goatbetween.chat import ChatError
from eca_herdr_goatbetween.config import HcsSettings
from eca_herdr_goatbetween.emacs import Emacs, EmacsError
from eca_herdr_goatbetween.errors import (ChildFailed, CLIError, HcFailed, HerdrError,
                                          ModelLineError, Refusal, UsageError)
from eca_herdr_goatbetween.harness import EFFORTS, GOATBETWEEN, HARNESSES, RESUME_LABEL

# SKILL.md ships beside this module: in the package, a link to the skill's
# own file in skills/eca-herdr/, which the build copies in.
HERE = local.path(__file__).dirname
README = "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"
GOATBETWEEN_INSTALL = ("uv tool install 'git+https://github.com/gmarceau/"
                       "emacs-bagatelle--eca-herdr-beads#subdirectory=goatbetween'")
NOT_ON_PATH = (f"{GOATBETWEEN} is not on the hc core's PATH, so no herdr tab can start it: "
               f"install it ({GOATBETWEEN_INSTALL}) where the core's PATH looks, "
               "or restart the core from a shell that finds it")

# What hcs says in one line instead of a traceback: its own errors, those
# of the programs it runs (hc, bd, emacsclient) and of its settings, and
# the system's (such as a --cwd this host does not have). Anything else is
# a bug in hcs, and ends in a traceback.
FAILURES: tuple[type[Exception], ...] = (CLIError, CommandNotFound, ProcessTimedOut,
                                         ChatError, EmacsError, ConfigError, OSError)


def attempt[T](call: Callable[[], T]) -> T | Exception:
    """`call()`, or what of FAILURES it raised: the one catch below `main`,
    so that one child's failure leaves the others going; they are raised
    together, in an ExceptionGroup, once every child had its turn."""
    try:
        return call()
    except FAILURES as err:
        return err


def task_text(name: str, bead: str | None, shown: bd.Bead | None) -> str:
    """The text hc appends after the prelude: the child's name, then its bead
    as '<id>: <title>', the title from `shown` (read_bead's), or 'none'.
    Just the id without a title: the title is cosmetic, the protocol only
    needs the id. The name tells the child its role in a team."""
    title = shown.title if shown else None
    line = (f"{bead}: {title}" if title else bead) if bead else "none"
    return f"Your name: {name}\nBead: {line}"


# CHILD_OPTIONS: the options that choose what a child runs, on the command
# line and on a bead's Model: line alike.
CHILD_OPTIONS = ("harness", "model", "effort", "agent")
# A line of a bead's text that starts with 'Model:', maybe after a list
# bullet or in bold ('- **Model:** ...'); group 1 is the rest of the line.
MODEL_LINE = re.compile(r"^[ \t]*(?:[-*][ \t]+)?\**Model:\**[ \t]*(.*?)[ \t]*$", re.M)
MODEL_LINE_HELP = ("a Model: line holds only hcs launch's options: --harness claude|eca, "
                   "--model M, --effort " + "|".join(EFFORTS) + ", --agent A; such as "
                   "'Model: --model opus --effort medium'")
# What a meta-switch (--help and the like) on a Model: line is, to plumbum.
META_SWITCH = "-h, --help, --help-all, -v, --version and --completions are no child options"


class ChildSwitches:
    """--harness, --model, --effort and --agent, for launch and for a bead's
    Model: line: each None when not given, so a value given can be told from
    a default."""

    # cli.Set gives a list only with csv=True: a str here.
    harness = cli.SwitchAttr[str | list[str] | None](
        "--harness", cli.Set(*HARNESSES, case_sensitive=True),
        help="what the children run: Claude Code (default: claude) or an ECA chat")
    model = cli.SwitchAttr[str | None](
        "--model", str, argname="MODEL", help="the children's model (default: the harness's)")
    effort = cli.SwitchAttr[str | list[str] | None](
        "--effort", cli.Set(*EFFORTS, case_sensitive=True), argname="LEVEL",
        help="Claude Code's effort: " + ", ".join(EFFORTS))
    agent = cli.SwitchAttr[str | None](
        "--agent", str, argname="AGENT",
        help="the children's agent, one the harness has (default: none)")

    def given(self) -> dict[str, str]:
        """The child options given: {'model': 'opus'}."""
        return {name: value for name in CHILD_OPTIONS
                if (value := getattr(self, name)) is not None}


class _ModelLine(ChildSwitches, cli.Application):
    """A bead's Model: line, read with launch's own child switches."""

    def main(self) -> None:
        """Takes no words but the switches."""


def model_line_options(text: str) -> dict[str, str]:
    """The child options a Model: line's text gives (see ChildSwitches.given).
    Raises ModelLineError when the text is not those options alone: plumbum's
    SwitchError, or shlex's ValueError, is its cause."""
    line = _ModelLine("Model:")
    try:
        words = shlex.split(text)
        if not words or not words[0].startswith("--"):
            raise ModelLineError([text])
        # plumbum's own two parsing steps: Application.run would print the
        # error and the help instead of raising it (see _Command).
        switches, rest = line._parse_args(words)
        ordered, _rest = line._validate_args(switches, rest)
    except (cli.SwitchError, ValueError) as err:  # ShowHelp and the like are SwitchErrors
        raise ModelLineError([text]) from err
    for set_switch, args in ordered:
        set_switch(line, *args)
    return line.given()


def bead_options(shown: bd.Bead | None) -> dict[str, str]:
    """The child options the bead's Model: line gives: {} without one. The
    line is read from the description only: design, notes and comments are
    prose, often about hcs itself, where a line may start with 'Model:'.
    Raises ModelLineError when the description has several that differ or
    the line is not hcs options."""
    description = (shown.description if shown else None) or ""
    lines = py_.uniq(MODEL_LINE.findall(description))
    if len(lines) > 1:
        raise ModelLineError(lines)
    return model_line_options(lines[0]) if lines else {}


@dataclass(frozen=True)
class Ready:
    """A child planned and checked: its name, its bead or None, its task and what it runs."""

    name: str
    bead: str | None
    task: str
    child: harness.Child


def plan(units: Iterable[tuple[str, str | None]], cwd: str, given: dict[str, str],
         on: str | None, emacs: Emacs) -> list[Ready | ChildFailed]:
    """What each child runs, checked before any herdr tab starts: `units` are
    (name, bead or None) pairs; returns one Ready, or ChildFailed 'refused',
    each, in order. `given` are the options on the command line (see
    ChildSwitches.given); each one wins over the bead's Model: line, which
    wins over Child's defaults. A child with no bead has no Model: line.
    ECA's choices are asked of `emacs`. Each bead is read, then its child
    checked, before the next bead."""
    @functools.cache  # one check per child, not per bead
    def checked(child: harness.Child) -> Exception | None:
        return attempt(lambda: harness.check(child, cwd, on, emacs))

    def plan_one(name: str, bead: str | None) -> Ready | ChildFailed:
        read = attempt(lambda: bd.read_bead(cwd, bead)) if bead else None
        if isinstance(read, Exception):
            return ChildFailed(name, "refused: cannot read its bead", read)
        options = attempt(lambda: bead_options(read))
        if isinstance(options, Exception):
            return ChildFailed(name, "refused", options)
        child = harness.Child(**{**options, **given})
        why = checked(child)
        return (ChildFailed(name, "refused", why) if why else
                Ready(name, bead, task_text(name, bead, read), child))

    return [plan_one(name, bead) for name, bead in units]


def start(ready: Ready, cwd: str, space_id: str, on: str | None,
          claim_timeout: float) -> tuple[bool, list[Exception]]:
    """hc run one herdr tab for `ready`, saying it started, then claim its
    bead when its name is the bead (its author; a reviewer or the
    integrator claims nothing). Returns whether the child got its task,
    and what failed: the launch, which claims nothing, or the task unsent
    and the claim."""
    run = attempt(lambda: herdr.run_bg(
        *herdr.on_flag(on), "--name", ready.name, "--cwd", cwd,
        "--label", f"herdr.space={space_id}", "--label", f"herdr.tab=tab-{ready.name}",
        ready.child.template(), ready.task))
    if isinstance(run, Exception):
        return False, [ChildFailed(ready.name, "launch failed", run)]
    print(f"{ready.name}: started {run.address} as {ready.child}")
    first = run.first_message
    sent = bool(first and first.sent)
    unsent = None if sent else ChildFailed(
        ready.name, f"task NOT sent ({first.reason if first else None}); check "
                    f"`hc read {herdr.address(ready.name, on)}` before resending")
    claimed = (attempt(lambda: bd.claim(cwd, bead, claim_timeout))
               if (bead := ready.bead) == ready.name else None)
    unclaimed = (ChildFailed(ready.name, "bead NOT claimed", claimed)
                 if isinstance(claimed, Exception) else None)
    return sent, py_.compact([unsent, unclaimed])


NO_CALLER = ("no HC_TERMINAL_ID: run hcs from a herdr tab, or, in an ECA chat, run "
             "`hcs register` first, so children can hc send you their REPORT")


def launch(beads: list[str], cwd: str, given: dict[str, str], on: str | None = None,
           name: str | None = None, *, settings: HcsSettings) -> None:
    """One herdr tab per bead via hc run, named after it, each bead's child
    from `given` and its Model: line (see plan), a line printed for each
    one started, as it starts. With `name`, one herdr tab named `name`, for
    at most one bead: a team's reviewer, or with no bead its integrator.
    With `on`, the children run on that hc machine: --cwd must be a path
    there (herdr-smolvm mounts a folder at the same path), and the hints
    name the terminal MACHINE/name. Once every child had its turn, raises
    what failed, an ExceptionGroup: a child refused, not started, its task
    unsent or its bead unclaimed (ChildFailed each), or what stopped the
    launch."""
    if not os.environ.get("HC_TERMINAL_ID"):  # nothing could collect a report
        raise Refusal(NO_CALLER)
    units = [(name, beads[0] if beads else None)] if name else [(bead, bead) for bead in beads]
    planned = plan(units, cwd, given, on, Emacs(timeout=settings.eca_timeout))
    refused = [child for child in planned if isinstance(child, ChildFailed)]
    to_start = [ready for ready in planned if isinstance(ready, Ready)]
    started = attempt(lambda: start_all(to_start, cwd, on, settings))
    failed = [*refused, *([started] if isinstance(started, Exception) else started)]
    if failed:
        raise ExceptionGroup("hcs launch", failed)


def start_all(to_start: list[Ready], cwd: str, on: str | None,
              settings: HcsSettings) -> list[Exception]:
    """Write the children's templates, then start each child (see start);
    returns what failed for each. Raises what stops them all: a template
    that can't be written, the Herdr space that can't be found."""
    if not to_start:
        return []
    children = py_.uniq([ready.child for ready in to_start])
    for child in children:
        if on:
            herdr.push_template(child.template(), harness.template_text(child), on)
        else:
            herdr.write_template(child.template(), harness.template_text(child))
    space_id = herdr.space(cwd, on, settings.layout_timeout)
    failed: list[Exception] = []
    unsent_eca = False
    for ready in to_start:
        sent, failed_here = start(ready, cwd, space_id, on, settings.claim_timeout)
        failed.extend(failed_here)
        unsent_eca = unsent_eca or (not sent and ready.child.harness == "eca")
    if unsent_eca:
        on_path = attempt(harness.goatbetween_on_path)
        if on_path is False:
            failed.append(Refusal(NOT_ON_PATH))
        elif isinstance(on_path, Exception):
            failed.append(on_path)
    return failed


# The task of a resumed child when `hcs resume` is given no MESSAGE.
RESUME_MESSAGE = "Wait for the user, here in your herdr tab."


def saved_session(child: harness.Child, cwd: str, bead: str) -> sessions.Session | None:
    """The saved session of the child `bead` started in `cwd` (see the module
    sessions, a hack): Claude Code's or ECA's, as `child` runs."""
    return (sessions.claude_session(cwd, bead) if child.harness == "claude" else
            sessions.eca_chat(bead))


def no_session(child: harness.Child, cwd: str, bead: str) -> str:
    """Why `hcs resume` refuses a bead with no saved session (see saved_session)."""
    where = (f"Claude Code's transcripts in {sessions.claude_projects(cwd)}"
             if child.harness == "claude" else f"ECA's saved chats in {sessions.eca_chats()}")
    return (f"{bead}: no session to resume: none of {where} starts with its task, "
            f"'Your name: {bead}' (a child launched with --harness "
            f"{'eca' if child.harness == 'claude' else 'claude'}? another --cwd?); "
            "hcs launch starts a new child")


def resume(bead: str, message: str | None, cwd: str, given: dict[str, str],
           on: str | None = None, *, settings: HcsSettings) -> None:
    """`hcs resume`: start the saved session of the child `bead` again, in a
    new herdr tab named `bead`, in its Herdr space, its parent whoever runs
    this, as `hcs launch` would start it: its harness, model, effort and
    agent from `given` and the bead's Model: line (see plan; a resumed ECA
    chat keeps its own model and agent). The session is the latest whose
    first message is the bead's task (see the module sessions, a hack); the
    resume template's command finds its id in the herdr tab's label
    RESUME_LABEL. The child's first message is resume.md, then `message`
    (default RESUME_MESSAGE). Claims nothing. Prints a line saying what it
    resumed. Raises a Refusal, saying why, and starts nothing, when there
    is no caller to report to, with `on` (not yet), when `bead` has a live
    herdr tab, when its bead is refused as launch refuses it, or when no
    session is saved: never a new child in its place. Raises ChildFailed
    when hc run failed or the message was not sent."""
    if not os.environ.get("HC_TERMINAL_ID"):
        raise Refusal(NO_CALLER)
    if on:
        raise Refusal("hcs resume resumes children on this host only, for now: no --on")
    if (live := herdr.find(bead)) is not None and live.state == "live":
        raise Refusal(f"{bead} has a live herdr tab, {live.address}: hc send it instead")
    [planned] = plan([(bead, bead)], cwd, given, None, Emacs(timeout=settings.eca_timeout))
    if isinstance(planned, ChildFailed):
        raise planned
    child = planned.child
    session = saved_session(child, cwd, bead)
    if session is None:
        raise Refusal(no_session(child, cwd, bead))
    herdr.write_template(child.resume_template(), harness.resume_template_text(child))
    space_id = herdr.space(cwd, None, settings.layout_timeout)
    run = attempt(lambda: herdr.run_bg(
        "--name", bead, "--cwd", cwd, "--label", f"herdr.space={space_id}",
        "--label", f"herdr.tab=tab-{bead}", "--label", f"{RESUME_LABEL}={session.id}",
        child.resume_template(), message or RESUME_MESSAGE))
    if isinstance(run, Exception):
        raise ChildFailed(bead, "resume failed", run)
    print(f"{bead}: resumed {run.address} as {child}, session {session.id} "
          f"(last worked {session.last:%Y-%m-%d %H:%M} UTC)")
    if not (run.first_message and run.first_message.sent):
        reason = run.first_message.reason if run.first_message else None
        unsent = ChildFailed(bead, f"message NOT sent ({reason}); check `hc read {bead}` "
                                   "before resending")
        if child.harness == "eca" and harness.goatbetween_on_path() is False:
            raise ExceptionGroup("hcs resume", [unsent, Refusal(NOT_ON_PATH)])
        raise unsent


def register(name: str, cwd: str, settings: HcsSettings) -> None:
    """`hcs register`: register the ECA chat running this ($ECA_CHAT_ID)
    with herdr by giving it a herdr tab: a goatbetween named `name` (or the
    first free name after it, see free_name), with no parent, in the Herdr
    space of cwd's project (see space). Waits, up to the register_timeout
    of `settings`, until the goatbetween has labelled its herdr tab with
    the chat, as ECA's module gm/eca-herdr looks it up for the chat's next
    shell command. On success prints registered_text, what it did; raises
    a Refusal saying why it did not, ChildFailed when hc run failed."""
    chat = os.environ.get("ECA_CHAT_ID")
    if not chat:
        raise Refusal("not an ECA chat (no ECA_CHAT_ID): run `hcs register` from an ECA "
                      "chat's shell command; a herdr tab has its HC_TERMINAL_ID already")
    if tabs := herdr.chat_tabs(chat):
        raise Refusal(f"this chat already has herdr tab {tabs[0]}: its shell commands send "
                      "as it")
    if not harness.goatbetween_on_path():
        raise Refusal(NOT_ON_PATH)
    inherited = os.environ.get("HC_TERMINAL_ID")
    free = herdr.free_name(name)
    space_id = herdr.space(cwd, None, settings.layout_timeout)
    run = attempt(lambda: herdr.run_bg(
        "--no-parent", "--name", free, "--cwd", cwd, "--label", f"herdr.space={space_id}",
        "--label", f"herdr.tab=tab-{free}", GOATBETWEEN, "--cwd", cwd, chat))
    if isinstance(run, Exception):
        raise ChildFailed(f"herdr tab {free}", "launch failed", run)
    terminal = run.address
    deadline = time.monotonic() + settings.register_timeout
    while True:
        got = herdr.find(terminal)
        if got is None or got.state != "live":
            raise Refusal(f"herdr tab {terminal} ({free}) ended before it found this chat:\n"
                          + herdr.last_lines(terminal))
        if got.labels.get("eca.chat") == chat:
            break
        if time.monotonic() > deadline:
            raise Refusal(f"herdr tab {terminal} ({free}) has not found this chat within "
                          f"{settings.register_timeout:g} s; see `hc read {terminal}`, and "
                          f"`hc kill {terminal}` to give up")
        time.sleep(0.2)
    print(registered_text(chat, terminal, name, free, cwd, space_id))
    if inherited:  # the module would have set it empty for a chat with no herdr tab
        print(f"but this command had HC_TERMINAL_ID={inherited}, not set by ECA's module "
              "gm/eca-herdr: install it (task install:eca-module in the bagatelle repo), "
              "or the chat's hc commands will not send as this herdr tab")


def registered_text(chat: str, terminal: str, wanted: str, name: str, cwd: str,
                    space_id: str) -> str:
    """What `hcs register` did: this run's facts in a few terse lines, for an
    agent that has never heard of a goatbetween, with where to read more."""
    taken = f"; {wanted} was taken" if name != wanted else ""
    return "\n".join([
        f"registered ECA chat {chat}: herdr tab {terminal} ({name}{taken}), "
        f"space {space_id} (for --cwd {cwd})",
        f"- {terminal} runs {GOATBETWEEN}, labelled eca.chat={chat}: "
        f"hc send {terminal} becomes a prompt in this chat",
        f"- ECA module gm/eca-herdr sets HC_TERMINAL_ID={terminal} for this chat's next "
        "shell commands: hcs launch works; REPORTs arrive as prompts once your turn ends",
        f"more: hcs --skill (ECA chats); {README}/blob/main/docs/goatbetween.md",
    ])


def close(terminal: str, force: bool, optional: Collection[str],
          layout_timeout: float) -> list[Exception]:
    """Close `terminal`, saying so in a line; returns what failed of hc's
    kill and rm (a HerdrError each, in a ChildFailed). Unless forced, the
    live one focused in the visible Herdr window is skipped: the user is
    reading it. A finished herdr tab gets hc rm alone (kill would only
    error), a gone one is 'already closed'; one in `optional` (a bead's
    reviewer) that hc does not have is skipped without a line. When hc
    answers get with an error, the terminal is not closed: that is its
    failure. hc that can't run at all, or a focus that can't be told, is
    raised: no terminal can be closed then."""
    got = attempt(lambda: herdr.find(terminal))
    if isinstance(got, HcFailed):
        return [ChildFailed(terminal, "not closed", got)]
    if isinstance(got, Exception):
        raise got
    if got is None:
        if terminal not in optional:
            print(f"{terminal}: already closed")
        return []
    if got.state == "live" and not force:
        here = got.address
        if "/" in terminal and "/" not in here:  # a machine's herdr tab: the view prefixes it
            here = f"{terminal.split('/')[0]}/{here}"
        if here == herdr.focused_terminal(layout_timeout):
            print(f"{terminal}: focused (the user is reading it); skipped")
            return []
    failed: list[Exception] = []
    steps = ((("rm", herdr.rm),) if got.state == "finished" else  # kill would only error
             (("kill", herdr.kill), ("rm", herdr.rm)))
    for command, call in steps:
        done = attempt(lambda: call(terminal))
        if isinstance(done, HerdrError):
            failed.append(ChildFailed(terminal, command, done))
        elif isinstance(done, Exception):
            raise done
    if not failed:
        print(f"{terminal}: removed")
    return failed


def finish(terminals: Iterable[str], force: bool = False,
           optional: Collection[str] = (), layout_timeout: float = 30) -> None:
    """Close each terminal (see close), one line each as it goes; then
    raises what failed, an ExceptionGroup, if anything did. The Herdr
    layout, read to tell the focused terminal, has `layout_timeout` s."""
    failed = [err for terminal in terminals
              for err in close(terminal, force, optional, layout_timeout)]
    if failed:
        raise ExceptionGroup("hcs done", failed)


def skill_text() -> str:
    """SKILL.md beside this script without its frontmatter: how agents are
    meant to work with hcs, one text for the skill and for hcs --skill."""
    text = cast(str, (HERE / "SKILL.md").read("utf-8"))  # str: an encoding is given
    if text.startswith("---\n"):
        text = text[text.index("\n---\n", 3) + len("\n---\n"):]
    return text.lstrip("\n")


def red(text: str) -> str:
    """`text` in red when stderr is a terminal, and plumbum's colors are on
    (stdout a terminal too, no NO_COLOR): never escape codes in a log."""
    return str(colors.red | text) if sys.stderr.isatty() else text


def describe(err: BaseException) -> str:
    """What hcs says of `err`, one of FAILURES: the one place errors become words."""
    match err:
        case ChildFailed(cause=None):
            return f"{err.name}: {err.what}"
        case ChildFailed(cause=HcFailed() as cause) if err.what != "refused":
            return f"{err.name}: {err.what}: {cause.message}"  # hc's command is plain
        case ChildFailed(cause=BaseException() as cause):
            return f"{err.name}: {err.what}: {describe(cause)}"
        case ModelLineError(args=([line],)):
            why = (describe_switch_error(err.__cause__) if err.__cause__ else
                   "it does not start with an option")
            return (f"its line '{f'Model: {line}'.strip()}' is not hcs options ({why}); "
                    f"{MODEL_LINE_HELP}")
        case ModelLineError(args=(lines,)):
            quoted = "; ".join(f"'{f'Model: {line}'.strip()}'" for line in lines)
            return f"its Model: lines differ: {quoted}"
        case CommandNotFound(program="emacsclient"):
            return f"cannot ask ECA which models and agents it has: {err.program} not found on PATH"
        case CommandNotFound():
            return f"{err.program} not found on PATH"
        case ProcessTimedOut():
            program, *args = [str(word) for word in err.argv]
            name = local.path(program).name
            return f"{name} gave no answer in time: {' '.join([name, *args])}"
        case ChatError() | EmacsError():
            return f"cannot ask ECA which models and agents it has: {err}"
        case ConfigError():
            return f"bad settings: {err}"
        case OSError(filename=str() as filename, strerror=str() as why):
            return f"{why}: {filename}"
        case _:
            return str(err)


def describe_switch_error(err: BaseException) -> str:
    """plumbum's SwitchError, or shlex's ValueError, in one line."""
    said = str(err).splitlines()[0].rstrip(":") if str(err) else ""
    return said or META_SWITCH


# The SwitchErrors plumbum raises to stop at a meta-switch (--help and the
# like), not at a mistake: it handles them itself.
META_SWITCHES = (ShowHelp, ShowHelpAll, ShowVersion, ShowCompletion)


class _Command(cli.Application):
    """An hcs command: a usage error, plumbum's or its own, raises UsageError,
    which `outcome` says on stderr. plumbum has no hook for its own: it
    prints them on stdout with the whole help, so this overrides its two
    private parsing steps (test_plumbum_still_raises_switch_errors pins
    them)."""

    @contextlib.contextmanager
    def _usage(self) -> Iterator[None]:
        """Turn a SwitchError, not a meta-switch's, into a UsageError."""
        try:
            yield
        except META_SWITCHES:
            raise
        except cli.SwitchError as err:
            raise UsageError(str(self.PROGNAME), describe_switch_error(err)) from err

    def _parse_args(self, argv: list[str]) -> tuple[dict[Callable[..., None], Any], list[str]]:
        """plumbum's, raising UsageError for a switch it does not take."""
        with self._usage():
            return super()._parse_args(argv)

    def _validate_args(self, swfuncs: dict[Callable[..., Any], Any], tailargs: Sequence[str],
                       ) -> tuple[list[tuple[Callable[..., Any], tuple[Any, ...]]], list[str]]:
        """plumbum's, raising UsageError for a bad value or the wrong number of words."""
        with self._usage():
            return super()._validate_args(swfuncs, tailargs)

    def usage_error(self, message: str) -> UsageError:
        """A UsageError of this command, for its main to raise."""
        return UsageError(str(self.PROGNAME), message)


class _Subcommand(_Command):
    """An hcs subcommand: its docstring is its help. plumbum lists a
    subcommand under its parent's help by its whole DESCRIPTION: the first
    paragraph of the docstring is that line, the rest follows it in the
    subcommand's own help."""

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        first, *more = inspect.cleandoc(cls.__doc__ or "").split("\n\n")
        cls.DESCRIPTION = first
        # plumbum wraps each paragraph of DESCRIPTION_MORE: one line each.
        cls.DESCRIPTION_MORE = "\n\n".join(" ".join(paragraph.split()) + "\n"
                                           for paragraph in more) or None


ON_HELP = "run the children on this hc machine (see `hc machine ls`)"


class Hcs(_Command):
    """hcs: run beads as visible hc subagents, one herdr tab per bead.

      hcs launch [--on MACHINE] [--cwd DIR] [--harness claude|eca]
                 [--model MODEL] [--effort LEVEL] [--agent AGENT] BEAD...
                         start one herdr tab each and claim each bead for its
                         child; each template asks its child to hc send its
                         REPORT line to you ($HC_TERMINAL_ID), so hcs starts
                         nothing without it; exits 1 when one was refused, did
                         not start, did not get its task or was not claimed.
      hcs launch --name NAME [options] [BEAD]
                         one herdr tab named NAME, for a team: the reviewer of
                         BEAD (BEAD-reviewer), or the integrator (no BEAD).
                         Claims BEAD only when NAME is BEAD.
      hcs done [--on MACHINE] [--force] BEAD...   kill and remove their terminals,
                         and the BEAD-reviewer of each, if there is one
      hcs resume [--cwd DIR] [options] BEAD [MESSAGE]
                         bring back BEAD's child after its herdr tab was closed:
                         its saved session, in a new herdr tab named BEAD, its
                         parent you; it gets MESSAGE. Refused when BEAD's herdr
                         tab is live or no session is found; never a new child.
      hcs register [--name NAME] [--cwd DIR]
                         run from an ECA chat: register the chat with herdr by
                         giving it a herdr tab, a goatbetween, so it can launch
                         children and get their REPORTs; its next shell command
                         has HC_TERMINAL_ID. Prints what it did, in a few lines.

    --on runs the children on another hc machine (see `hc machine ls`), such as a
    herdr-smolvm VM. Give the same --on to launch and done: hc finds a machine's
    terminals only as MACHINE/NAME, never by bare name.

    --harness claude (the default) runs Claude Code. --model and --effort are
    passed to it as they are; --agent must be one of its agents: a .md file in
    ~/.claude/agents/ or in the project's .claude/agents/ (by its name:), or a
    plugin's, as PLUGIN:NAME.

    --harness eca opens a new ECA chat with a goatbetween as its herdr tab, whose
    first message hc holds until the chat is there; never with --on. --model and
    --agent must be ones the ECA session working in --cwd offers; no --effort.

    Each bead's child gets each of --harness, --model, --effort and --agent from,
    in this order: the command line (for every bead named); else the Model:
    line in the bead's description, such as 'Model: --model opus --effort
    medium'; else the default above. So one launch can start different
    children, and --effort low on the command line keeps the line's --model. A Model: line that is not these options
    alone (an old 'Model: Opus.' among them), or two Model: lines that differ,
    refuse that bead; hcs never guesses. Only the description is read: a
    Model: line in the design, notes or comments is prose to hcs.

    hcs checks every bead's choices before it starts any herdr tab: --agent, and ECA's
    --model, are checked against what the harness has, and a refusal names what
    there is. A refused bead is not started; the others are. The line printed
    for a started bead says what it runs (`started t5 as claude --model opus`).
    Once its herdr tab has started, hcs claims the bead (bd update --claim in
    --cwd); a claim that fails is said on its own line, after the started
    ones, and the child runs on.

    A team (the skill team-of-n-agents) runs on one machine, so its agents
    reach each other by name: the author `BEAD` (plain hcs launch), its reviewer
    `BEAD-reviewer` and the `integrator` (both with --name). Each child's task
    gives its name and its bead (or none); the prelude, the same for all, leaves
    the role to the name.

    Children ask the user in their herdr tab when stuck; they send REPORT: only
    when done. `hcs done` skips the herdr tab focused in the visible Herdr window
    (the user is reading it); --force closes that one too.

    hcs prints a line for each child it starts, or closes, as it goes. What
    failed for a child, while the others went on, comes after them, a line
    each on stdout, and hcs exits 1; so does a refusal of the whole command.
    A usage error exits 2, said on stderr with where to find the help. So
    does a failure hcs cannot go on from (hc down, the Herdr layout
    unreadable, bad settings), said in one line.
    """

    PROGNAME = "hcs"
    VERSION = version("eca-herdr-goatbetween")
    SUBCOMMAND_HELPMSG = False  # its docstring above says the subcommands
    USAGE = "    {progname} [SWITCHES] SUBCOMMAND [SWITCHES] [ARGS]...\n"

    @cli.switch("--skill", help="print how agents are meant to work with hcs, and exit")
    def skill(self) -> None:
        """Print skill_text() and exit 0, like --version (no subcommand needed)."""
        sys.stdout.write(skill_text())
        sys.exit(0)

    def main(self, *args: str) -> int:
        """Refuse no subcommand, or an unknown one."""
        if args:
            raise self.usage_error(f"unknown subcommand '{args[0]}'")
        if not self.nested_command:
            raise self.usage_error("no subcommand given")
        return 0


@Hcs.subcommand("launch")
class Launch(ChildSwitches, _Subcommand):
    """Start one subagent per bead, named after it, in its own herdr tab, and
    claim the bead for it.

    Each of --harness, --model, --effort and --agent, when given, is for every
    bead named; else it comes from the Model: line in the bead's description
    (such as 'Model: --model opus --effort medium'); else from the default.
    Bead ids given twice are launched once; one at least, unless --name.
    """

    USAGE = "    {progname} [SWITCHES] BEAD...\n    {progname} [SWITCHES] --name NAME [BEAD]\n"

    on = cli.SwitchAttr[str | None]("--on", str, argname="MACHINE", help=ON_HELP)
    cwd = cli.SwitchAttr(
        "--cwd", str, argname="DIR", default=".",
        help="working directory for the children (a path on the machine with --on)")
    name = cli.SwitchAttr[str | None](
        "--name", str, argname="NAME",
        help="one herdr tab named NAME, for at most one BEAD, claimed only when NAME is "
             "BEAD: a team's reviewer (BEAD-reviewer), or with no BEAD its integrator")

    def main(self, *beads: str) -> int:
        """Launch the beads, or the one herdr tab --name names."""
        unique = py_.uniq(beads)
        if not self.name and not unique:
            raise self.usage_error("give a BEAD, or --name NAME (the integrator has no bead)")
        if self.name and len(unique) > 1:
            raise self.usage_error("--name takes at most one BEAD")
        launch(unique, str(local.path(self.cwd)), self.given(), self.on, self.name,
               settings=config.load().hcs)
        return 0


@Hcs.subcommand("resume")
class Resume(ChildSwitches, _Subcommand):
    """Bring back the child of BEAD whose herdr tab was closed, with its
    context: its saved session, in a new herdr tab named BEAD.

    Its parent is now you: it gets MESSAGE (default: to wait for the user),
    after a note to hc send its REPORT to you. --harness, --model, --effort
    and --agent come from the command line, else the bead's Model: line, as
    for launch; a resumed ECA chat keeps its own model and agent.

    The session is found by a hack, to be replaced: the latest of the
    harness's saved transcripts (Claude Code's for --cwd, or ECA's) whose
    first message is the task hcs launch gave BEAD. Refused, saying why,
    never a new child in its place: when BEAD has a live herdr tab, when no
    session is found, with --on (not yet). Bead authors only, not a
    BEAD-reviewer or the integrator; the bead is not claimed again.
    """

    USAGE = "    {progname} [SWITCHES] BEAD [MESSAGE]\n"

    on = cli.SwitchAttr[str | None]("--on", str, argname="MACHINE",
                                    help="refused: hcs resume runs children on this host only")
    cwd = cli.SwitchAttr(
        "--cwd", str, argname="DIR", default=".",
        help="the working directory the child was launched with (default: here)")

    def main(self, bead: str, message: str = "") -> int:
        """Resume BEAD's child."""
        resume(bead, message or None, str(local.path(self.cwd)), self.given(), self.on,
               settings=config.load().hcs)
        return 0


@Hcs.subcommand("done")
class Done(_Subcommand):
    """Kill and remove each bead's terminal, and its BEAD-reviewer if any."""

    USAGE = "    {progname} [SWITCHES] BEAD...\n"

    on = cli.SwitchAttr[str | None]("--on", str, argname="MACHINE",
                                    help="the machine the children run on")
    force = cli.Flag("--force", help="close the focused herdr tab too")

    def main(self, bead: str, *beads: str) -> int:
        """Close the beads' herdr tabs, each bead once."""
        pairs = [(herdr.address(one, self.on), herdr.address(f"{one}-reviewer", self.on))
                 for one in py_.uniq([bead, *beads])]
        finish([terminal for pair in pairs for terminal in pair], self.force,
               optional=frozenset(reviewer for _, reviewer in pairs),
               layout_timeout=config.load().hcs.layout_timeout)
        return 0


@Hcs.subcommand("register")
class Register(_Subcommand):
    """Run from an ECA chat: register the chat with herdr, giving it its herdr
    tab, a goatbetween."""

    name = cli.SwitchAttr(
        "--name", str, argname="NAME", default="orchestrator",
        help="the herdr tab's name (default orchestrator); when a live terminal has it, "
             "NAME-2, NAME-3, ...")
    cwd = cli.SwitchAttr("--cwd", str, argname="DIR", default=".",
                         help="the chat's project: picks the Herdr space (default: here)")

    def main(self) -> int:
        """Register this ECA chat."""
        register(self.name, str(local.path(self.cwd)), config.load().hcs)
        return 0


def leaves[E: Exception](group: BaseExceptionGroup[E]) -> list[E]:
    """The exceptions in `group`, nested groups flattened, in order."""
    return [leaf for err in group.exceptions
            for leaf in (leaves(err) if isinstance(err, BaseExceptionGroup) else [err])]


def outcome(command: Callable[[], int]) -> int:
    """Run `command`, and return its exit code: the one place that says an
    error. A Refusal (a child that failed among others too) is said on
    stdout, exit 1; a UsageError on stderr, in red (see red), then where its
    help is, exit 2; any other of FAILURES in one red line on stderr, exit 2.
    Anything else is a bug: its traceback goes on."""
    code = 0
    try:
        code = command()
    except* Refusal as refused:
        for refusal in leaves(refused):
            print(describe(refusal))
        code = 1
    except* UsageError as misused:
        for usage in leaves(misused):
            print(red(f"{usage.prog}: error: {usage.message}"), file=sys.stderr)
            print(f"see {usage.prog} --help", file=sys.stderr)
        code = 2
    except* FAILURES as failed:
        for err in leaves(failed):
            print(red(f"hcs: {describe(err)}"), file=sys.stderr)
        code = 2
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """hcs's command line: `argv` (default sys.argv), its program name first;
    returns the exit code (see outcome). The console script hcs runs it
    with none."""
    argv = sys.argv if argv is None else argv
    # Each line as it is printed: a caller's timeout can kill hcs any time.
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]
    return outcome(lambda: int(Hcs.run(list(argv), exit=False)[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
