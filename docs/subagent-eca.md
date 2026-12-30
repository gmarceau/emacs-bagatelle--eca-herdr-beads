# ECA subagents: hcs and the subagent-eca template

An agent launches an ECA chat as a subagent in a herdr tab, with one
command. This page covers the pieces: `eca-herdr-goatbetween --new`, the
herdr-core template `subagent-eca`, and `hcs`, installed with the
goatbetween (`goatbetween/src/eca_herdr_goatbetween/hcs.py`, its
command line, beside `herdr.py`, `bd.py` and `harness.py`, which raise
the errors of `errors.py`; its timeouts are settings, in `config/`), which writes the
template from the `eca-herdr` skill's `prelude.md`
(`skills/eca-herdr/`).

## A new chat: --new

`eca-herdr-goatbetween --new` (instead of a CHAT) always creates a new
chat, in the session whose workspace holds `--cwd`. The chat is
untitled.

`--model` and `--agent` pick the chat's model and agent among those the
session offers. With one the session does not offer, the
[goatbetween](goatbetween.md) exits 1 and makes no chat. Given with a
CHAT, they make it exit 1 too, before it looks for the chat.

## The template

The herdr-core template `subagent-eca` runs `eca-herdr-goatbetween
--new` from the hc core's `PATH` (see
[install-eca-herdr.md](install-eca-herdr.md)). Its body is the subagent
protocol, the skill's `prelude.md`, the same as in the Claude
templates.

`hcs launch` writes its templates into
`~/.config/herdr-core/templates/` itself, at each launch that starts a
child; with `--on`, it writes them on that machine instead. With a model
or an agent, the template is named `subagent-eca-<model>`,
`subagent-eca-agent-<agent>` or `subagent-eca-<model>-agent-<agent>`;
in these names, characters other than letters, digits and dots become
`-`.

One `hc run` from the caller's own herdr tab starts the subagent and
gives it its task (`hcs launch --harness eca` runs the same, with the
labels of the herdr space and tab added):

```sh
hc run --bg --name w1 --cwd <repo> subagent-eca $'Your name: w1\nBead: <bead id>: <title>'
```

## How the task reaches the chat

hc types a template's body and task into the herdr tab as its first
message, but only once the tab has reported its status. The goatbetween
reports nothing until it has its chat (and its `eca.chat` label), or an
error. The task therefore waits for the chat, and reaches it in the
envelope that names the caller:

```text
<hc from="t3 lead" reach="hc send t3 when done or stuck">…</hc>
```

The chat then knows whom to report to. It ends with `hc send t3 'REPORT:
done — …'`, which reaches the caller as `<hc from="t5 w1">REPORT: done —
…</hc>` (see [the chat sends as its herdr tab](eca-module.md)).

## When the chat is not created

The chat is not created when no ECA session holds `--cwd`, when Emacs
fails, and when Emacs gives no answer within 10 seconds. The goatbetween
then exits 1 before it reports, and hc does not send the task:

- `hc run` answers `"first_message": {"sent": false, "reason": "it
  exited before it was ready"}`, and `hc read w1` shows why.
- A herdr tab that has not reported within 60 seconds gets the same,
  with another reason. A new chat's herdr tab reports or exits well
  before that.
- `hc run` exits 0 in both cases: check `first_message.sent`. `hcs
  launch` does, and exits 1.

## hcs

| Command | What it does |
| --- | --- |
| `hcs launch` | Starts one subagent per bead, named after it, in its own herdr tab, and claims the bead for it. With `--name`, it starts a team's reviewer (`<bead>-reviewer`) or its integrator (`integrator`, with no bead), for the skill team-of-n-agents |
| `hcs done <bead>` | Kills and removes the bead's herdr tab, and the bead's reviewer too |
| `hcs resume <bead> [message]` | Brings back the bead's child after its herdr tab was closed: its saved session (Claude Code's, or the ECA chat), in a new herdr tab named after the bead, sends it the message, and makes you its parent. Refused when the bead's herdr tab is live or no session is found. It finds the session by a hack, to be replaced: the latest saved transcript whose first message is the bead's task |
| `hcs register` | Run from an ECA chat, registers the chat with herdr by giving it a herdr tab, so it can lead children. Prints what it did and what works now |
| `hcs --skill` | Prints how agents are meant to use it |

The [install steps](install-eca-herdr.md) put `hcs` on your `PATH`.
