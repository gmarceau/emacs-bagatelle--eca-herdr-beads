"""The harnesses a child runs, Claude Code and ECA: what a child runs, its
hc template, and what each harness offers it."""
import base64
import dataclasses
import re
import shlex
from collections.abc import Sequence
from typing import cast

from plumbum import local

from eca_herdr_goatbetween import herdr
from eca_herdr_goatbetween.chat import Chats, Choices
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.errors import HarnessError

HARNESSES = ("claude", "eca")

ONE_BEAD = "that does one bead (task = its name, the bead id and title)"


# prelude.md and resume.md ship beside this module: in the package, links
# to the skill's own files in skills/eca-herdr/, which the build copies in.
HERE = local.path(__file__).dirname

# The program an ECA child's herdr tab runs, found on the hc core's PATH.
GOATBETWEEN = "eca-herdr-goatbetween"



EFFORTS = ("low", "medium", "high", "xhigh", "max")

# The label `hcs resume` gives a resumed child's herdr tab: the id of the
# session to resume (Claude's session id, ECA's chat id). A template's
# command is fixed, so the resume template's command reads it back.
RESUME_LABEL = "hcs.resume"
# The shell words of that id, read with hc get in the herdr tab: hc sets a
# terminal's labels before its command starts.
RESUMED_ID = ('"$(hc get \"$HC_TERMINAL_ID\" --json | sed -n '
              f"'s/.*\"{re.escape(RESUME_LABEL)}\":\"\\([^\"]*\\)\".*/\\1/p')\"")


@dataclasses.dataclass(frozen=True)
class Child:
    """What runs in each child's herdr tab: a harness (claude or eca) and the
    model, effort and agent asked for, each empty for the harness's default."""
    harness: str = "claude"
    model: str = ""
    effort: str = ""
    agent: str = ""

    def template(self) -> str:
        """The hc template's name (`hc run NAME`), made of the choices:
        subagent-claude, subagent-claude-opus-medium, subagent-eca-agent-plan."""
        parts = [self.harness, self.model, self.effort] + (["agent", self.agent] if self.agent else [])
        return "subagent-" + "-".join(re.sub(r"[^A-Za-z0-9.]+", "-", part) for part in parts if part)

    def chosen(self) -> list[tuple[str, str]]:
        """The model, effort and agent given, by name: [('model', 'opus')]."""
        return [(flag, value) for flag, value in
                (("model", self.model), ("effort", self.effort), ("agent", self.agent)) if value]

    def flags(self) -> list[str]:
        """The model, effort and agent given, as shell words: ['--model opus']."""
        return [f"--{flag} {shlex.quote(value)}" for flag, value in self.chosen()]

    def command(self) -> str:
        """The shell command line the child's herdr tab runs."""
        program = ("claude --permission-mode auto" if self.harness == "claude"
                   else f"{GOATBETWEEN} --new")
        return " ".join([program, *self.flags()])

    def resumed_description(self) -> str:
        """The resume template's description: what it runs, then its task."""
        listed = ", ".join(f"{flag} {value}" for flag, value in self.chosen())
        what = (f"Claude Code subagent ({listed})" if listed and self.harness == "claude" else
                "Claude Code subagent" if self.harness == "claude" else "ECA chat")
        return (f"{what} resumed on the session its {RESUME_LABEL} label names "
                "(task = a message from whoever resumed it)")

    def resume_template(self) -> str:
        """The hc template's name that resumes such a child: subagent-claude-opus-resume."""
        return f"{self.template()}-resume"

    def resume_command(self) -> str:
        """The shell command line the resumed child's herdr tab runs: Claude
        Code on the session RESUME_LABEL names, with the model, effort and
        agent given; or the goatbetween on that ECA chat, which keeps its own
        model and agent."""
        if self.harness == "claude":
            return " ".join(["claude --permission-mode auto", *self.flags(), "--resume",
                             RESUMED_ID])
        return f"{GOATBETWEEN} {RESUMED_ID}"

    def __str__(self) -> str:
        """What hcs says the child runs, as hcs options: 'claude --model opus'."""
        return " ".join([self.harness, *self.flags()])

    def description(self) -> str:
        listed = ", ".join(f"{flag} {value}" for flag, value in self.chosen())
        chosen = f" ({listed})" if listed else ""
        if self.harness == "claude":
            return f"Claude Code subagent{chosen} {ONE_BEAD}"
        return (f"ECA chat as a herdr subagent, in a goatbetween (its herdr tab) on a new "
                f"chat{chosen}. Task: its name, '<bead id>: <title>'")


def template_text(child: Child) -> str:
    """The hc template file of `child`: its frontmatter, then prelude.md beside
    this script, the same body for every child."""
    prelude = cast(str, (HERE / "prelude.md").read("utf-8"))  # str: an encoding is given
    return (f"---\nname: {child.template()}\ndescription: {child.description()}\n"
            f"command: {child.command()}\n---\n{prelude}")


def resume_template_text(child: Child) -> str:
    """The hc template file that resumes `child` (see Child.resume_command):
    its frontmatter, then resume.md beside this script."""
    body = cast(str, (HERE / "resume.md").read("utf-8"))  # str: an encoding is given
    return (f"---\nname: {child.resume_template()}\n"
            f"description: {child.resumed_description()}\n"
            f"command: {child.resume_command()}\n---\n{body}")


# Lists, one name a line, the Claude Code agents of the machine's home and of
# the project $1: each agent file's name:, a plugin's as PLUGIN:NAME (plugins
# are in ~/.claude/plugins/cache/MARKETPLACE/PLUGIN/VERSION/).
CLAUDE_AGENTS_SH = r"""
names() { for f in "$1"/*.md; do [ -f "$f" ] && sed -n '/^name:/{s/^name:[[:space:]]*//p;q;}' "$f"; done; }
names "$HOME/.claude/agents"
names "$1/.claude/agents"
for d in "$HOME"/.claude/plugins/cache/*/*/*/agents; do
  plugin=$(basename "$(dirname "$(dirname "$d")")")
  names "$d" | sed "s/^/$plugin:/"
done
true
"""


def claude_agents(cwd: str, on: str | None) -> list[str]:
    """The Claude Code agents a child working in cwd on the machine can be
    (see CLAUDE_AGENTS_SH), read there with hc exec. Raises HcFailed when hc
    can't run the listing, HarnessError when the listing fails."""
    ran = herdr.exec_on(on, "sh", "-c", CLAUDE_AGENTS_SH, "sh", cwd)
    if ran.code != 0:
        raise HarnessError(f"the listing of Claude Code's agents exited {ran.code}")
    text = base64.b64decode(ran.stdout).decode()
    return sorted({line.strip().strip("'\"") for line in text.splitlines() if line.strip()})


def eca_choices(cwd: str, emacs: Emacs) -> Choices:
    """The models and agents ECA's session for cwd offers a new chat, asked of
    `emacs` (gm/bagatelle-goatbetween-choices). ChatError, EmacsError and
    plumbum's CommandNotFound go to the caller."""
    return Chats(emacs).call(Choices, "choices", cwd)


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance between strings a and b."""
    row = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, char_b in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (char_a != char_b))
    return row[-1]


def close_to(value: str, known: Sequence[str]) -> str:
    """What to show of `known` for a `value` not in it: all of a short list
    (10 or fewer); else up to 10 names holding `value` (case ignored), else
    the 5 nearest by edit distance, with how many there are in all."""
    if len(known) <= 10:
        return ", ".join(known) or "none"
    holding = [name for name in known if value.lower() in name.lower()][:10]
    close = holding or sorted(known, key=lambda name: edit_distance(value, name))[:5]
    return f"{', '.join(close)} (closest of {len(known)})"


def check(child: Child, cwd: str, on: str | None, emacs: Emacs) -> None:
    """Check what can be checked before any herdr tab starts: Claude's agent,
    ECA's model and agent (asked of `emacs`). Raises HarnessError, saying
    why, when `child` can't be started; what fails while asking goes to the
    caller."""
    if child.harness == "eca":
        if on:  # a goatbetween needs the host's Emacs
            raise HarnessError("no ECA children on a machine: use --harness claude")
        if child.effort:
            raise HarnessError("no --effort with --harness eca: ECA's variants differ per model")
        if not (child.model or child.agent):
            return
        choices = eca_choices(cwd, emacs)
        for flag, value, known in (("model", child.model, choices.models),
                                   ("agent", child.agent, choices.agents)):
            if value and value not in known:
                raise HarnessError(f"no ECA {flag} {value}; ECA's session for {cwd} has: "
                                   f"{close_to(value, known)}")
        return
    if child.agent:
        known = claude_agents(cwd, on)
        if child.agent not in known:
            where = f" on {on}" if on else ""
            raise HarnessError(f"no Claude Code agent {child.agent}{where}; there are: "
                               f"{close_to(child.agent, known)}")


def goatbetween_on_path() -> bool:
    """Whether the hc core finds the goatbetween on its PATH (hc exec runs
    with the core's environment, as the template's command does). HcFailed
    when hc can't say."""
    return herdr.exec_on(None, "which", GOATBETWEEN).code == 0
