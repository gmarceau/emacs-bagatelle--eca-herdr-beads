# emacs-bagatelle--eca-herdr-beads

A *bagatelle* is a short, light piece of music, often a variation on
someone else's tune. This repo is one: my own tuning of, and glue between,
the tools in its name. It is not the official repo of any of them, and it
does not re-implement them. The part after `--` names the tools it touches:

- [ECA](https://github.com/editor-code-assistant/eca-emacs), the Editor
  Code Assistant, is the context: these helpers came out of working with
  coding agents from Emacs, and the expand-region tweaks are for ECA chat
  buffers.
- [herdr](https://github.com/herdrdev/herdr-core) runs coding agents in
  terminals that stay alive; its command is `hc`.
- [beads](https://github.com/gastownhall/beads) is an issue tracker for
  agents; its command is `bd`.

The repo also tunes
[expand-region](https://github.com/magnars/expand-region.el), though the
name does not list it.

The Emacs package inside is called `bagatelle-agent` (file
`bagatelle-agent.el`): the double hyphen belongs to the repo name only.

## What it does

Three independent parts, each with its own prefix.

**herdr** (`gm/bagatelle-herdr-`). Select some code and run
`M-x gm/bagatelle-herdr-replace-with-pseudocode`. It asks which Claude Code
session in herdr should do the work (the candidates are the live Claude
terminals, shown with their herdr tab, so you can type the tab's name). It
sends that session a `/pseudocode` request with `hc send --wait`, makes the
buffer read-only while the session works, and then replaces the selected
lines with the pseudocode. Undo brings the code back. If the session
fails, the lines stay and a message says where the output file is.

Note: this talks to **Claude Code sessions running in herdr**, not to ECA
chats. And `/pseudocode` is not a Claude Code built-in: you need your own
slash command or skill by that name, or set
`gm/bagatelle-herdr-pseudocode-command` to one you have. It must write
only the pseudocode to the output file named in the request.

**beads** (`gm/bagatelle-beads-`). Inside a project that has a beads
database (a `.beads/` directory above the current one):

- `(thing-at-point 'gm/bagatelle-beads-id)` finds an issue id such as
  `proj-ee5.10`. Only ids with this project's issue prefix count (asked
  once per project with `bd config get issue_prefix`), so ordinary
  hyphenated words and file names don't match.
- `bd show` and `bd list` run in compilation buffers, in color, with long
  lines kept whole. Ids in that output are buttons: click or RET runs
  `bd show` on them.
- expand-region stops on a whole id (`proj-ee5.10`) instead of jumping
  from part of it to the whole sentence.

**er** (`gm/bagatelle-er-`). Two expand-region tweaks for buffers that hide
markup, such as ECA chats or `markdown-hide-markup`:

- With point on the opening backtick of `` `name` ``, expansion starts from
  the name instead of jumping to the paragraph (not in Lisp modes, where
  `` `foo' `` is quoting).
- Point stays where expand-region put it, even next to an invisible
  backtick, so the next expansion grows from the right place.

## Install

You need Emacs 31.1 or later. Each part needs its own tool, and only when
you use it:

| Part | Needs |
| --- | --- |
| herdr | herdr's `hc` on `exec-path`, and a Claude Code session in it with a `/pseudocode` command |
| beads | `bd` on `exec-path` |
| er, and the beads stop in expand-region | the `expand-region` package (the tweaks install when it loads) |

```elisp
(use-package bagatelle-agent
  :vc (:url "https://github.com/gmarceau/emacs-bagatelle--eca-herdr-beads"
       :rev :newest)
  :demand t)
```

Loading the file sets everything up: there is no mode to turn on. It adds
two compilation hooks (bead buttons and long lines in bd buffers) and,
once expand-region loads, advice on expand-region. Use `:demand t` (or
`require` it) so the bead buttons work in the first bd buffer.

## Commands

| Command | What it does |
| --- | --- |
| `gm/bagatelle-herdr-replace-with-pseudocode` | Replace the region's lines with a Claude session's pseudocode |
| `gm/bagatelle-beads-show-bead-at-point` | `bd show` the id in the region or at point, or read one |
| `gm/bagatelle-beads-show-bead` | `bd show` an id read with completion (annotated with titles) |
| `gm/bagatelle-beads-show-beads` | `bd list`; with a prefix argument, only an epic's children |

No keys are bound. For example:

```elisp
(keymap-global-set "C-c f b" #'gm/bagatelle-beads-show-bead-at-point)
(keymap-global-set "C-c f B" #'gm/bagatelle-beads-show-bead)
```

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

- Key bindings.
- Installing and configuring herdr, beads, Claude Code and expand-region.
- The `/pseudocode` command itself.

## Tests

```sh
emacs -Q --batch -L . -l test/bagatelle-agent-test.el -f ert-run-tests-batch-and-exit
```

The tests use a fake `hc` script and never run `bd`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
