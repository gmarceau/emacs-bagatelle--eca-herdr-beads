"""hcs: run beads as visible hc subagents, one herdr tab per bead.

  hcs launch [--on MACHINE] [--cwd DIR] [--harness claude|eca]
             [--model MODEL] [--effort LEVEL] [--agent AGENT] BEAD...
                     start one herdr tab each and claim each bead for its
                     child; each template asks its child to hc send its
                     REPORT line to you ($HC_TERMINAL_ID), so hcs starts
                     nothing without it; exits 1 when one was refused, did
                     not start or did not get its task.
  hcs launch --name NAME [options] [BEAD]
                     one herdr tab named NAME, for a team: the reviewer of
                     BEAD (BEAD-reviewer), or the integrator (no BEAD).
                     Claims BEAD only when NAME is BEAD.
  hcs done [--on MACHINE] [--force] BEAD...   kill and remove their terminals,
                     and the BEAD-reviewer of each, if there is one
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
in this order: the command line (for every bead named); else the bead's
Model: line, such as 'Model: --model opus --effort medium'; else the default
above. So one launch can start different children, and --effort low on the
command line keeps the line's --model. A Model: line that is not these options
alone (an old 'Model: Opus.' among them), or two Model: lines that differ,
refuse that bead; hcs never guesses.

hcs checks every bead's choices before it starts any herdr tab: --agent, and ECA's
--model, are checked against what the harness has, and a refusal names what
there is. A refused bead is not started; the others are. The line printed
for a started bead says what it runs (`started t5 as claude --model opus`).
Once its herdr tab has started, hcs claims the bead (bd update --claim in
--cwd); a claim that fails is said on that line, and the child runs on.

A team (the skill team-of-n-agents) runs on one machine, so its agents
reach each other by name: the author `BEAD` (plain hcs launch), its reviewer
`BEAD-reviewer` and the `integrator` (both with --name). Each child's task
gives its name and its bead (or none); the prelude, the same for all, leaves
the role to the name.

Children ask the user in their herdr tab when stuck; they send REPORT: only
when done. `hcs done` skips the herdr tab focused in the visible Herdr window
(the user is reading it); --force closes that one too.

A usage error exits 2, with the help. So does a failure hcs cannot go on
from (hc down, the Herdr layout unreadable), said in one line on stderr.

Agent? Run: hcs --skill
"""
import os
import re
import shlex
import sys
import time
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from importlib.metadata import version
from typing import cast

import pydash as py_
from plumbum import cli, local

from eca_herdr_goatbetween import bd, harness, herdr
from eca_herdr_goatbetween.errors import CLIError, HcFailed
from eca_herdr_goatbetween.harness import EFFORTS, HARNESSES

HELP = __doc__  # hcs's help: in a class body, __doc__ is the class's

# SKILL.md ships beside this module: in the package, a link to the skill's
# own file in skills/eca-herdr/, which the build copies in.
HERE = local.path(__file__).dirname
README = "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"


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
    Raises ValueError, in plumbum's words, when the text is not those
    options alone."""
    words = shlex.split(text)
    if not words or not words[0].startswith("--"):
        raise ValueError("it does not start with an option")
    line = _ModelLine("Model:")
    try:
        # plumbum's own two parsing steps: Application.run would print the
        # error and the help instead of raising it (see dotfiles-2f8).
        switches, rest = line._parse_args(words)
        ordered, _rest = line._validate_args(switches, rest)
    except cli.SwitchError as err:  # ShowHelp and the like too: they are SwitchErrors
        said = str(err).splitlines()[0].rstrip(":") if str(err) else \
            "-h, --help, --help-all, -v, --version and --completions are no child options"
        raise ValueError(said) from None
    for set_switch, args in ordered:
        set_switch(line, *args)
    return line.given()


def bead_options(shown: bd.Bead | None) -> dict[str, str]:
    """The child options the bead's Model: line gives (from its description,
    design and notes): {} without one. Raises ValueError, quoting the line,
    when there are several that differ or the line is not hcs options."""
    texts = [shown.description, shown.design, shown.notes] if shown else []
    lines: list[str] = py_.uniq([match for text in texts
                                 for match in MODEL_LINE.findall(text or "")])
    quoted = [f"'{f'Model: {line}'.strip()}'" for line in lines]
    if len(lines) > 1:
        raise ValueError(f"its Model: lines differ: {'; '.join(quoted)}")
    if not lines:
        return {}
    try:
        return model_line_options(lines[0])
    except ValueError as err:
        raise ValueError(f"its line {quoted[0]} is not hcs options ({err}); "
                         f"{MODEL_LINE_HELP}") from None


def start_bead(name: str, bead: str | None, task: str, child: harness.Child, cwd: str,
               space_id: str, on: str | None) -> str:
    """hc run one herdr tab named `name`, then claim `bead` when `name` is the
    bead (its author; a reviewer or the integrator claims nothing); returns
    its one-line outcome: started (saying what runs), launch failed, or
    started with the task unsent, each started one with a failed claim if it
    failed. A launch that failed claims nothing."""
    machine_flags = ["--on", on] if on else []
    try:
        run = herdr.run_bg(*machine_flags, "--name", name, "--cwd", cwd,
                           "--label", f"herdr.space={space_id}", "--label", f"herdr.tab=tab-{name}",
                           child.template(), task)
    except HcFailed as err:
        return f"{name}: launch failed: {err.message}"

    outcome = f"{name}: started {run.address} as {child}"
    first = run.first_message
    if not (first and first.sent):
        outcome += (f" but task NOT sent ({first.reason if first else None}); "
                    f"check `hc read {herdr.address(name, on)}` before resending")
    if bead == name and (why := bd.claim(cwd, bead)):
        outcome += f"; bead NOT claimed: {why}"
    return outcome


@dataclass(frozen=True)
class Ready:
    """A child planned and checked: its name, its bead or None, its task and what it runs."""

    name: str
    bead: str | None
    task: str
    child: harness.Child


@dataclass(frozen=True)
class Refused:
    """A child that won't start: its name, and why."""

    name: str
    why: str


def plan(units: Iterable[tuple[str, str | None]], cwd: str, given: dict[str, str],
         on: str | None) -> list[Ready | Refused]:
    """What each child runs, checked before any herdr tab starts: `units` are
    (name, bead or None) pairs; returns one Ready or Refused each, in order.
    `given` are the options on the command line (see ChildSwitches.given);
    each one wins over the bead's Model: line, which wins over Child's
    defaults. A child with no bead has no Model: line."""
    planned: list[Ready | Refused] = []
    refusals: dict[harness.Child, str | None] = {}
    for name, bead in units:
        shown = bd.read_bead(cwd, bead) if bead else None
        try:
            child = harness.Child(**{**bead_options(shown), **given})
        except ValueError as err:
            planned.append(Refused(name, str(err)))
            continue
        if child not in refusals:  # one check per child, not per bead
            refusals[child] = harness.refusal(child, cwd, on)
        why = refusals[child]
        planned.append(Refused(name, why) if why else
                       Ready(name, bead, task_text(name, bead, shown), child))
    return planned


def launch(beads: list[str], cwd: str, given: dict[str, str], on: str | None = None,
           name: str | None = None) -> bool:
    """One herdr tab per bead via hc run, named after it, each bead's child
    from `given` and its Model: line (see plan), one printed line each:
    refused, started, launch failed, or started with the task unsent. With
    `name`, one herdr tab named `name`, for at most one bead: a team's
    reviewer, or with no bead its integrator. With `on`, the children run on
    that hc machine: --cwd must be a path there (herdr-smolvm mounts a folder
    at the same path), and the printed hints name the terminal MACHINE/name.
    Returns whether every child started and got its task."""
    if not os.environ.get("HC_TERMINAL_ID"):  # nothing could collect a report
        print("no HC_TERMINAL_ID: run hcs from a herdr tab, or, in an ECA chat, "
              "run `hcs register` first, so children can hc send you their REPORT")
        return False
    units = [(name, beads[0] if beads else None)] if name else [(bead, bead) for bead in beads]
    planned = plan(units, cwd, given, on)
    for refused in planned:
        if isinstance(refused, Refused):
            print(f"{refused.name}: refused: {refused.why}")
    to_start = [ready for ready in planned if isinstance(ready, Ready)]
    children: list[harness.Child] = py_.uniq([ready.child for ready in to_start])
    for child in children:
        if on:
            herdr.push_template(child.template(), harness.template_text(child), on)
        else:
            herdr.write_template(child.template(), harness.template_text(child))
    all_sent = len(to_start) == len(planned)
    if not to_start:
        return all_sent
    space_id = herdr.space(cwd, on)
    unsent_eca = False
    for ready in to_start:
        outcome = start_bead(ready.name, ready.bead, ready.task, ready.child, cwd, space_id, on)
        print(outcome)
        if "launch failed" in outcome or "task NOT sent" in outcome:
            all_sent = False
            unsent_eca = unsent_eca or ready.child.harness == "eca"
    if unsent_eca and (hint := harness.missing_goatbetween()):
        print(hint)
    return all_sent


# Seconds `hcs register` waits for the goatbetween to find its chat and label
# its herdr tab with it: Emacs may wait 10 s for each ECA server.
TAB_TIMEOUT = 30


def register(name: str, cwd: str, timeout: float = TAB_TIMEOUT) -> bool:
    """`hcs register`: register the ECA chat running this ($ECA_CHAT_ID)
    with herdr by giving it a herdr tab: a goatbetween named `name` (or the
    first free name after it, see free_name), with no parent, in the Herdr
    space of cwd's project (see space). Waits until the goatbetween has
    labelled its herdr tab with the chat, as ECA's module gm/eca-herdr looks
    it up for the chat's next shell command. On success prints
    registered_text, what it did; a refusal prints only why. Returns
    whether the chat has its herdr tab."""
    chat = os.environ.get("ECA_CHAT_ID")
    if not chat:
        print("not an ECA chat (no ECA_CHAT_ID): run `hcs register` from an ECA chat's shell "
              "command; a herdr tab has its HC_TERMINAL_ID already")
        return False
    if tabs := herdr.chat_tabs(chat):
        print(f"this chat already has herdr tab {tabs[0]}: its shell commands send as it")
        return False
    if hint := harness.missing_goatbetween():
        print(hint.strip())
        return False
    inherited = os.environ.get("HC_TERMINAL_ID")
    wanted, name = name, herdr.free_name(name)
    space_id = herdr.space(cwd, None)
    try:
        run = herdr.run_bg("--no-parent", "--name", name, "--cwd", cwd,
                           "--label", f"herdr.space={space_id}", "--label", f"herdr.tab=tab-{name}",
                           harness.GOATBETWEEN, "--cwd", cwd, chat)
    except HcFailed as err:
        print(f"herdr tab {name}: launch failed: {err.message}")
        return False
    terminal = run.address
    deadline = time.monotonic() + timeout
    while True:
        try:
            got: herdr.Terminal | None = herdr.get(terminal)
        except HcFailed:
            got = None
        if got is None or got.state != "live":
            print(f"herdr tab {terminal} ({name}) ended before it found this chat:\n"
                  + herdr.last_lines(terminal))
            return False
        if got.labels.get("eca.chat") == chat:
            break
        if time.monotonic() > deadline:
            print(f"herdr tab {terminal} ({name}) has not found this chat within {timeout} s; "
                  f"see `hc read {terminal}`, and `hc kill {terminal}` to give up")
            return False
        time.sleep(0.2)
    print(registered_text(chat, terminal, wanted, name, cwd, space_id))
    if inherited:  # the module would have set it empty for a chat with no herdr tab
        print(f"but this command had HC_TERMINAL_ID={inherited}, not set by ECA's module "
              "gm/eca-herdr: install it (task install:eca-module in the bagatelle repo), "
              "or the chat's hc commands will not send as this herdr tab")
    return True


def registered_text(chat: str, terminal: str, wanted: str, name: str, cwd: str,
                    space_id: str) -> str:
    """What `hcs register` did: this run's facts in a few terse lines, for an
    agent that has never heard of a goatbetween, with where to read more."""
    taken = f"; {wanted} was taken" if name != wanted else ""
    return "\n".join([
        f"registered ECA chat {chat}: herdr tab {terminal} ({name}{taken}), "
        f"space {space_id} (for --cwd {cwd})",
        f"- {terminal} runs {harness.GOATBETWEEN}, labelled eca.chat={chat}: "
        f"hc send {terminal} becomes a prompt in this chat",
        f"- ECA module gm/eca-herdr sets HC_TERMINAL_ID={terminal} for this chat's next "
        "shell commands: hcs launch works; REPORTs arrive as prompts once your turn ends",
        f"more: hcs --skill (ECA chats); {README}/blob/main/docs/goatbetween.md",
    ])


def finish(terminals: Iterable[str], force: bool = False,
           optional: Collection[str] = ()) -> None:
    """Close each terminal, one printed line each. Unless forced, the live
    one focused in the visible Herdr window is skipped: the user is reading
    it. A finished herdr tab gets hc rm alone (kill would only error), a gone one
    prints 'already closed'. A terminal in `optional` (a bead's reviewer)
    that hc can't find is skipped without a line."""
    for terminal in terminals:
        try:
            got: herdr.Terminal | None = herdr.get(terminal)
        except HcFailed as err:
            if terminal in optional:
                continue
            if err.kind == "not_found":
                print(f"{terminal}: already closed")
                continue
            got = None
        state = got.state if got else None
        if got and state == "live" and not force:
            here = got.address
            if "/" in terminal and "/" not in here:  # a machine's herdr tab: the view prefixes it
                here = f"{terminal.split('/')[0]}/{here}"
            if here == herdr.focused_terminal():
                print(f"{terminal}: focused (the user is reading it); skipped")
                continue
        errors = []
        for command, close in (("kill", herdr.kill), ("rm", herdr.rm)):
            if command == "kill" and state == "finished":
                continue
            try:
                close(terminal)
            except HcFailed as err:
                errors.append(f"{command}: {err.message}")
        print(f"{terminal}: " + ("; ".join(errors) if errors else "removed"))


def skill_text() -> str:
    """SKILL.md beside this script without its frontmatter: how agents are
    meant to work with hcs, one text for the skill and for hcs --skill."""
    text = cast(str, (HERE / "SKILL.md").read("utf-8"))  # str: an encoding is given
    if text.startswith("---\n"):
        text = text[text.index("\n---\n", 3) + len("\n---\n"):]
    return text.lstrip("\n")


class _Command(cli.Application):
    """An hcs command: says a usage error of its own as plumbum says its own."""

    def usage_error(self, message: str) -> int:
        """Print `message` and the help, as plumbum prints a usage error
        (see dotfiles-2f8); return the exit code, 2."""
        print(f"Error: {message}")
        print("------")
        self.help()
        return 2


ON_HELP = "run the children on this hc machine (see `hc machine ls`)"


class Hcs(_Command):
    """hcs: its help is the module's docstring."""

    PROGNAME = "hcs"
    VERSION = version("eca-herdr-goatbetween")
    DESCRIPTION = HELP
    USAGE = "    {progname} [SWITCHES] SUBCOMMAND [SWITCHES] [ARGS]...\n"

    @cli.switch("--skill", help="print how agents are meant to work with hcs, and exit")
    def skill(self) -> None:
        """Print skill_text() and exit 0, like --version (no subcommand needed)."""
        sys.stdout.write(skill_text())
        sys.exit(0)

    def main(self, *args: str) -> int:
        """Refuse no subcommand, or an unknown one."""
        if args:
            return self.usage_error(f"Unknown sub-command '{args[0]}'")
        if not self.nested_command:
            return self.usage_error("No sub-command given")
        return 0


@Hcs.subcommand("launch")
class Launch(ChildSwitches, _Command):
    """hcs launch: start the children."""

    DESCRIPTION = ("start one subagent per bead, named after it, in its own herdr tab, "
                   "and claim the bead for it")
    DESCRIPTION_MORE = (
        "Each of --harness, --model, --effort and --agent, when given, is for every bead "
        "named; else it comes from the bead's Model: line (such as 'Model: --model opus "
        "--effort medium'); else from the default. Bead ids given twice are launched once; "
        "one at least, unless --name.")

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
        unique: list[str] = py_.uniq(list(beads))
        if not self.name and not unique:
            return self.usage_error("give a BEAD, or --name NAME (the integrator has no bead)")
        if self.name and len(unique) > 1:
            return self.usage_error("--name takes at most one BEAD")
        return 0 if launch(unique, str(local.path(self.cwd)), self.given(), self.on,
                           self.name) else 1


@Hcs.subcommand("done")
class Done(_Command):
    """hcs done: close the children's herdr tabs."""

    DESCRIPTION = "kill and remove each bead's terminal, and its BEAD-reviewer if any"

    on = cli.SwitchAttr[str | None]("--on", str, argname="MACHINE",
                                    help="the machine the children run on")
    force = cli.Flag("--force", help="close the focused herdr tab too")

    def main(self, bead: str, *beads: str) -> int:
        """Close the beads' herdr tabs, each bead once."""
        unique: list[str] = py_.uniq([bead, *beads])
        reviewers = [herdr.address(f"{one}-reviewer", self.on) for one in unique]
        terminals = [terminal for one, reviewer in zip(unique, reviewers)
                     for terminal in (herdr.address(one, self.on), reviewer)]
        finish(terminals, self.force, optional=set(reviewers))
        return 0


@Hcs.subcommand("register")
class Register(_Command):
    """hcs register: give an ECA chat its herdr tab."""

    DESCRIPTION = ("run from an ECA chat: register the chat with herdr, giving it its herdr "
                   "tab, a goatbetween")

    name = cli.SwitchAttr(
        "--name", str, argname="NAME", default="orchestrator",
        help="the herdr tab's name (default orchestrator); when a live terminal has it, "
             "NAME-2, NAME-3, ...")
    cwd = cli.SwitchAttr("--cwd", str, argname="DIR", default=".",
                              help="the chat's project: picks the Herdr space (default: here)")

    def main(self) -> int:
        """Register this ECA chat."""
        return 0 if register(self.name, str(local.path(self.cwd))) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """hcs's command line: `argv` (default sys.argv), its program name first;
    returns the exit code: a CLIError is said in one line on stderr, exit 2.
    The console script hcs runs it with none."""
    argv = sys.argv if argv is None else argv
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]  # a caller's timeout can kill us any time
    try:
        _app, code = Hcs.run(list(argv), exit=False)
    except CLIError as err:
        print(f"hcs: {err}", file=sys.stderr)
        return 2
    return int(code)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
