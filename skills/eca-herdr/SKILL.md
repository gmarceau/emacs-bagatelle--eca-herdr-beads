---
name: eca-herdr
description: Launch and steer subagents with `hcs`, one visible herdr tab per bead — Claude Code children or ECA chats, led from a herdr tab or an ECA chat. Use for ANY subagent launch, instead of in-process or print-mode agents.
---

# Subagents run in herdr tabs, one per bead, launched with `hcs`

## Background

herdr-core (`hc`) runs agents in terminals that stay alive, here called
herdr tabs. The user can open any of them to watch its agent and type to
it. The agents send each other messages, start children and wait on them.

An ECA chat is an Emacs buffer, not a terminal, so herdr-core does not see
it. A *goatbetween* makes the chat appear in herdr-core as one more agent,
which works with the others through `hc` in the normal way. It is a herdr
tab of the chat's own:

- `hc ls` lists it, with the chat's state (working, blocked, idle);
- `hc send` to it reaches the chat as its next prompt, and `hc wait` and
  `hc interrupt` act on the chat's turn;
- the chat's own `hc` commands go out as that herdr tab (ECA's
  `gm/eca-herdr` module does this), so the chat sends, starts children and
  gets their reports like any agent.

Why: the user wants to watch and steer every subagent, which an in-process
subagent does not allow, and wants ECA chats and terminal agents such as
Claude Code to work together in one way. `hcs` adds the last piece: one
child per bead, so each task is written down and each report has a place.

## Using it

`hcs` is a small helper over `hc`. Read `hc --skill` and `hcs --help`
first.

- `hcs launch <bead>...` starts one child per bead, each in a herdr tab (an
  hc terminal) named after its bead, where the user watches and steers it.
  The child gets only its name and the bead's id and title, so the bead
  holds the whole task. Once the child's herdr tab has started, `hcs` claims the bead for
  it (`bd update --claim`); a claim that failed is said on its own line,
  after the started ones, and `hcs` exits 1.
  Its template asks it to leave a `REPORT:` note on the bead, leave
  the bead open, and `hc send` you `REPORT: done — <summary>`. Given more
  work later, it reports again only if you ask.
- `hcs done <bead>...` closes them, and each one's `<bead>-reviewer`. It skips the herdr tab focused in the
  visible Herdr window, which the user is reading: never `--force` that one.
- `hcs resume <bead> [message]` brings back a bead's child after its herdr
  tab was closed (by `hcs done` or by the user), with its context: its saved
  session, in a new herdr tab named after the bead, its parent you. It gets
  `message` (by default, to wait for the user) and is told to `hc send` its
  next `REPORT:` to you. Use it when the user has comments on a child's work,
  instead of launching a new child that knows nothing. It refuses, saying
  why, when the bead's herdr tab is live (`hc send` it instead) or no session
  is found; bead authors only, on the host only (no `--on`). It finds the
  session by a hack, the latest saved transcript that starts with the bead's
  task: give the `--cwd` the child was launched with.
- `hcs register`, run from an ECA chat, gives the chat its herdr tab so it
  can lead: see [ECA chats](#eca-chats).
- It needs `bd` and a beads database in `--cwd`. `hcs` comes with the
  goatbetween's uv tool (`eca-herdr-goatbetween`), not with this skill.

## Choosing the child

`hcs launch` takes what each child runs as options:

| Option | Means |
| --- | --- |
| `--harness claude` (default) | Claude Code |
| `--harness eca` | a new ECA chat in Emacs, with a goatbetween as its herdr tab |
| `--model M` | its model: `opus`, `sonnet`, `fable`, a full name; for ECA, one its session offers |
| `--effort E` | Claude Code only: `low`, `medium`, `high`, `xhigh`, `max` |
| `--agent A` | its agent: one of Claude Code's (`~/.claude/agents/`, the project's `.claude/agents/`, a plugin's as `PLUGIN:NAME`) or of the ECA session |

A `Model:` line in a bead's description gives these options for its
child, such as `Model: --model opus --effort medium`, so one `hcs launch`
can start different children. `hcs` reads the description only: a line
that starts with `Model:` in the design, notes or comments is prose to it.
Each option comes from, in this order:

1. the command line, for every bead named;
2. else the bead's `Model:` line;
3. else the harness's default (`--harness claude`).

So `hcs launch --effort low` keeps the line's `--model`. A `Model:` line
that is not these options alone, such as an old `Model: Opus.`, refuses its
bead with a message that quotes it; so do two `Model:` lines in the
description that differ.
`hcs` checks each bead's choices before it starts any tab: `--agent`, and
ECA's `--model`, against what the harness has, saying what there is when one
is not found. A bead that bd can't show is refused too: its `Model:` line
is unknown. A refused bead is not started, the others are, and `hcs`
exits 1. The line printed for a started bead says what it runs, as it
starts: `b1: started t5 as claude --model opus --effort medium`. What
failed for a bead comes after those lines, one line each (`b2: refused:
...`, `b1: task NOT sent (...)`, `b1: bead NOT claimed: ...`), and `hcs`
exits 1; `hcs done` too, when a kill or rm failed. A failure `hcs` cannot
go on from, such as hc down or the Herdr layout unreadable, is one line on
stderr and exit 2: tell the user. A usage error is said on stderr too, exit
2, with the command whose help says how to call it: `hcs launch: error:
...`, then `see hcs launch --help`.

Every child gets the same prelude,
`prelude.md` beside this file; `hcs launch` writes the template where hc reads
it, named after the options (`subagent-claude-opus-medium`).

## A team

For a team run by the skill team-of-n-agents, name the agents as it does
and start the others with `--name`:

```sh
hcs launch --name integrator               # no bead: requests come by hc send
hcs launch b1                              # the author, as above
hcs launch --name b1-reviewer --cwd <b1's worktree> b1   # its reviewer
```

`--name` takes at most one bead and claims it only when the name is the
bead's id, so a reviewer never claims its author's bead. The name is in the
child's task, and the prelude, the same for every child, points it to the
team. Agents on one machine reach each other by name, so the whole team
runs on one machine: the VM, when there is one (below), the integrator
too. A machine's agents can only reach the host's terminals that started
work there, such as yours.

## A VM

Run `hc machine ls` before launching. A machine listed is a `herdr-smolvm`
VM the user wants agents confined to: give `--on <machine>` to `hcs launch`
and `hcs done` (`hcs resume` refuses it, for now), for every member of a team. With several, take the one named `<project folder>-<8 hex
chars>`, or ask. Never launch on the host instead, not even when the VM
launch fails or the child is stuck: tell the user and stop.

## ECA chats

The bagatelle repo's
[docs/goatbetween.md](https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads/blob/main/docs/goatbetween.md)
has the details of the goatbetween.

- **Leading from an ECA chat.** In a herdr tab you already have an address
  (`$HC_TERMINAL_ID`). In an ECA chat you get one with a goatbetween: run
  `hcs register` once, from the project. It opens the goatbetween as a herdr tab
  named `orchestrator` (or `orchestrator-2`, ... when taken; `--name` to choose),
  returns once your next shell command has `$HC_TERMINAL_ID`, and prints
  what it did: the tab's name, terminal and space, and what works now.

  To collect, end your turn: reports arrive as new prompts, and `hc wait`
  does not wake on a message in an ECA chat.
- **An ECA child** (`--harness eca`, never in a VM). Its goatbetween shows no
  transcript: ask the child to `hc send` you what you need. A busy chat
  queues a send until its turn ends. Killing the goatbetween closes the
  chat's buffer, but ECA keeps the chat: `hc run --bg --name <bead>
  eca-herdr-goatbetween <its chat id>` gives it a herdr tab again.
