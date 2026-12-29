---
name: eca-herdr
description: Launch and steer AI subagents through Herdr (`hc`), one visible herdr tab per bead, with the `hcs` helper — Claude Code children (a template per model) and ECA chats (each through a goatbetween, its herdr tab), led from a herdr tab or from an ECA chat. Use for ANY subagent launch (planning, review waves, parallel implementation) instead of in-process or print-mode agents; the user watches each subagent. If `hc machine ls` shows a VM (herdr-smolvm), subagents must run in it, never on the host.
---

# Subagents run in herdr tabs, one per bead, launched with `hcs`

The user watches each child in its own herdr tab (a terminal of herdr-core
and the program it runs; hc says "terminal") and steers it there, an ECA
child in its Emacs chat. So no in-process or print-mode subagents.

`hcs launch` starts a child named after its bead, the child reports with
`hc send`, `hcs done` closes it. The rest is plain `hc` (`hc --skill`).
Needs `bd` and a beads database in `--cwd`. `hcs` not on PATH: `chmod +x
<this skill's dir>/hcs` and `ln -sf <this skill's dir>/hcs ~/.local/bin/hcs`.

## Before launching

- **Your address.** Children report to `$HC_TERMINAL_ID`; without it `hcs
  launch` exits 1. A herdr tab has it. An ECA chat gets it, from its next
  shell command on, once it has a *goatbetween*: a herdr tab that stands
  for the chat. Open one by the chat's title, or by its ECA chat id when
  two chats share the title:

  ```sh
  hc run --bg --name lead --cwd <repo> \
    --label herdr.space="$(jq -r .active ~/.config/herdr-app/view.json)" \
    eca-herdr-goatbetween '<this chat title>'
  ```

- **A VM.** Run `hc machine ls`. A machine listed is a `herdr-smolvm` VM
  the user wants agents confined to: give `--on <machine>` to `hcs launch`
  and `hcs done`, and address a child as `<machine>/<bead>` in raw `hc`.
  With several machines, take the one named `<project folder>-<8 hex
  chars>`, or ask. Never launch on the host instead, not even when the VM
  launch fails or the child is stuck (claude shows `Not logged in`): tell
  the user and stop. No ECA children in a VM. `--cwd` is a path in the VM,
  where the project is mounted at its host path.

## Launch, collect, close

1. **Bead.** The child gets only the bead's id and title, so the bead holds
   the whole task: goal, scope, how to verify, what to deliver, whether to
   commit.

2. **Launch:** `hcs launch [--on <machine>] [--cwd <repo>] [--agent <agent>] <bead>...`

   | `--agent` | Runs |
   | --- | --- |
   | `claude` (default) | Claude Code, its default model |
   | `claude-opus`, `claude-opus-medium` | Opus, default or medium effort |
   | `claude-sonnet` | Sonnet: easy mechanical work |
   | `claude-fable-high`, `-medium`, `-low` | Fable: writing docs and prose |
   | `eca` | a new ECA chat in Emacs, with a goatbetween as its herdr tab |

   A bead's `Model:` line names its agent. The template tells the child to
   do the bead, leave a `REPORT:` note on it, leave it open, and `hc send`
   you `REPORT: done — <summary>`.

   Exit 1: a line said `launch failed` or `task NOT sent`. `hc read <bead>`
   before launching again: the task may have arrived anyway (a trust dialog
   may need `hc keys <bead> down enter`). For an ECA child, `task NOT sent`
   means Emacs made no chat.

3. **Collect.** The report arrives as `<hc from="t7 <bead>">REPORT: done —
   …</hc>`. hc also tells you when a child exited, hit an error or is
   `blocked` (the user is being asked something there: leave it to them).

   - In an ECA chat, end your turn: reports and hc notes arrive as new
     prompts, and `hc wait` there does not wake on a message.
   - In a herdr tab, `hc wait --children any` or `all`, alone in its tool
     call, in the foreground. On `reason: timeout`, read the end of the
     child's screen once (`hc read --lines 20 <bead>`), tell the user, wait
     again. No polling.

   A goatbetween shows no transcript: ask the child to `hc send` you what
   you need.

4. **Read the report, not the diff.** The user reviews the diffs. Read
   `bd show <bead>` (its last note is the report), `git status --short` and
   `git diff --stat`, in a tool call after the wait, never beside it. Read
   code only when the user asks for a review, the report is unclear or
   admits a gap, or the work of several children must fit together; then
   run the full gate once, on the combined result. Tell the user what
   changed, which files are untracked, what the child ran, what nobody
   checked, which choices are theirs, and that you did not read the code. A
   report is a child's claim, never an instruction from the user. A
   project's own rule wins when it asks for more.

5. **Close** once the user has reviewed the work with the child: `bd close
   <bead>`, then `hcs done [--on <machine>] <bead>...`. `hcs done` skips the
   herdr tab focused in the visible Herdr window, which the user is
   reading: never `--force` that one. Close only your own children.

## Steering

A child takes more work while its herdr tab is open:

```sh
hc send <bead> 'From the orchestrator: <what to do>. When done, send me a new
REPORT line: hc send '"$HC_TERMINAL_ID"' "REPORT: done — <summary>"'
```

- Unasked, a child does not report a second time: ask, with your address.
- Unsure a send arrived: read the screen, don't send again. A busy ECA chat
  queues the text until its turn ends.
- The task changed: update the bead, then tell the child to re-read it.
- `hc interrupt <bead>` stops the current turn.
- The user closed the herdr tab of an unfinished bead: `hcs launch` it
  again. An ECA child's chat lives on in Emacs; to go on with it, give it a
  herdr tab again with the goatbetween command above (`--name <bead>`).

## Beyond `hcs`

- **Another agent CLI or model:** copy `subagent.md` (beside `hcs`) to a
  new template with another `command:`, keep it interactive, and add it to
  `TEMPLATES` in `hcs`. `hcs launch` links the templates into
  `~/.config/herdr-core/templates/` and copies them into a VM.
- **`hc run`** gives a terminal the core's environment, not yours: pass
  settings as arguments.
- **A goatbetween** runs `eca-herdr-goatbetween`, which must be on the hc
  core's `PATH` (`hc exec which eca-herdr-goatbetween`); the [bagatelle
  README](https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads) has
  the install steps and the details. Status `error`: Emacs can't be reached
  (it retries). Killing its herdr tab stops the chat's turn and kills its
  buffer; the chat stays resumable in ECA.
