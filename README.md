# emacs-bagatelle--eca-herdr-beads

A *bagatelle* is a short, light piece of music, often a variation on
someone else's tune. This repo is one: my own tuning of, and glue between,
the tools in its name. It is not the official repo of any of them, and it
does not re-implement them. The part after `--` names the tools it touches.

The Emacs package is `bagatelle--eca-herdr-beads`. With it:

- [A bead id anywhere in Emacs is something you can act on](#bead-ids).
- [An ECA chat can rewrite a region as pseudocode](#pseudocode-from-an-eca-chat).
- [A key sends text to any agent in herdr](#send-text-to-an-agent-in-herdr).
- [An ECA chat that needs you raises a desktop notification](#notifications).
- [expand-region behaves in buffers that hide markup](#expand-region).
- [ECA chats become herdr agents](#the-goatbetween), which other agents can
  message and launch as subagents.

## The tools

- [ECA](https://github.com/editor-code-assistant/eca-emacs), the Editor
  Code Assistant, puts a chat with a coding agent in an Emacs buffer. The
  chat is rendered markdown with the markup hidden: you see `name`, and the
  backticks around it are in the buffer but invisible.
- [herdr](https://github.com/herdrdev/herdr-core) runs coding agents, such
  as Claude Code, in terminals that stay alive.
  [herdr.el](https://github.com/srnnkls/herdr.el) is its Emacs client: it
  talks to the herdr core over its socket, lists the agents, picks one
  and types into it. The Emacs package goes through herdr.el and never
  runs herdr's `hc` command itself.
- [beads](https://github.com/gastownhall/beads) is an issue tracker made
  for coding agents. Its command is `bd`. Issues ("beads") have ids such as
  `proj-ee5.10`: the project's prefix, a short hash, then child numbers.
  Agents write these ids everywhere: in chats, commit messages and notes.
- [expand-region](https://github.com/magnars/expand-region.el) grows the
  selection one step at a time: word, symbol, string, sentence, paragraph.
  Two parts below go through it.

Two things are called a tab, so the word never stands alone here. A
*herdr tab* is a terminal of herdr-core and the program it runs: what
`hc ls` lists and `hc attach` shows (hc itself says "terminal"). An
*Emacs tab* is a tab Emacs draws, in its tab bar or in a window's tab
line, such as the one ECA shows for each chat above a chat buffer.

## What it does

### Bead ids

In a local project with a beads database (a `.beads/metadata.json` in
the current directory or above it):

- `C-c f b` on an id runs `bd show` on it, wherever the id is written: an
  ECA chat, a commit message, a terminal, a source comment.
- `bd show` and `bd list` run in compilation buffers, in color, with long
  lines shown whole. Every id in that output is a button: click or `RET`
  shows that bead, so you walk from a list to a bead to its parent.
- expand-region stops on the whole id (`proj-ee5.10`) instead of jumping
  from a part of it to the whole sentence. That makes an id easy to select
  and copy out of a chat.
- Only ids with this project's issue prefix count (asked once per project
  with `bd config get issue_prefix`), so ordinary hyphenated words and
  file names do not match.
- `(thing-at-point 'gm/bagatelle-beads-id)` gives the id to your own code.

### Pseudocode from an ECA chat

Select some code and run `M-x gm/bagatelle-eca-pseudocode-replace-region`.

- It asks which open ECA chat should do the work. With `C-u`, it starts a
  new chat in the ECA session whose workspace holds the buffer's folder.
- The chat gets a request in plain words, with the selected lines in a
  file. No slash command is needed.
- The buffer is read-only while the chat works. Emacs is not blocked.
- When the chat's turn ends, the selected lines (whole lines) are replaced
  with the pseudocode, as one undo step.

[docs/pseudocode.md](docs/pseudocode.md) has what the chat is sent, and
what happens when the chat is busy, writes nothing or takes too long.

### Send text to an agent in herdr

Select some text and press `C-c e h` (`gm/bagatelle-herdr-send`). With no
region, it reads the text in the minibuffer.

- It asks which agent should get the text, with herdr.el's own picker.
  Every agent is offered: Claude Code, Codex, pi, and ECA chats (each
  through [its goatbetween](#the-goatbetween)).
- The text is sent and submitted. The agent's terminal is usually not
  shown.
- herdr.el types Claude's stash key first, to keep a draft half typed in
  Claude's prompt.
- A Claude waiting on a dialog, such as a permission question, is
  refused: typing would answer the dialog.

[docs/herdr-send.md](docs/herdr-send.md) has the rest, including when a
terminal is shown and the fix for herdr.el's pickers under
ido-completing-read+.

### Notifications

An ECA chat raises a desktop notification when a tool call waits for
your approval, when the agent asks you a question (ECA's `ask_user`
tool), and when the chat's turn ends. The body is the question, the tool
and its main argument (`shell_command: rm -rf build`), or `Finished: `
and the chat's title.

An approval or a question always notifies. For a turn end,
`gm/bagatelle-notify-on-finish` says when:

| Value | A turn end notifies |
| --- | --- |
| `off` | Never |
| `background` (the default) | When no frame of this Emacs has the keyboard focus: you are in another app |
| `hidden` | When the chat buffer is in no window of a visible frame |
| `always` | Every time |

It runs inside Emacs, from ECA's own hooks: there is nothing to set up
in ECA's `config.json`. On macOS it uses `osascript`. Other systems get
no notification until you set `gm/bagatelle-notify-function`.

[docs/notifications.md](docs/notifications.md) has the limits of each
value, and how to notify on other systems.

### expand-region

Two tweaks, for buffers that hide markup, such as ECA chats or markdown
with `markdown-hide-markup`:

- **Backtick skip.** With point on the opening backtick of `` `name` ``,
  expansion starts from the name instead of jumping to the paragraph. Not
  in Lisp modes, where `` `foo' `` is quoting.
- **Keep point.** Point stays where expand-region put it, even next to an
  invisible backtick, so the next expansion grows from the right place.

The package also binds expand-region's two commands to `M-=` and `M-+`.

## Requirements

Emacs 31.1 or later. The Install block installs expand-region, ECA and
herdr.el (which brings transient and magit-section). The other tools are
not Emacs packages; each is needed only for its own part:

- The bead commands and buttons need
  [`bd`](https://github.com/gastownhall/beads) on `exec-path`.
- The pseudocode command needs a running ECA session: `M-x eca` in the
  project. The package loads ECA only when the command runs.
- Sending to an agent needs a running
  [herdr core](https://github.com/herdrdev/herdr-core).

The package uses some ECA internals:
[docs/eca-internals.md](docs/eca-internals.md) lists them.

## Install

```elisp
(use-package expand-region :defer t)
(use-package eca :defer t)
(use-package herdr
  :vc (:url "https://github.com/srnnkls/herdr.el" :rev :newest)
  :defer t)
(use-package bagatelle--eca-herdr-beads
  :vc (:url "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"
       :rev :newest)
  :demand t)
```

Loading the file sets everything up: there is no mode to turn on.
`:demand t` makes the keys and the bead buttons work from the start.
Loading:

- binds the keys below;
- adds two compilation hooks (bead buttons and long lines in bd
  buffers);
- advises expand-region, once it loads;
- registers the goatbetween harness with herdr.el, adds a function to
  `herdr-attach-functions` and advises two herdr.el functions (see
  [docs/herdr-el.md](docs/herdr-el.md));
- advises a third herdr.el function once ido-completing-read+ loads (see
  [docs/herdr-send.md](docs/herdr-send.md)).

### ECA chats as herdr agents

To make ECA chats herdr agents, and to let coding agents launch
subagents in herdr tabs, install three more parts: the goatbetween (with
`hcs`, the command that launches them), an ECA module and the `eca-herdr`
skill.
[docs/install-eca-herdr.md](docs/install-eca-herdr.md) has the steps.

## Commands and keys

| Key | Command | What it does |
| --- | --- | --- |
| `C-c f b` | `gm/bagatelle-beads-show-bead-at-point` | `bd show` the id in the region or at point, or read one |
| `C-c f B` | `gm/bagatelle-beads-show-bead` | `bd show` an id read with completion (annotated with priority and title) |
| `C-c e h` | `gm/bagatelle-herdr-send` | Send the region, or text read in the minibuffer, to an agent in herdr (an ECA chat too) |
| | `gm/bagatelle-beads-show-beads` | `bd list`; with a prefix argument, only an epic's children |
| | `gm/bagatelle-eca-pseudocode-replace-region` | Replace the region's lines with an ECA chat's pseudocode; with `C-u`, in a new chat |
| `M-=` | `er/expand-region` (from expand-region) | Grow the selection |
| `M-+` | `er/contract-region` (from expand-region) | Shrink it back |

The keys are global and bound when the file loads. `C-c f` and `C-c e`
become prefix keys if they are not already. If one is bound to a command,
loading fails with an error that names the command and binds no key:
unbind or move that command, then load the package again. To move one of
the package's keys, bind your own after the package loads.

## Settings

All are in `M-x customize-group` for `gm/bagatelle-eca-pseudocode`,
`gm/bagatelle-beads`, `gm/bagatelle-notify` and `gm/bagatelle-goatbetween`.
Sending to herdr has no settings of its own: herdr.el's (`M-x
customize-group` for `herdr`) apply.

| Option | Default | What it is |
| --- | --- | --- |
| `gm/bagatelle-eca-pseudocode-instructions` | "Rewrite it as pseudocode: ..." | What the chat is told to do with the code |
| `gm/bagatelle-eca-pseudocode-timeout` | `1200` | Seconds to wait for the chat's turn to end |
| `gm/bagatelle-beads-program` | `"bd"` | beads' command |
| `gm/bagatelle-notify-title` | `"ECA"` | Title of the notifications |
| `gm/bagatelle-notify-sound` | `"Morse"` | macOS sound name, or nil for none |
| `gm/bagatelle-notify-body-max` | `160` | Longest body before it is cut |
| `gm/bagatelle-notify-on-finish` | `background` | When a turn end notifies: `off`, `background`, `hidden` or `always` |
| `gm/bagatelle-notify-function` | osascript on macOS, `ignore` elsewhere | Function of title, subtitle and body that shows a notification |
| `gm/bagatelle-goatbetween-display-chats` | `nil` | Whether a chat the goatbetween creates or reopens is shown in a window |
| `gm/bagatelle-goatbetween-open-timeout` | `10` | Seconds the goatbetween's attach waits for ECA's server to list or reopen a saved chat |

## The goatbetween

Each ECA chat can get a herdr tab, its *goatbetween* (a go-between, and
herdr's logo is a goat). The herdr tab shows one status line, reports the
chat's state to the herdr core, and carries what `hc send` types into it
over to the chat in Emacs. It does not render the chat. With it, an ECA
chat is an agent like any other in herdr:

- `hc send`, `hc wait`, `hc interrupt` and `hc kill` work on the chat:
  see [docs/goatbetween.md](docs/goatbetween.md), with its pages on
  [sending](docs/goatbetween-sending.md) and
  [stopping](docs/goatbetween-stopping.md).
- What the chat itself runs with `hc` goes out as its herdr tab, so
  other agents can answer it, and the exit notes of its children come
  back as prompts: see [docs/eca-module.md](docs/eca-module.md).
- Agents launch ECA chats as subagents with `hcs launch --harness eca`:
  see [docs/subagent-eca.md](docs/subagent-eca.md).
- herdr.el lists ECA chats, sends to them, starts and resumes them, and
  visits a chat's own buffer: see [docs/herdr-el.md](docs/herdr-el.md).

## Development

The tasks run with [go-task](https://taskfile.dev) (`task --list`):

| Task | What it does |
| --- | --- |
| `task test` | The tests to run all the time: fast, with nothing to set up |
| `task integration-test` | The tests to run now and then: against a throwaway hc core, Emacs daemon and ECA server |
| `task gate` | Everything to run before a merge |

[docs/development.md](docs/development.md) has the other tasks, the
layout of the files, what each kind of test covers, and how to record
the fixtures.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
