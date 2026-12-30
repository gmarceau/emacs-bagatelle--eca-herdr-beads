"""The harnesses a child runs, Claude Code and ECA: what a child runs, its
hc template, and what each harness offers it."""
import base64
import dataclasses
import json
import re
import shlex
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from eca_herdr_goatbetween import herdr

HARNESSES = ("claude", "eca")

ONE_BEAD = "that does one bead (task = its name, the bead id and title)"


# prelude.md and SKILL.md ship beside this module: in the package, links to
# the skill's own files in skills/eca-herdr/, which the build copies in.
HERE = Path(__file__).parent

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
    with open(HERE / "prelude.md") as f:
        prelude = f.read()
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
    (see CLAUDE_AGENTS_SH), read there with hc exec. Crashes when hc fails."""
    out = herdr.hc("exec", *(["--on", on] if on else []), "sh", "-c", CLAUDE_AGENTS_SH, "sh", cwd)
    if "error" in out or out.get("code") != 0:
        raise RuntimeError(f"cannot list Claude Code's agents: {out}")
    text = base64.b64decode(out.get("stdout") or "").decode()
    return sorted({line.strip().strip("'\"") for line in text.splitlines() if line.strip()})


def eca_choices(cwd: str) -> Any:
    """The models and agents ECA's session for cwd offers a new chat, asked of
    Emacs (gm/bagatelle-goatbetween-choices): {"models", "agents",
    ...}, or {"error": ...} when Emacs or ECA can't say."""
    path = '"' + cwd.replace("\\", "\\\\").replace('"', '\\"') + '"'
    try:
        out = subprocess.run(["emacsclient", "-e", f"(gm/bagatelle-goatbetween-choices {path})"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as err:
        return {"error": str(err)}
    if out.returncode != 0:
        return {"error": out.stderr.strip() or f"emacsclient exited {out.returncode}"}
    try:
        return json.loads(base64.b64decode(out.stdout.strip().strip('"')).decode())
    except ValueError:
        return {"error": f"unexpected answer from Emacs: {out.stdout.strip()!r}"}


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
        choices = eca_choices(cwd)
        if "error" in choices:
            return f"cannot ask ECA which models and agents it has: {choices['error']}"
        for flag, value, known in (("model", child.model, choices.get("models") or []),
                                   ("agent", child.agent, choices.get("agents") or [])):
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
    found = herdr.hc("exec", "which", GOATBETWEEN)
    if "error" in found or found.get("code") == 0:
        return None
    return (f"  {GOATBETWEEN} is not on the hc core's PATH, so no herdr tab can start it: "
            f"install it ({GOATBETWEEN_INSTALL}) where the core's PATH looks, "
            "or restart the core from a shell that finds it")

