# emacs-bagatelle--eca-herdr-beads

A *bagatelle* is a short, light piece of music, often a variation on
someone else's tune. This repo is one: my own tuning of, and glue between,
the tools in its name. It is not the official repo of any of them, and it
does not re-implement them. The part after `--` names the tools it touches.

The Emacs package is `bagatelle--eca-herdr-beads`, one file.

## The tools

- [ECA](https://github.com/editor-code-assistant/eca-emacs), the Editor
  Code Assistant, puts a chat with a coding agent in an Emacs buffer. The
  chat is rendered markdown with the markup hidden: you see `name`, and the
  backticks around it are in the buffer but invisible.
- [herdr](https://github.com/herdrdev/herdr-core) runs coding agents, such
  as Claude Code, in terminals that stay alive, each in a named tab. Its
  command `hc` lists the terminals and types text into one of them.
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

**A Claude Code session in herdr can rewrite a region of the buffer.**
Select some code and run `M-x gm/bagatelle-herdr-replace-with-pseudocode`.

- It asks which Claude session should do the work. The candidates are the
  live Claude terminals in herdr, shown with their tab, so you can type
  the tab's name. It remembers the choice as the next default.
- It sends that session a `/pseudocode` request with `hc send --wait`,
  naming a file with the selected lines, the buffer's file and line range,
  and an output file.
- The buffer is read-only while the session works. Emacs is not blocked.
- When the turn ends, the selected lines (whole lines) are replaced with
  the pseudocode. Undo brings the code back.
- If the session fails or writes nothing, the lines stay, and a message
  says where the output file is.

This talks to Claude Code sessions running in herdr, not to ECA chats.
`/pseudocode` is not a Claude Code built-in: see Requirements.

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

Emacs 31.1 or later. The Install block installs expand-region. The other
tools are not Emacs packages; each is needed only for its own part:

| Tool | Needed for | Install |
| --- | --- | --- |
| `bd` on `exec-path` | the bead commands and buttons | see [beads](https://github.com/gastownhall/beads) |
| `hc` on `exec-path` | replace-with-pseudocode | see [herdr](https://github.com/herdrdev/herdr-core) |
| A Claude Code session in herdr, with a `/pseudocode` command | replace-with-pseudocode | write your own slash command or skill by that name, or set `gm/bagatelle-herdr-pseudocode-command` to one you have. It must write only the pseudocode to the output file named in the request |

ECA is not required: the package never calls it.

## Install

```elisp
(use-package expand-region :defer t)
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
| | `gm/bagatelle-herdr-replace-with-pseudocode` | Replace the region's lines with a Claude session's pseudocode |
| `M-=` | `er/expand-region` (from expand-region) | Grow the selection |
| `M-+` | `er/contract-region` (from expand-region) | Shrink it back |

The keys are global and bound when the file loads. `C-c f` must be free or
a prefix key in your config. To move a key, bind your own after the
package loads.

## Settings

All are in `M-x customize-group` for `gm/bagatelle-herdr` and
`gm/bagatelle-beads`.

| Option | Default | What it is |
| --- | --- | --- |
| `gm/bagatelle-herdr-program` | `"hc"` | herdr's command |
| `gm/bagatelle-herdr-pseudocode-command` | `"/pseudocode"` | The slash command sent to Claude |
| `gm/bagatelle-herdr-pseudocode-timeout` | `1200` | Seconds to wait for the session's turn to end |
| `gm/bagatelle-beads-program` | `"bd"` | beads' command |

## Left to your own config

- Installing and setting up herdr, beads and Claude Code.
- The `/pseudocode` command itself: it is a prompt of your own, not code
  this package can ship.

## Tests

```sh
emacs -Q --batch -L . -l test/bagatelle--eca-herdr-beads-test.el -f ert-run-tests-batch-and-exit
```

29 tests. They use a fake `hc` script and never run `bd`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
