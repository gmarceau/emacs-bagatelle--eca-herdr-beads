# emacs-bagatelle--eca-herdr-beads

A *bagatelle* is a short, light piece of music, often a variation on
someone else's tune. This repo is one: my own tuning of, and glue between,
the tools in its name. It is not the official repo of any of them, and it
does not re-implement them. The part after `--` names the tools it touches.

The Emacs package is `bagatelle--eca-herdr-beads`: one main file;
`bagatelle--eca-herdr-beads-notify.el`, which the main file loads (see
"An ECA chat that waits on you"); and `bagatelle--eca-herdr-beads-herdr.el`,
which holds herdr code that no feature uses yet (see "The tools").

## The tools

- [ECA](https://github.com/editor-code-assistant/eca-emacs), the Editor
  Code Assistant, puts a chat with a coding agent in an Emacs buffer. The
  chat is rendered markdown with the markup hidden: you see `name`, and the
  backticks around it are in the buffer but invisible.
- [herdr](https://github.com/herdrdev/herdr-core) runs coding agents, such
  as Claude Code, in terminals that stay alive, each in a named tab. Its
  command `hc` lists the terminals and types text into one of them. No
  feature uses herdr right now: `bagatelle--eca-herdr-beads-herdr.el`
  keeps the code that lists and picks Claude terminals, for herdr
  features to come. The main file does not load it.
- [beads](https://github.com/gastownhall/beads) is an issue tracker made
  for coding agents. Its command is `bd`. Issues ("beads") have ids such as
  `proj-ee5.10`: the project's prefix, a short hash, then child numbers.
  Agents write these ids everywhere: in chats, commit messages and notes.
- [expand-region](https://github.com/magnars/expand-region.el) grows the
  selection one step at a time: word, symbol, string, sentence, paragraph.
  The repo name does not list it, but two parts below go through it.

## What this tunes

**A bead id anywhere in Emacs is something you can act on.** In a project
with a beads database (a `.beads/` directory above the current one):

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

**An ECA chat can rewrite a region of the buffer.** Select some code and
run `M-x gm/bagatelle-eca-pseudocode-replace-region`.

- It asks which ECA chat should do the work. The candidates are the open
  chats, shown as workspace and title (`dotfiles: Fix the tests`), so you
  can type either. It remembers the choice as the next default.
- With `C-u`, it does not ask: it starts a new chat in the ECA session
  whose workspace holds the buffer's folder. If no session does, it names
  the folder and says to start one there with `M-x eca`; it never starts
  one itself.
- The chat gets a request in plain words: a file with the selected lines,
  the buffer's file and line range, what pseudocode to write
  (`gm/bagatelle-eca-pseudocode-instructions`), and an output file to
  write it to. No slash command is needed. Both files are
  `.pseudocode-*` files at the root of the chat's workspace, so ECA's
  file tools can write there without asking, and they are deleted as soon
  as the turn ends.
- The buffer is read-only while the chat works. Emacs is not blocked. A
  busy chat is refused, and so is a second run on the same buffer. A chat
  with a half-typed message in its prompt is refused too, since sending
  would wipe it.
- When that chat's turn ends (other chats' turns do not count), the
  selected lines (whole lines) are replaced with the pseudocode, as one
  undo step. Undo brings the code back.
- If the chat writes nothing, is closed, or takes longer than
  `gm/bagatelle-eca-pseudocode-timeout`, the lines stay and a message
  says why. If pseudocode came back but could not be used (the buffer was
  killed), the output file is kept and the message names it.
- If ECA ends a turn without telling (for example, a stop the server never
  confirms), the buffer stays read-only until the timeout.

**An ECA chat that waits on you raises a desktop notification.** When a
tool call waits for your approval, or the agent asks you a question
(ECA's `ask_user` tool):

- The title is `ECA`, the subtitle is the chat's workspace folder name,
  and the body is the question, or the tool and its main argument:
  `shell_command: rm -rf build`, `edit_file: src/main.clj`. MCP tools
  show as `server/tool`.
- The body is on one line, cut at 160 characters with `...`. On macOS
  the sound is `Morse`.
- One tool call notifies once, even when it waits for approval and then
  asks its question.
- It runs inside Emacs, from ECA's own hooks, so there is no ECA hook to
  set up in ECA's `config.json`. On macOS it starts `osascript` and does
  not wait for it. A failed notification is ignored and never breaks a
  chat.
- Other systems get no notification until you set
  `gm/bagatelle-notify-function` to a function of title, subtitle and
  body, for example one that calls `notifications-notify`.

macOS shows the notifications only if it lets the sender post them.
Open System Settings > Notifications, find **Script Editor** (osascript
posts under its name; it appears after the first notification), and turn
on Allow notifications, with the Banners or Alerts style. Focus modes
hide them too. To test, run in a terminal:
`osascript -e 'display notification "test" with title "ECA"'`.

## Tuning single packages

Two expand-region tweaks, for buffers that hide markup, such as ECA chats
or markdown with `markdown-hide-markup`:

- **Backtick skip.** With point on the opening backtick of `` `name` ``,
  expansion starts from the name instead of jumping to the paragraph. Not
  in Lisp modes, where `` `foo' `` is quoting.
- **Keep point.** Point stays where expand-region put it, even next to an
  invisible backtick, so the next expansion grows from the right place.

The package also binds expand-region's two commands to `M-=` and `M-+`.

## Requirements

Emacs 31.1 or later. The Install block installs expand-region and ECA.
The other tools are not Emacs packages; each is needed only for its own
part:

| Tool | Needed for | Install |
| --- | --- | --- |
| `bd` on `exec-path` | the bead commands and buttons | see [beads](https://github.com/gastownhall/beads) |
| A running ECA session | `gm/bagatelle-eca-pseudocode-replace-region` | `M-x eca` in the project. The package loads ECA only when the command runs |
| `hc` on `exec-path` | nothing yet: only `bagatelle--eca-herdr-beads-herdr.el` | see [herdr](https://github.com/herdrdev/herdr-core) |

The command uses a few ECA internals (names with `--`), because ECA has
no public way to send a prompt to one given chat, read its draft, start
a chat for a given session, or read chat titles and workspace folders:
`eca-chat--send-prompt`, `eca-chat--prompt-content`, `eca-chat--new-chat`,
`eca-chat--get-last-buffer`, `eca--session-workspace-folders`,
`eca--sessions`, `eca-chat--title` and `eca-chat--custom-title`. Checked against eca 20261014. The turn end comes
from the public `eca-chat-finished-hook`, set buffer-locally in the chat.
The notifications come from the public `eca-chat-tool-call-functions`
hook and advice after the public `eca-chat-handle-ask-question`; a
question's workspace folder comes from `eca--session-workspace-folders`.

## Install

```elisp
(use-package expand-region :defer t)
(use-package eca :defer t)
(use-package bagatelle--eca-herdr-beads
  :vc (:url "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"
       ;; Until initial-import is merged into main.
       :branch "initial-import" :rev :newest)
  :demand t)
```

Loading the file sets everything up: there is no mode to turn on. It binds
the keys below, adds two compilation hooks (bead buttons and long lines in
bd buffers) and, once expand-region loads, advice on expand-region.
`:demand t` makes the keys and the bead buttons work from the start.

## Commands and keys

| Key | Command | What it does |
| --- | --- | --- |
| `C-c f b` | `gm/bagatelle-beads-show-bead-at-point` | `bd show` the id in the region or at point, or read one |
| `C-c f B` | `gm/bagatelle-beads-show-bead` | `bd show` an id read with completion (annotated with priority and title) |
| | `gm/bagatelle-beads-show-beads` | `bd list`; with a prefix argument, only an epic's children |
| | `gm/bagatelle-eca-pseudocode-replace-region` | Replace the region's lines with an ECA chat's pseudocode; with `C-u`, in a new chat |
| `M-=` | `er/expand-region` (from expand-region) | Grow the selection |
| `M-+` | `er/contract-region` (from expand-region) | Shrink it back |

The keys are global and bound when the file loads. `C-c f` becomes a
prefix key if it is not one already. If it is bound to a command, loading
fails with an error that names the command and changes nothing: unbind
or move that command, then load the package again. To move one of the
package's keys, bind your own after the package loads.

## Settings

All are in `M-x customize-group` for `gm/bagatelle-eca-pseudocode`,
`gm/bagatelle-beads` and `gm/bagatelle-notify` (and `gm/bagatelle-herdr` once the herdr file is
loaded).

| Option | Default | What it is |
| --- | --- | --- |
| `gm/bagatelle-eca-pseudocode-instructions` | "Rewrite it as pseudocode: ..." | What the chat is told to do with the code |
| `gm/bagatelle-eca-pseudocode-timeout` | `1200` | Seconds to wait for the chat's turn to end |
| `gm/bagatelle-beads-program` | `"bd"` | beads' command |
| `gm/bagatelle-notify-title` | `"ECA"` | Title of the notifications |
| `gm/bagatelle-notify-sound` | `"Morse"` | macOS sound name, or nil for none |
| `gm/bagatelle-notify-body-max` | `160` | Longest body before it is cut |
| `gm/bagatelle-notify-function` | osascript on macOS, `ignore` elsewhere | Function of title, subtitle and body that shows a notification |
| `gm/bagatelle-herdr-program` | `"hc"` | herdr's command (herdr file only) |

## Development

The tasks run with [go-task](https://taskfile.dev) (`task --list`):

| Task | What it does |
| --- | --- |
| `task test` | Unit and contract tests in batch Emacs. No hc core needed |
| `task test:live` | Live tests (ERT tag `live`) against a separate hc core. None yet |
| `task compile` | Byte-compile the sources, warnings as errors. Leaves no `.elc` |
| `task checkdoc` | Check the docstrings of the sources |
| `task fixtures:record` | Record new contract fixtures (see below) |
| `task clean` | Remove `.elc` and autoloads files |

The contract tests load [herdr.el](https://github.com/srnnkls/herdr.el)
from a checkout, and its dependencies (transient, magit-section, compat,
cond-let, llama) from an ELPA directory. Nothing is downloaded. Set:

| Variable | Default |
| --- | --- |
| `HERDR_EL_DIR` | `~/code/srnnkls-herdr.el` |
| `HERDR_ELPA_DIR` | `~/.emacs.d/elpa` (the newest copy of each package) |

### Tests

`test/bagatelle--eca-herdr-beads-test.el` holds the unit tests. They use
a fake ECA (no ECA process), a fake `hc` script and a fake notifier,
and never run `bd` or show a notification.

`test/bagatelle--eca-herdr-beads-herdr-contract-test.el` holds the
contract tests. They call the real `herdr-agents` and `herdr-read-entry`
and replace only `herdr-api-terminal-list`, which answers with a
`terminal.list` result recorded from a real core. They pin what this
package assumes about herdr.el: the fields of an agent entry
(`terminal_id`, `agent`, `name`), that a Claude terminal's agent is
exactly `"claude"`, and that plain shells and exited agents are left out.

### Recording fixtures

Re-record the fixtures after an hc or herdr.el upgrade:

```sh
task fixtures:record
git diff test/fixtures/
task test
```

`scripts/record-fixtures.sh` needs `hc` and `python3`. It starts a
throwaway core with its own home and socket, plus a second core reached
as the machine `box`. It runs fake `claude`, `codex` and `pi` scripts, a
plain zsh, a claude that exits, and a claude on `box`. It saves the
`terminal.list` answers as `test/fixtures/terminal-list.json` (live
terminals) and `terminal-list-all.json` (with `all: true`), then stops
both cores. The temporary directory is written as `/fixture` and the
host name as `host`. To run the tests on other fixtures, set
`BAGATELLE_FIXTURES_DIR`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
