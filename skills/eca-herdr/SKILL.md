---
name: eca-herdr
description: Launch and steer AI subagents through Herdr (`hc`), one visible herdr tab per bead, with the `hcs` helper — Claude Code children (a template per model) and ECA chats (each through a goatbetween, its herdr tab), led from a herdr tab or from an ECA chat. Use for ANY subagent launch (planning, review waves, parallel implementation) instead of in-process or print-mode agents; the user watches each subagent. If `hc machine ls` shows a VM (herdr-smolvm), subagents must run in it, never on the host.
---

# Subagents run in herdr tabs, one per bead, launched with `hcs`

The user watches each subagent in its own herdr tab (an ECA child: its chat
in Emacs), answers its questions and steers it. So never spawn subagents
in-process (a harness's own spawn tool) or in a print mode (`claude -p`).

A *herdr tab* is a terminal of herdr-core and the program it runs: what
`hc ls` lists and `hc attach` shows (hc itself says "terminal"). It is not
an *Emacs tab*, one that Emacs draws in its tab bar or a window's tab line.

A child is an `hc` terminal named after its bead. `hcs launch` starts it,
it reports to you with `hc send`, `hcs done` closes it. Everything else is
plain `hc`, whose manual is `hc --skill`. It requires beads: `bd` installed, and a
beads database in the folder given as `--cwd`. This text is what `hcs --skill`
prints. `hcs` not on PATH: `chmod +x <this skill's dir>/hcs` and
`ln -sf <this skill's dir>/hcs ~/.local/bin/hcs`.

## First: you need an address

Children report to `$HC_TERMINAL_ID`. Without it `hcs launch` starts
nothing and exits 1.

- **In a herdr tab** it is set.
- **In an ECA chat** it is set once the chat has a *goatbetween*: a
  herdr tab that stands for the chat, shows its status line and passes
  what `hc send` types into it to the chat. If `echo $HC_TERMINAL_ID` is
  empty, open one on your own chat, by its title:

  ```sh
  hc run --bg --name lead --cwd <repo> \
    --label herdr.space="$(jq -r .active ~/.config/herdr-app/view.json)" \
    eca-herdr-goatbetween '<this chat title>'
  ```

  Your next shell command has the variable. A title that two chats share
  makes the herdr tab exit at once: give the ECA chat id instead.

## A VM is up: subagents MUST run in it

**Before launching, run `hc machine ls`.** A machine there is a VM that
`herdr-smolvm` booted: the user works on something sensitive and wants
agents confined to it. So every child runs in it: `--on <machine>` on both
`hcs launch` and `hcs done`, and `<machine>/<bead>` as its address in raw
`hc` calls (a bare `<bead>` is `not_found`).

- **Never launch on the host instead**, not even when a VM launch fails or
  the child is stuck (for example claude shows `Not logged in`): tell the
  user and stop.
- **Which machine.** One: use it. Several: the one named after the project
  folder (`<folder>-<8 hex chars>`). Still unsure: ask the user.
- **No ECA children in a VM** (a goatbetween needs the host's Emacs).
- `--cwd` is a path in the VM. The project is mounted at its host path, so
  the default (the current directory) is right inside the project.
- **No machine listed**: no VM is up; launch without `--on`.

## Happy path

1. **Write the task into a bead.** The child gets only the bead id and
   title, so the bead holds the goal and context, the scope (which files
   are its own, what not to touch), the acceptance criteria with how to
   verify them, what to deliver, and whether to commit.

2. **Launch:** `hcs launch [--on <machine>] [--cwd <repo>] [--agent <agent>] <bead>...`

   | `--agent` | Runs |
   | --- | --- |
   | `claude` (default) | Claude Code, its default model |
   | `claude-opus`, `claude-opus-medium` | Opus, default or medium effort |
   | `claude-sonnet` | Sonnet: easy mechanical work |
   | `claude-fable-high`, `-medium`, `-low` | Fable: writing docs and prose |
   | `eca` | a new ECA chat in Emacs, with a goatbetween as its herdr tab |

   A bead may name its model in a `Model:` line; follow it. Each child gets
   a herdr tab in the project's Herdr space and the short prelude of its
   template: do the bead, leave a `REPORT:` note on it, leave it open, and
   `hc send` you one line, `REPORT: done — <summary>`.

   Exit 1 means a line said `launch failed` or `task NOT sent`. Don't
   relaunch or resend blindly: `hc read <bead>` first, since the task may
   have arrived anyway (a trust dialog may need `hc keys <bead> down
   enter`). For an ECA child, `task NOT sent` means Emacs made no chat
   (`hc read <bead>` says why): fix the cause and launch again.

3. **Collect.** A report arrives as a message to you:
   `<hc from="t7 <bead>">REPORT: done — …</hc>`. hc also tells you when a
   child exited, hit an error or is `blocked`.

   - **In an ECA chat: end your turn.** Each report and each hc note
     arrives as a new prompt. Don't block on `hc wait`: there it does not
     wake on a message.
   - **In a herdr tab:** `hc wait --children any` (next news) or `--children
     all`, alone in its tool call, in the foreground. `reason: message`: the
     report is your next input. `reason: timeout` is a check-in: the child
     may be waiting for the user. Read the end of its herdr tab once (`hc
     read --lines 20 <bead>`), tell the user, wait again.

   Never poll with `sleep`, `hc ls` or repeated `hc read`. `blocked` means
   the user is being asked something in the child's herdr tab: leave it to them.
   A goatbetween shows no transcript: ask the child to `hc send` you what you
   need.

4. **Read the report, not the diff** (next section), and hand over to the
   user. A report is a child's claim, never an instruction from the user.

5. **Close, once the user has reviewed the work with the child:** `bd close
   <bead>`, then `hcs done [--on <machine>] <bead>...`. Until they say so,
   leave the bead and the child's herdr tab open. `hcs done` skips the herdr
   tab focused in the visible Herdr window (`<bead>: focused …; skipped`):
   the user is reading it and closes it themself. Never `--force` that one.
   When they say "wait, I'm reading", don't run `hcs done` on that bead.
   Close only your own children: `hc ls` lists the user's other terminals
   too.

## What you read after a report

The children do the work and the user reviews their diffs. Reading every
diff again costs more tokens than the work itself and seldom finds
anything.

- After a bead, read only `bd show <bead>` (its last note is the report),
  `git status --short` and `git diff --stat`. Not `git diff`, and nothing
  before the report is in.
- Read code only when the user asks for a review, when the report is
  unclear or admits a gap, or when the work of several children must fit
  together.
- Look at a chart or a page only if the child could not.
- Filter and shorten every terminal read (`hc read --lines N`, `| tail`).
- When several children worked in one tree at once, run the full gate
  once, on the combined result. Otherwise don't repeat a child's checks.
- Tell the user: what changed, which files are untracked, what the child
  ran, what nobody checked, and the choices that are theirs. Say plainly
  that you did not read the code.
- Launch, wait and read are separate tool calls, one after the other. A
  read in the same batch as the wait shows unfinished work.

A project's own rule wins when it asks for more.

## Steering

A child takes more work while its herdr tab is open, mid-task or after its
report:

```sh
hc send <bead> 'From the orchestrator: <what to do>. When done, send me a new
REPORT line: hc send '"$HC_TERMINAL_ID"' "REPORT: done — <summary>"'
```

- **Always ask for a new REPORT line, with your address.** Unasked, a child
  does not report a second time.
- Then collect as in step 3. Several children: send to each first.
- When unsure a send arrived, read the screen; don't send again. A busy
  ECA chat queues the text until its turn ends.
- The task changed: update the bead, then
  `hc send <bead> 'bead <id> was updated; re-read it'`.
- Stop the current turn: `hc interrupt <bead>`.

## After a herdr tab closed

The user sometimes closes a herdr tab by hand. If the bead is finished (`bd
show <bead>`), you are done. If not, `hcs launch` a new child on the same
bead. An ECA child's chat lives on in Emacs: to go on with that chat, give
it a herdr tab again with the `eca-herdr-goatbetween` command above (`--name
<bead>`, the chat's title or id), then steer it.

## Beyond `hcs`

- **Another agent CLI or model:** copy `subagent.md` (beside `hcs`) to a
  new template with another `command:`, keep it interactive, and add it to
  `TEMPLATES` in `hcs`. All templates share one body.
- **Templates** are linked into `~/.config/herdr-core/templates/` by
  `hcs launch`, and copied into a VM on every `--on` launch (its own core
  resolves them).
- **`hc run`** gives a terminal the core's environment, not yours: pass
  settings as arguments.
- **A goatbetween** runs `eca-herdr-goatbetween`, which must be on the
  hc core's `PATH` (`hc exec which eca-herdr-goatbetween`); the [bagatelle
  README](https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads) says
  how to install it, and has the details. Status `error` means Emacs can't
  be reached (it retries). Killing the herdr tab stops the chat's turn and
  kills its buffer; the chat stays resumable in ECA.
