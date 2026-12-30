# emacs-bagatelle--eca-herdr-beads

A *bagatelle* is a short, light piece of music, often a variation on
someone else's tune. This repo is one: my own tuning of, and glue between,
the tools in its name. It is not the official repo of any of them, and it
does not re-implement them. The part after `--` names the tools it touches.

The Emacs package is `bagatelle--eca-herdr-beads`: one main file;
`bagatelle--eca-herdr-beads-notify.el` (see "An ECA chat that needs
you"); `bagatelle--eca-herdr-beads-herdr.el` (see "Send text to a
Claude agent in herdr"); and `bagatelle--eca-herdr-beads-eca-herdr.el`,
the bridge that makes ECA chats herdr terminals (work in progress, see
"The goatbetween"). The main file loads all three.

## The tools

- [ECA](https://github.com/editor-code-assistant/eca-emacs), the Editor
  Code Assistant, puts a chat with a coding agent in an Emacs buffer. The
  chat is rendered markdown with the markup hidden: you see `name`, and the
  backticks around it are in the buffer but invisible.
- [herdr](https://github.com/herdrdev/herdr-core) runs coding agents, such
  as Claude Code, in terminals that stay alive. This README calls such
  a terminal a herdr tab (see below).
  [herdr.el](https://github.com/srnnkls/herdr.el) is its Emacs client: it
  talks to the herdr core over its socket, lists the agents, picks one
  and types into it. This package goes through herdr.el and never runs
  herdr's `hc` command itself.

  Two things are called a tab, so the word never stands alone here. A
  *herdr tab* is a terminal of herdr-core and the program it runs: what
  `hc ls` lists and `hc attach` shows (hc itself says "terminal"). An
  *Emacs tab* is a tab Emacs draws: one of its tab bar, or of a
  window's tab line, such as the one ECA shows for each chat above a
  chat buffer.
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

**Send text to an agent in herdr.** Select some text and press
`C-c e h` (`gm/bagatelle-herdr-send`; the old name
`gm/bagatelle-herdr-send-claude` still works); with no region, it reads
the text in the minibuffer. RET there on blank text shows
`[Nothing to send]` and leaves the minibuffer open, so you can keep
typing.

- It asks which agent should get it, with herdr.el's own picker
  (`herdr-read-agent`): state, name, harness, branch and folder, the
  agent used last first. Every agent is offered: Claude Code, Codex,
  pi, and ECA chats, each through its goatbetween, a herdr tab (see
  [ECA chats in herdr.el](#eca-chats-in-herdrel)).
- The text is sent to the agent and submitted (`herdr-agent-prompt`),
  and the echo area says `Sent to <name>`. The agent's terminal is not
  shown.
- A draft half typed in Claude's prompt, from Emacs or from a terminal
  attached elsewhere, is kept: herdr.el sends Claude's stash key (C-s)
  first, and Claude puts the draft back once the text is submitted.
- A Claude waiting on a dialog (a permission question) is refused with
  an error, since typing would answer the dialog.
- The agent becomes herdr.el's last used one, so it leads the next pick
  here and in herdr.el's own commands.
- With ido-completing-read+, herdr.el's pickers would lead with an
  empty `""` choice (they must match and give no default), and RET
  would pick nothing. Once ido-completing-read+ loads, this package
  advises `herdr-read-entry` to give the first choice as the default
  while ido-completing-read+ is the `completing-read-function`, so every
  herdr.el picker leads with a real choice.
- For your own code: `gm/bagatelle-herdr-agents` lists the agents as
  herdr.el entries, and `gm/bagatelle-herdr-read-agent` picks one and
  returns its entry.

**An ECA chat that needs you raises a desktop notification.** When a
tool call waits for your approval, the agent asks you a question (ECA's
`ask_user` tool), or the chat's turn ends:

- The title is `ECA`, the subtitle is the chat's workspace folder name,
  and the body is the question, or the tool and its main argument:
  `shell_command: rm -rf build`, `edit_file: src/main.clj`. MCP tools
  show as `server/tool`. For a turn end the body is `Finished: ` and the
  chat's title, or `Finished` alone when the chat has no title.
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

An approval or a question always notifies. For a turn end,
`gm/bagatelle-notify-on-finish` says when:

| Value | A turn end notifies |
| --- | --- |
| `off` | Never |
| `background` (the default) | When no frame of this Emacs has the keyboard focus: you are in another app |
| `hidden` | When the chat buffer is in no window of a visible frame |
| `always` | Every time |

To change it, run `M-x customize-variable RET
gm/bagatelle-notify-on-finish`, or add a line to the package's
`use-package` block:

```elisp
:custom (gm/bagatelle-notify-on-finish 'hidden)
```

The limits:

- A turn you stopped does not notify. Nor does a turn followed at once
  by a queued prompt: the chat is still working.
- A turn that ended on an error notifies like any other. ECA gives Emacs
  no sign of the difference.
- `background` trusts what `frame-focus-state` reports. The macOS (NS)
  build reports it correctly. A terminal frame reports `unknown`, which
  counts as not focused: an Emacs with only terminal frames notifies at
  every turn end.
- `hidden` does not know which app is in front. A chat shown in a frame
  that is visible but behind another app counts as shown, and does not
  notify.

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

Emacs 31.1 or later. The Install block installs expand-region, ECA and
herdr.el (which brings transient and magit-section).
The other tools are not Emacs packages; each is needed only for its own
part:

| Tool | Needed for | Install |
| --- | --- | --- |
| `bd` on `exec-path` | the bead commands and buttons | see [beads](https://github.com/gastownhall/beads) |
| A running ECA session | `gm/bagatelle-eca-pseudocode-replace-region` | `M-x eca` in the project. The package loads ECA only when the command runs |
| A running herdr core | `gm/bagatelle-herdr-send` | see [herdr](https://github.com/herdrdev/herdr-core); herdr.el finds its socket |

The command uses a few ECA internals (names with `--`), because ECA has
no public way to send a prompt to one given chat, read its draft, start
a chat for a given session, or read chat titles and workspace folders:
`eca-chat--send-prompt`, `eca-chat--prompt-content`, `eca-chat--new-chat`,
`eca-chat--get-last-buffer`, `eca--session-workspace-folders`,
`eca--sessions`, `eca-chat--title` and `eca-chat--custom-title`. To
reopen a saved chat, the goatbetween attach also uses
`eca-api-request-sync` (bounded by `eca-api-response-timeout`) for
`chat/list` and `chat/open`, `eca-api-request-async` for `chat/update`,
`eca-chat--begin-opening`, `eca-chat--finish-opening` and
`eca-chat--handle-open-response`. To keep a person's draft through a
send, it reads `eca-chat--prompt-field-start-point` and advises
`eca-chat--send-queued-prompt`. Checked against eca 20261014. The turn end comes
from the public `eca-chat-finished-hook`, set buffer-locally in the chat.
The notifications come from the public `eca-chat-tool-call-functions`
hook and advice after the public `eca-chat-handle-ask-question`; a
question's workspace folder comes from `eca--session-workspace-folders`.
A turn end's notification comes from the same `eca-chat-finished-hook`,
set globally, and the public `eca-chat-status`, which tells when the chat
is busy again. To know a turn you stopped, it uses two more internals:
advice before `eca-chat--set-chat-loading`, and the variable
`eca-chat--chat-loading`.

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

Loading the file sets everything up: there is no mode to turn on. It binds
the keys below, adds two compilation hooks (bead buttons and long lines in
bd buffers) and, once expand-region loads, advice on expand-region.
`:demand t` makes the keys and the bead buttons work from the start.

### ECA chats as herdr agents, and the eca-herdr skill

The goatbetween, the ECA module and the `eca-herdr` skill go further: ECA
chats become herdr terminals, and coding agents launch subagents (Claude
Code or ECA chats) in visible herdr tabs, one per bead. Each step below
installs one part; none of them needs a checkout of this repo.

Prerequisites:

- [hc and Herdr](https://github.com/herdrdev/herdr-core), with a running
  core.
- [uv](https://docs.astral.sh/uv/), for the goatbetween.
- [beads](https://github.com/gastownhall/beads) (`bd`): the skill
  requires it, with a beads database in the folder its subagents work
  in (`hcs launch --cwd`); there is no way to use it without beads.
- For ECA chats: Emacs with the package above, and ECA.

1. **The goatbetween**, the program a chat's herdr tab runs, as a uv
   tool in `~/.local/bin`:

   ```sh
   uv tool install 'git+https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads#subdirectory=goatbetween'
   ```

   The hc core runs it from its own `PATH`, not yours: check with
   `hc exec which eca-herdr-goatbetween`, and restart the core from a
   shell that finds it if needed.

2. **The ECA module** `gm/eca-herdr`, so a chat's shell commands run as
   its herdr tab: copy or link `eca-module/gm_eca_herdr.clj` into
   `~/.config/eca/modules/` (see [The chat sends as its
   herdr tab](#the-chat-sends-as-its-herdr-tab)).

3. **The skill** `skills/eca-herdr`: with the GitHub CLI,

   ```sh
   gh skill install gmarceau/emacs-bagatelle--eca-herdr-beads eca-herdr --agent claude-code --scope user
   ```

   or, with [agent-profile](https://github.com/gmarceau/agent-profile),
   this line in a profile:

   ```text
   gmarceau/emacs-bagatelle--eca-herdr-beads@eca-herdr
   ```

4. **`hcs` on your `PATH`**: link the `hcs` script of the installed skill
   (`<skill dir>` is where step 3 put it, such as
   `~/.claude/skills/eca-herdr`). `gh skill install` copies it without
   its exec bit, so set that first, and again after `gh skill update`:

   ```sh
   chmod +x <skill dir>/hcs
   ln -sf <skill dir>/hcs ~/.local/bin/hcs
   ```

   `hcs launch` writes its templates into
   `~/.config/herdr-core/templates/` itself, at each launch. With
   `--name`, it starts a team's reviewer (`<bead>-reviewer`) or its
   integrator (`integrator`, with no bead), for the skill
   team-of-n-agents; `hcs done <bead>` closes the bead's reviewer too.
   `hcs register`, run from an ECA
   chat, registers the chat with herdr by giving it a herdr tab, so it
   can lead children, and prints what it did and what works now. `hcs
   --skill` prints how agents are meant to use it.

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
become prefix keys if they are not already. If one is bound to a command, loading
fails with an error that names the command and changes nothing: unbind
or move that command, then load the package again. To move one of the
package's keys, bind your own after the package loads.

## Settings

All are in `M-x customize-group` for `gm/bagatelle-eca-pseudocode`,
`gm/bagatelle-beads`, `gm/bagatelle-notify` and `gm/bagatelle-eca-herdr`. The herdr part has no
settings of its own: herdr.el's (`M-x customize-group` for `herdr`) apply.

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
| `gm/bagatelle-eca-herdr-display-chats` | `nil` | Whether a chat the goatbetween creates or reopens is shown in a window |
| `gm/bagatelle-eca-herdr-open-timeout` | `10` | Seconds the goatbetween's attach waits for ECA's server to list or reopen a saved chat |

## Development

The tasks run with [go-task](https://taskfile.dev) (`task --list`):

| Task | What it does |
| --- | --- |
| `task test` | The tests to run all the time: ERT unit and fixture tests in batch Emacs, the goatbetween's unit tests and mypy. With pytest arguments after `--`, only those: `task test -- -k lost` |
| `task integration-test` | The tests to run now and then (see below): against a throwaway hc core, Emacs daemon and ECA server. With pytest arguments after `--`, only those: `task integration-test -- tests/live/test_goatbetween_tab.py` |
| `task gate` | Everything to run before a merge, side by side: `test`, `integration-test` (its ERT and pytest halves apart), `compile` and `checkdoc`. Prints one line as each ends, then the log of each that failed; exits non-zero when one did |
| `task typecheck` | mypy --strict on the goatbetween and its tests |
| `task compile` | Byte-compile the sources, warnings as errors. Leaves no `.elc` |
| `task checkdoc` | Check the docstrings of the sources and test helpers |
| `task fixtures:record` | Record new contract fixtures (see below) |
| `task install:goatbetween` | Put `eca-herdr-goatbetween` on `PATH` (`uv tool install --editable` from this checkout), so herdr.el can start ECA chats |
| `task clean` | Remove `.elc` and autoloads files |

A test belongs in `integration-test`, not `test`, when it is slow, or
is run seldom for another reason: it needs the machine set up in a
certain way (`hc` or an ECA server installed), it can disturb other work
on the machine, or other work can disturb it (a test that starts real
programs and waits for them can time out under load). Run it before a
merge and after an update of hc, ECA or herdr.el.

pytest runs 6 tests at a time (pytest-xdist): `task integration-test
WORKERS=2` runs 2, and `-n 0` after `--` runs one at a time, as `--pdb`
needs.

The contract tests load [herdr.el](https://github.com/srnnkls/herdr.el)
from a checkout, and its dependencies (transient, magit-section, compat,
cond-let, llama), plus ido-completing-read+ and memoize, from an ELPA
directory. Nothing is downloaded. Set:

| Variable | Default |
| --- | --- |
| `HERDR_EL_DIR` | `~/code/srnnkls-herdr.el` |
| `HERDR_ELPA_DIR` | `~/.emacs.d/elpa` (the newest copy of each package) |

The goatbetween's tests also run this checkout's `hcs` and
`subagent-eca` template (`skills/eca-herdr`), with this checkout's
goatbetween, never the one installed on `PATH`. `hcs`'s own unit tests
are in `goatbetween/tests/hcs/`, run by `task test`.

### Tests

`test/bagatelle--eca-herdr-beads-test.el` holds the unit tests. They use
a fake ECA (no ECA process), stubs of herdr.el's public functions
(`herdr-agent-sessions`, `herdr-read-agent`, `herdr-agent-prompt`) and a
fake notifier, and never run `bd`, reach a herdr core or show a
notification.

`test/bagatelle--eca-herdr-beads-herdr-contract-test.el` holds the
contract tests. They call the real herdr.el and this package's three
functions on it, and replace only herdr.el's socket wrappers:
`herdr-api-terminal-list`, which answers with a `terminal.list` result
recorded from a real core, `herdr-api-terminal-get`, which answers a
terminal from that same result, and `herdr-api-terminal-send`, which
records what would be sent; `herdr-input-send`, which types the stash
key as a viewer, is recorded too. They pin what this
package assumes about herdr.el: the fields of an agent entry
(`terminal_id`, `agent`, `name`), that a Claude terminal's agent is
exactly `"claude"`, and that plain shells and exited agents are left out.

### Live tests

`test/bagatelle--eca-herdr-beads-herdr-live-test.el` holds the live
tests. They run this package and herdr.el against a real herdr core, so
they are opt-in: they are skipped unless `BAGATELLE_LIVE=1`, and
`task test` leaves them out. Run them with:

```sh
task integration-test
```

They need `hc` on `PATH` (or `$HC`) and `python3`. Each test starts its
own core, with its own home and state directory and a socket under
`/tmp`. The core you use every day is never touched. Each test stops
its core and deletes its files at the end, even when it fails. The
Claude agents are `test/fake-claude`, run under the name `claude`
because herdr takes a terminal for a Claude agent by its program's name.
The fake draws an input line like Claude Code's (`❯ <draft>` between two
rules), echoes each submitted line as `you said: <line>`, and sets the
draft aside on C-s as Claude Code does. The tests check that:

- `gm/bagatelle-herdr-agents` lists the fake Claude and not a
  plain shell;
- `gm/bagatelle-herdr-read-agent` offers both of two fakes, the one
  sent to last first, and returns the pick, also under
  ido-completing-read+ with no empty `""` choice;
- text sent with `gm/bagatelle-herdr-send` shows up on the
  agent's screen (`herdr-agent-read`);
- `herdr-agent-prompt` keeps a half-typed draft: herdr.el sends C-s, the
  message is submitted, and the draft comes back.
- `gm/bagatelle-herdr-send` does the same: with a draft typed,
  its text is submitted and the draft comes back, rather than herdr-core
  holding the text until the request times out and dropping it.

A wait for text on a screen gives up after 5 seconds, and the whole run
is stopped after 60 seconds (its cores are still stopped). When `hc
--version` differs from `test/fixtures/hc-version`, the version the
fixtures were recorded with, the run prints a warning and goes on.

### The goatbetween

Each ECA chat is to get a herdr tab, its *goatbetween* (a
go-between, and herdr's logo is a goat). The herdr tab shows one status
line, reports the chat's state to the core (OSC 7501) and carries
what `hc send` types into it over to the chat in Emacs, through
emacsclient. It does not render the chat. The program is Python, in
`goatbetween/` (a [uv](https://docs.astral.sh/uv/) project: `uv run`
sets it up on first use). Its command is `eca-herdr-goatbetween`:

```sh
hc run --bg --name fix "$PWD"/goatbetween/.venv/bin/eca-herdr-goatbetween "Fix the tests"
```

- The argument names the chat by its title, as `eca-workspaces` lists
  it, or by its ECA chat id. The open chat buffers are searched first.
- An id (a UUID, or the 64 hex digits of ECA's own subagent chats)
  that no open chat has is looked up on ECA's servers (`chat/list`),
  first in the session whose workspace holds `--cwd` (default: the
  directory it runs in), then in the others, and the chat is reopened
  (`chat/open`, as `eca-chat-resume` does) with its history: this is
  how a herdr tab ended by `hc kill` is resumed. The chat reopens in the
  background, unless `gm/bagatelle-eca-herdr-display-chats` is on.
  Emacs waits at most `gm/bagatelle-eca-herdr-open-timeout` seconds
  (default 10) for each server. A server that fails does not stop the
  search; an id that no server keeps is an error, which names the
  servers that failed: the goatbetween exits 1 and makes no chat. A
  failed `chat/open` is an error too.
- A title is looked for among the open chats and the chats every ECA
  server keeps (`chat/list`), without regard to case, non-ASCII letters
  included: `qa twin` finds a chat titled `QA Twin`. A saved chat with
  that title is reopened as above. An untitled chat has no title, so
  naming ECA's placeholder (`Empty chat`) does not find one. Every
  server must answer: when one fails, the title is an error, since that
  server might have a chat with it. Two chats with the title, open or
  saved, are an error that lists their ids: name one by its id. Titles
  that differ only by case are the same title, so chats titled
  `QA twin` and `qa TWIN` make `qa twin` ambiguous. An id is matched
  exactly.
- A title that no chat has makes a new chat, in the ECA session whose
  workspace holds `--cwd` (a folder that is `--cwd` or a parent of it),
  with that title exactly as typed. When no session holds `--cwd`, that
  is an error: the goatbetween exits 1 and makes no chat, rather than
  let the agent work in another project. ECA's server only learns of a chat at its first
  prompt, so Emacs tells it the title (`chat/update`, as
  `eca-chat-rename` does) when the chat's first turn ends; from then on
  the title survives closing the chat. A chat closed before its first
  turn ends loses the title.
- A chat gets one herdr tab. In a herdr tab, once it has found an open
  or saved chat, the goatbetween labels its tab with the chat, then asks
  the core for the chat's other live tabs (`hc ls --label eca.chat=<chat
  id>`). When there is one, it takes its label off, exits 1 with `this
  chat already has herdr tab t5`, and leaves the chat open for that
  one; when
  hc cannot tell, or gives no answer within 10 seconds, it exits 1 too.
  Of two herdr tabs attaching to one chat at once, at least one sees the
  other, so both may be refused, never both kept: start one again.
  Killed before that check, it leaves the chat alone. A chat open
  in Emacs with no herdr tab (such as a lead chat registering itself
  with `hcs register`) gets this one.
- Once it has found the chat, it follows it by id, so renaming the
  chat does not lose it.
- About once a second (`--interval`) it asks Emacs for the chat's state
  and shows one line, such as `ECA chat "Fix the tests" · working · no
  transcript here: instead of hc read, ask it to hc send you its
  result`. Each change also goes to the core as an OSC 7501 report
  with `app=eca`, so `hc ls` lists the herdr tab as agent `eca`, with ECA's
  status mapped: running or stopping is `working`, waiting for a tool
  approval is `blocked` (kind `permission`), waiting for an answer is
  `blocked` (kind `question`), and idle is `idle`. Any other status is
  `error`, and the line names it: taken for `idle`, it would read as a
  finished turn.
- The herdr tab's terminal title (OSC 2, `title` in `hc get`) is the chat's
  title, and follows a rename; before it finds the chat, it is the
  chat asked for, or `a new chat`. So herdr.el's pickers label a herdr tab
  with no name (`hc run` without `--name`) by its chat; a herdr tab with a
  name still shows its name. Control characters in the title become
  spaces, and a blank title becomes `ECA chat`.
- When the chat buffer is killed, the goatbetween exits 0 and the herdr tab
  ends. When Emacs cannot be reached, answers a poll with an error, or
  gives no answer within 10 seconds (a hung Emacs), the line says why,
  the state is `error`, and it keeps trying. Finding the chat may take
  longer: Emacs asks each ECA server for its saved chats, and may reopen
  one, so the goatbetween first asks Emacs how long those requests may
  take (`gm/bagatelle-eca-herdr-open-timeout` each) and waits that much
  more. Only a refused attach (such as two chats with the title
  asked for, or an id no chat has) makes it exit, with status 1. So
  does a new chat (`--new`) that Emacs does not create, at once when
  Emacs cannot be reached, and when it gives no answer in time: Emacs
  may then create it all the same, and asking again could make a
  second one.
- `hc run` does not pass your environment to the herdr tab, so the Emacs
  server is chosen with `--socket` and the client with `--emacsclient`.

#### Sending to the chat

Under the status line the herdr tab has a one-line editor
([prompt_toolkit](https://python-prompt-toolkit.readthedocs.io/), the
library under ptpython), so `hc read` shows two lines:

```text
ECA chat "Fix the tests" · idle · no transcript here: instead of hc read, ask it to hc send you its result
> 
```

- `hc send fix "Run the tests"` pastes the text and presses Enter. The
  herdr tab turns on bracketed paste, so a pasted text arrives whole,
  newlines included, and Enter sends it to the chat as its next prompt,
  exactly as it came: the `<hc from="t3 lead">…</hc>` envelope the core
  puts around a message from another agent, and the `<hc>…</hc>` notes
  it types about exited children, reach the chat unchanged.
- A person can type into the herdr tab too (`hc attach fix`): Backspace
  edits, Enter sends, a blank line is not sent. Esc and Ctrl-C stop
  the chat's turn, and Ctrl-D on an empty line leaves the herdr tab (see
  below). Ctrl-D with text on the line deletes the character under
  the cursor.
- `hc send --wait fix "…"` returns when the turn that send started ends.
  The herdr tab reports `working` as soon as Enter brings the text in, before
  it hands the text to Emacs, and `idle` once the chat is idle. Until
  Emacs has the text, the herdr tab reports no `idle`, so a poll that read
  the chat before the send cannot end the send's turn. Reporting
  first matters when the send comes from the chat's own Emacs (herdr.el,
  `C-c e h`): herdr.el waits for the core's answer without serving
  anything else, and the core answers once the turn starts.
- Sending to a busy chat queues the text in ECA, which sends it when the
  turn ends (texts queued together go out as one prompt). The herdr tab
  counts the turns the chat finishes and, when one ends while the chat
  works on (ECA sent the queued prompt), reports a short `idle`, so hc
  counts a turn ending and `hc wait` from then on follows the queued
  prompt's turn; also while another send waits for Emacs, unless that
  send turned an idle herdr tab `working` (hc then saw no turn to end).
  But hc ties a send to a busy herdr tab to the turn already running:
  `hc send --wait` then returns when *that* turn ends, before the queued
  prompt's turn. Use `hc send --if idle` to be sure, or wait again.
- A send leaves alone what you are typing in the chat's own prompt in
  Emacs. ECA's send would take that draft's @contexts with the text and
  clear the prompt, so Emacs sets the draft aside while it sends, then
  puts it back, contexts and point included. For a busy chat it does
  the same when ECA sends the queued text at the turn's end (around
  advice on `eca-chat--send-queued-prompt`, active only in a chat where
  a herdr tab queued text). The text goes out without the draft, as sent.
- For about two seconds after the herdr tab starts, hc refuses to type into
  it ("its output has not settled"); retry.
- The herdr tab reports no status until it has its chat: its first report
  is the chat's own state, once the herdr tab is labelled, or an error (Emacs
  cannot be reached, or hc cannot label the tab or gives no answer
  within 10 seconds), so trouble shows at
  once. Until then `hc ls` lists the herdr tab with no status, and hc holds a
  template's first message (see [the subagent-eca
  template](#eca-subagents-the-subagent-eca-template)). A text sent
  before the chat is found reports `working`, waits up to 30 seconds
  for the chat (and the herdr tab's labels), then goes; after that it is
  lost. When the attach is refused, the text is lost at once and the
  herdr tab ends, printing the refusal and that the message was not
  delivered.
- A lost message (the chat not found in time, Emacs unreachable, or
  Emacs failing to pass it on, or not answering within 10 seconds)
  leaves the herdr tab in `error`, saying why,
  until a later message reaches the chat: polls do not replace it with
  `idle`, so a `hc wait` never takes the lost message for a finished
  turn. The herdr tab keeps no copy of the text: send it again. A text Emacs
  did not answer for in time may still reach the chat later, so the herdr tab
  never sends it again itself.

#### Stopping, killing and the end of the herdr tab

- `hc interrupt fix` presses Esc, the stop key of a program that
  reports its status. Esc, or Ctrl-C, in the herdr tab stops the chat's
  running turn, as `eca-chat-stop-prompt` does (which also cancels
  questions the turn waits on), and keeps the draft in the editor. The
  chat goes `stopping` (`working`), then `idle`, and `hc interrupt`
  answers `{"key":"esc","outcome":"stopped"}`. A chat with no turn
  running is left alone; after a Ctrl-C, the herdr tab then says that
  Ctrl-D leaves it.
- Ctrl-D on an empty line leaves: the goatbetween exits 0, and the
  chat stays open in Emacs, a running turn going on, with no herdr tab. A
  message the herdr tab was handing to Emacs when Ctrl-D came is handed over
  first; if it did not get through, the goatbetween says so as it
  exits. Ctrl-D before the chat is found leaves too, once Emacs
  answers; Emacs closes a chat it opened for it (see below). This is
  how to leave a goatbetween run by hand in a shell.
- Run by hand in a shell that lives on, the goatbetween, once it exits
  after Ctrl-D or because its chat was closed, takes the `eca.chat`
  and `eca.socket` labels off that shell first, and hc stops listing
  the shell as an `eca` agent (hc clears the status itself), so the
  chat can get a new herdr tab at once.
- With no terminal on stdin, the goatbetween reads no keys: it only
  polls the chat, until the chat is closed or a hangup.
- `hc kill fix` hangs the herdr tab up, sends SIGTERM half a second later,
  and SIGKILL after a second. On the hangup (or the SIGTERM) the
  goatbetween stops the chat's turn, closes the chat and exits 0. It
  does not wait for Emacs to answer anything it asked before. If Emacs
  is busy, it closes the chat when it is free: the goatbetween sends
  the close from an emacsclient that hc does not kill with the herdr tab, and
  waits at most half a second for the answer.
- A herdr tab can be killed while it is still finding its chat (reopening a
  saved chat can take seconds). It is gone before Emacs answers, so
  Emacs closes the chat itself: the goatbetween gives Emacs its pid,
  and Emacs closes a chat it opened for a goatbetween that no longer
  runs. It looks as the attach ends, and again
  `gm/bagatelle-eca-herdr-orphan-delay` (2) seconds later, and says so
  in `*Messages*`. A chat that was open before the herdr tab came stays open,
  and so does a chat another tab took over meanwhile.
- Closing a chat does not delete it. As when you kill a chat buffer
  yourself, ECA keeps the chat on its server, where it can be resumed.
  To delete it, use `eca-chat-delete` in Emacs.
- However the herdr tab ends (its chat buffer killed in Emacs, `hc kill`,
  or Ctrl-D), hc marks it `finished` and, when it was started by another
  terminal (`hc run` from inside one), types a note into that parent:
  `<hc>t2 fix exited (exit 0). Read: hc read t2</hc>`. After `hc kill`
  the herdr tab's `reason` is `killed`, else `exited`.

#### The chat sends as its herdr tab

What an ECA chat runs with `hc` goes out as the chat's goatbetween,
its herdr tab, so the chat is an agent like any other in herdr-core:

- Its `hc send` arrives tagged with the herdr tab, as `<hc from="t2
  fix">…</hc>`, and the receiver can answer with `hc send t2 …`.
- What it starts with `hc run` is the herdr tab's child. When the child
  exits, the core types its note (`<hc>t5 kid exited (exit 0). Last
  lines: … Read: hc read t5</hc>`) into the herdr tab, and the goatbetween
  hands it to the chat as its next prompt: the chat is woken with a
  new turn. `hc wait --children` from the chat waits on its own
  children.

This takes two pieces, which find each other by convention, with no
file between them:

1. Once it has found its chat, the goatbetween labels its own herdr tab
   `eca.chat=<chat id>` and `eca.socket=<the core's socket>` (`hc
   label`; `--hc` names the hc to run). Until then, or when hc fails,
   the line says `hc error, retrying` and it tries again at the next
   poll. Outside a herdr tab it labels nothing.
2. The ECA module `gm/eca-herdr`, in `eca-module/gm_eca_herdr.clj`,
   handles ECA's `:shell/before-exec` event, which runs before every
   shell command ECA runs (the shell tool, git, custom tools, hooks).
   For the command's chat it runs `hc ls --label eca.chat=<chat id>`
   and `hc get` on the herdr tab found, and sets the command's
   `HC_TERMINAL_ID` to the tab's address and `HC_TERMINAL_SOCKET` to
   its `eca.socket`. hc needs both, and an address: a herdr tab's name in
   `HC_TERMINAL_ID` is not taken as the sender. A command of a chat
   with no herdr tab, or of no chat, gets both empty, which hc reads as
   unset; otherwise it would send as the terminal Emacs was started
   from. When the lookup fails (hc missing, failing, timing out or
   printing no JSON, or a herdr tab with no `eca.socket`), the module cannot
   tell whether the chat has a tab, so the chat's `hc` commands fail
   and print why (`gm/eca-herdr: hc refused: …`, exit 1). The module
   does this by running the command after an exported bash function
   `hc`, so the chat's other commands run as usual even when the core
   is down. An `hc` called by its full path is not caught, and sends
   as nobody. `/hc-tab` in a chat shows what its commands get, or why
   its `hc` fails.

Install the module with `task install:eca-module`, which links it into
`~/.config/eca/modules/` (or `$XDG_CONFIG_HOME/eca/modules/`); ECA
loads it within seconds, and again whenever the file changes. Run it
from the checkout that stays, as the link points into it. The lookup
costs two `hc` calls (about 10 ms each) per shell command of the chat.
The sender of a tagged send must have reported its status, which a
goatbetween does from its first poll.

#### ECA subagents: the subagent-eca template

`eca-herdr-goatbetween --new` (instead of a CHAT) always creates a new
chat, untitled (ECA titles it from its first prompt), in the session
whose workspace holds `--cwd`; `--model` and `--agent` pick the chat's
model and agent among those the session offers (else it exits 1 and
makes no chat; given with a CHAT, it exits 1 too, before it looks for
the chat). The herdr-core template `subagent-eca`
runs it from the hc core's `PATH` (see [Install](#install)); `hcs`
(this repo's `skills/eca-herdr/`) writes it at each launch, as
`subagent-eca-<model>-agent-<agent>` with a model or agent. Its body is
the subagent protocol, `prelude.md` beside `hcs`, the same as in the
Claude templates. One `hc run`
from the caller's own herdr tab starts the subagent and gives it its
task (`hcs launch --harness eca` runs the same):

    hc run --bg --name w1 --cwd <repo> subagent-eca $'Your name: w1\nBead: <bead id>: <title>'

- hc types a template's body and task into the herdr tab as its first
  message, but only once the tab has reported its status, and the
  goatbetween reports nothing until it has its chat (and its
  `eca.chat` label). So the task waits for the chat, and reaches it in
  the envelope that names the caller: `<hc from="t3 lead" reach="hc
  send t3 when done or stuck">…</hc>`. The chat then knows whom to
  report to: it ends with `hc send t3 'REPORT: done — …'`, which
  reaches the caller as `<hc from="t5 w1">REPORT: done — …</hc>` (the
  chat sends as its herdr tab, above). `hc wait w1` follows the chat's turns
  as for any goatbetween.
- When the chat is not created (no ECA session holds `--cwd`, Emacs
  fails, or gives no answer within 10 seconds), the goatbetween exits 1
  before it reports, and hc does not send the task: `hc run` answers
  `"first_message": {"sent": false, "reason": "it exited before it was
  ready"}`, and `hc read w1` shows why. A herdr tab that has not reported
  within 60 seconds gets the same, with another reason; a new chat's herdr tab
  reports or exits well before that. `hc run` exits 0 in both cases:
  check `first_message.sent` (`hcs launch` does, and exits 1).

On the Emacs side it calls seven functions of the eca-herdr file
through emacsclient: `gm/bagatelle-eca-herdr-goatbetween-open-limit`
(how long an attach may wait on ECA's servers),
`gm/bagatelle-eca-herdr-goatbetween-attach`,
`gm/bagatelle-eca-herdr-goatbetween-create` (a new chat, for `--new`,
with its model and agent),
`gm/bagatelle-eca-herdr-goatbetween-status` (which also counts finished
turns), `gm/bagatelle-eca-herdr-goatbetween-submit` (which sends the
text, or queues it while the chat is busy; the text goes base64 on the
command line), `gm/bagatelle-eca-herdr-goatbetween-stop` and
`gm/bagatelle-eca-herdr-goatbetween-close` (stop the turn, then kill
the buffer). They answer in JSON, base64-encoded so that
emacsclient's printing leaves it intact. `hcs launch --harness eca`
calls an eighth, `gm/bagatelle-eca-herdr-goatbetween-choices`, for the
models and agents the session offers, to check `--model` and `--agent`
before it starts anything.

Its tests come in three layers, in `goatbetween/tests/`:

| Layer | Directory | Task | What is real |
| --- | --- | --- | --- |
| Unit | `unit/` | `task test` | Nothing: emacsclient is `tests/fake-emacsclient` |
| Contract | `contract/` | `task integration-test` | A throwaway hc core; emacsclient is still the fake |
| Live | `live/` | `task integration-test` (sets `ECA_HERDR_LIVE=1`) | A throwaway hc core and a throwaway `emacs --daemon` with this repo's eca-herdr file and a fake ECA chat loaded; for the module, a real ECA server (`$ECA`, default `~/.emacs.d/eca/eca`; skipped when missing) |

- The fake emacsclient (fixture `fake_emacsclient`) writes each call's
  arguments to a log and answers from a list of scripted answers,
  chosen by text in the `-e` expression. An answer can replace the list
  when it is given (`then`), as a submit makes an idle chat run.
- The `hc_core` fixture starts a core with its own HOME and XDG
  directories and a socket in a private directory under
  `/private/tmp`, and stops it and deletes its files at the end. The core you use every day is never touched. It
  needs `hc` on `PATH` (or `$HC`), and warns when `hc --version`
  differs from `test/fixtures/hc-version`. Re-run `task
  integration-test` after an hc update. Note that `hc run` gives the new
  terminal the core's environment, not the caller's: pass settings to
  a program under test as arguments.
- The `emacs_daemon` fixture starts `emacs -Q` as a daemon with its own
  HOME, `user-emacs-directory` and a server socket in a private
  directory under `/private/tmp`, and kills it at the end. It loads
  `tests/live/fake-eca/eca-chat.el` as ECA: no ECA server and no
  model, only the few ECA functions the eca-herdr file calls, and
  `fake-eca-` functions the tests call to add a chat, set its status,
  list the prompts it got, end its turn (sending a queued prompt, as
  ECA does), count the stops of its turn or kill it.
- The module's live tests (`live/test_eca_module.py`) start the real
  `eca server` with only that module added, a config of their own and
  their own XDG directories (ECA takes its home from the system, not
  from `$HOME`, so these keep it off your config and logins). Its one
  model is a fake provider on a closed local port, so a prompt that
  reached a model would fail at once rather than call a real one;
  `/hc-tab` answers without a model. A `chatStart` hook in that config
  runs a shell command of the chat's own, and a fake `hc` on its
  `PATH` makes the herdr tab lookup fail.

#### ECA chats in herdr.el

herdr.el ([srnnkls/herdr.el](https://github.com/srnnkls/herdr.el)) sees
ECA chats through their goatbetweens (their herdr tabs), like any
other agent:

- `bagatelle--eca-herdr-beads-herdr.el` registers the goatbetween as a
  herdr.el harness, `eca-herdr-goatbetween` (label "ECA"), and maps the
  app `eca` the herdr tabs report to it in `herdr-agent-app-kinds`. The
  harness is named after the program because herdr.el starts a harness
  by running its name. The herdr tab still shows as agent `eca` in `hc ls`.
- herdr.el's lists, pickers and dashboard show ECA chats; `C-c e h`
  and herdr.el's own send commands send to them (the harness has no
  stash key: a draft typed in the herdr tab's editor goes out with the text).
  Its harness column shows `eca-herdr-goatbetween`, since herdr.el
  shows the kind there, not the label.
- Visiting an ECA chat from herdr.el (`RET`, `o` or a click on its
  dashboard row, and `herdr-toggle-agent`, `herdr-switch-agent`,
  `herdr-attach-agent`) shows the chat's own Emacs buffer, not its herdr tab
  in a terminal. The chat is the one whose id the herdr tab's `eca.chat` label
  names (`gm/bagatelle-herdr--show-chat`, on herdr.el's
  `herdr-attach-functions`). A herdr tab with no `eca.chat` label yet, or
  whose chat has no open buffer, is a `user-error`; there is no fallback
  to a terminal. Other harnesses still attach their terminal.
- Starting the harness from herdr.el ("Start harness: eca-herdr-goatbetween")
  runs `eca-herdr-goatbetween --new` in the project: a new chat, in the
  ECA session whose workspace holds it; with no such session it fails.
  Resuming runs `eca-herdr-goatbetween CHAT`; its picker offers the
  ECA chats of the directory's sessions, newest first: those open in
  Emacs (`gm/bagatelle-eca-herdr-chats-in`) and those closed but kept by
  the sessions' ECA servers (`chat/list`,
  `gm/bagatelle-eca-herdr-saved-chats-in`), each once, less those that
  already have a live goatbetween, matched by its herdr tab's `eca.chat`
  label (`gm/bagatelle-herdr-resumable-chats`). Picking a closed chat
  reopens it with its history. Only the servers of the sessions that
  hold the directory are asked, each waited for at most
  `gm/bagatelle-eca-herdr-open-timeout` seconds; one that fails or does
  not answer in time is a `user-error` that names it. ECA's own subagent
  chats are not offered (`chat/list` leaves them out). When every chat
  has a herdr tab, resuming is a `user-error` that says there is none to
  resume; when herdr-core cannot list its herdr tabs, it fails rather than
  offer every chat. The goatbetween still refuses a chat that has a herdr tab.
- herdr.el normally holds Emacs, on start and resume, until the new herdr tab
  reports its status. A goatbetween reports nothing until this same
  Emacs gave it its chat, so the two would wait on each other: the
  package advises `herdr-agent-start-session` to start the goatbetween
  harness with `:wait nil` (as herdr.el's dashboards start agents), and
  herdr.el takes up the herdr tab's status once it comes. The same advice
  passes `:attach nil`: the chat is already an Emacs buffer, so start
  and resume (`herdr-agent-start`, `herdr-agent-resume`, the dashboard)
  show no terminal and load no terminal backend.
- Instead, Emacs then goes to the chat's buffer, as visiting its row
  does: a timer looks at the new herdr tab, without waiting for herdr-core's
  answer, until it has its `eca.chat` label. Should the goatbetween end
  first (the chat has a herdr tab already, no ECA session holds the folder),
  Emacs shows the last line it printed, which says why. After
  `gm/bagatelle-herdr-chat-start-seconds` (30) without either, it says
  the herdr tab has no chat. Chats started by `hcs`, `hc run` or another agent
  do not go through herdr.el: they stay in the background
  (`gm/bagatelle-eca-herdr-display-chats`).
- For start and resume, `eca-herdr-goatbetween` must be on herdr-core's
  `PATH` (the core's own environment, as the core was started).
  `task install:goatbetween` installs it with `uv tool install
  --editable` from this checkout into `~/.local/bin`: code changes take
  effect at once, new dependencies need the task again.
- Setting `herdr-agent-app-kinds` yourself after the package loads
  drops the mapping: goatbetweens would then show as agent `eca`, a kind
  herdr.el cannot attach.

`goatbetween/tests/live/test_herdr_el.py` checks it in a real Emacs
running herdr.el and the fake ECA, on a real core: herdr.el lists a
goatbetween and sends to it, and its own start and resume run the
goatbetween from the core's `PATH`, with the resume picker offering
the chats.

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
plain zsh, a claude that exits, a claude on `box`, and a fake
goatbetween (a program named `goat` that reports its status as app
`eca`). It saves the
`terminal.list` answers as `test/fixtures/terminal-list.json` (live
terminals) and `terminal-list-all.json` (with `all: true`), and `hc
--version` as `test/fixtures/hc-version`, then stops
both cores. The temporary directory is written as `/fixture` and the
host name as `host`. To run the tests on other fixtures, set
`BAGATELLE_FIXTURES_DIR`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
