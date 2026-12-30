"""The harnesses a child runs, Claude Code and ECA: what a child runs, its
hc template, and what each harness offers it."""
import base64
import dataclasses
import re
import shlex
from collections.abc import Sequence
from typing import cast

from plumbum import CommandNotFound, local

from eca_herdr_goatbetween import herdr
from eca_herdr_goatbetween.chat import ChatError, Chats, Choices
from eca_herdr_goatbetween.emacs import Emacs, EmacsError
from eca_herdr_goatbetween.errors import HarnessError, HcFailed

HARNESSES = ("claude", "eca")

ONE_BEAD = "that does one bead (task = its name, the bead id and title)"


# prelude.md ships beside this module: in the package, a link to the
# skill's own file in skills/eca-herdr/, which the build copies in.
HERE = local.path(__file__).dirname

# The program an ECA child's herdr tab runs, found on the hc core's PATH.
GOATBETWEEN = "eca-herdr-goatbetween"

GOATBETWEEN_INSTALL = ("uv tool install 'git+https://github.com/gmarceau/"
                       "emacs-bagatelle--eca-herdr-beads#subdirectory=goatbetween'")


EFFORTS = ("low", "medium", "high", "xhigh", "max")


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

    def flags(self) -> list[str]:
        """The model, effort and agent given, as shell words: ['--model opus']."""
        return [f"--{flag} {shlex.quote(value)}" for flag, value in
                (("model", self.model), ("effort", self.effort), ("agent", self.agent)) if value]

    def command(self) -> str:
        """The shell command line the child's herdr tab runs."""
        program = ("claude --permission-mode auto" if self.harness == "claude"
                   else f"{GOATBETWEEN} --new")
        return " ".join([program, *self.flags()])

    def __str__(self) -> str:
        """What hcs says the child runs, as hcs options: 'claude --model opus'."""
        return " ".join([self.harness, *self.flags()])

    def description(self) -> str:
        chosen = ", ".join(f"{flag} {value}" for flag, value in
                           (("model", self.model), ("effort", self.effort), ("agent", self.agent))
                           if value)
        chosen = f" ({chosen})" if chosen else ""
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
    (see CLAUDE_AGENTS_SH), read there with hc exec. Raises HarnessError when
    hc can't run the listing."""
    try:
        ran = herdr.exec_on(on, "sh", "-c", CLAUDE_AGENTS_SH, "sh", cwd)
    except HcFailed as err:
        raise HarnessError(f"cannot list Claude Code's agents: {err.message}") from err
    if ran.code != 0:
        raise HarnessError(f"cannot list Claude Code's agents: the listing exited {ran.code}")
    text = base64.b64decode(ran.stdout).decode()
    return sorted({line.strip().strip("'\"") for line in text.splitlines() if line.strip()})


# Seconds Emacs has to say which models and agents ECA offers.
ECA_TIMEOUT = 30.0
# The Emacs hcs asks: the default server, by the emacsclient on PATH.
EMACS = Emacs(timeout=ECA_TIMEOUT)


def eca_choices(cwd: str) -> Choices:
    """The models and agents ECA's session for cwd offers a new chat, asked of
    Emacs (gm/bagatelle-goatbetween-choices). Raises HarnessError when Emacs
    or ECA can't say."""
    try:
        return Chats(EMACS).call(Choices, "choices", cwd)
    except (ChatError, EmacsError, CommandNotFound, OSError) as err:
        raise HarnessError(str(err)) from err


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


def refusal(child: Child, cwd: str, on: str | None) -> str | None:
    """Why `child` can't be started, or None. Checks what can be checked
    before any herdr tab starts: Claude's agent, ECA's model and agent."""
    if child.harness == "eca":
        if on:  # a goatbetween needs the host's Emacs
            return "no ECA children on a machine: use --harness claude"
        if child.effort:
            return "no --effort with --harness eca: ECA's variants differ per model"
        if not (child.model or child.agent):
            return None
        try:
            choices = eca_choices(cwd)
        except HarnessError as err:
            return f"cannot ask ECA which models and agents it has: {err}"
        for flag, value, known in (("model", child.model, choices.models),
                                   ("agent", child.agent, choices.agents)):
            if value and value not in known:
                return (f"no ECA {flag} {value}; ECA's session for {cwd} has: "
                        f"{close_to(value, known)}")
        return None
    if child.agent:
        known = claude_agents(cwd, on)
        if child.agent not in known:
            where = f" on {on}" if on else ""
            return (f"no Claude Code agent {child.agent}{where}; there are: "
                    f"{close_to(child.agent, known)}")
    return None


def missing_goatbetween() -> str | None:
    """A hint when the hc core can't find the goatbetween on its PATH (hc
    exec runs with the core's environment, as the template's command does),
    else None. None too when hc itself fails: then nobody knows."""
    try:
        found = herdr.exec_on(None, "which", GOATBETWEEN)
    except HcFailed:
        return None
    if found.code == 0:
        return None
    return (f"  {GOATBETWEEN} is not on the hc core's PATH, so no herdr tab can start it: "
            f"install it ({GOATBETWEEN_INSTALL}) where the core's PATH looks, "
            "or restart the core from a shell that finds it")

