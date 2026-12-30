# Development

## Layout

| Path | What it is |
| --- | --- |
| `bagatelle--eca-herdr-beads.el` | The entry point: it loads the files below |
| `bagatelle--eca-herdr-beads-eca-pseudocode.el` | [Pseudocode from an ECA chat](pseudocode.md) |
| `bagatelle--eca-herdr-beads-beads.el` | [Bead ids](../README.md#bead-ids) |
| `bagatelle--eca-herdr-beads-expand-region.el` | [expand-region](../README.md#expand-region) in buffers that hide markup |
| `bagatelle--eca-herdr-beads-keys.el` | The keys |
| `bagatelle--eca-herdr-beads-notify.el` | The [notifications](notifications.md) |
| `bagatelle--eca-herdr-beads-herdr-send.el` | [Sending to an agent in herdr](herdr-send.md) |
| `bagatelle--eca-herdr-beads-herdr-harness.el` | [ECA chats in herdr.el](herdr-el.md) |
| `bagatelle--eca-herdr-beads-goatbetween.el` | The Emacs side of the [goatbetween](goatbetween.md) |
| `goatbetween/` | The goatbetween, a Python program, and its tests |
| `goatbetween/eca-module/` | The [ECA module](eca-module.md) `gm/eca-herdr` |
| `skills/eca-herdr/` | The skill, with `hcs` and the [subagent protocol](subagent-eca.md) |
| `test/` | The ERT tests and their fixtures |

## Tasks

The tasks run with [go-task](https://taskfile.dev) (`task --list`):

| Task | What it does |
| --- | --- |
| `task test` | The tests to run all the time: ERT unit and fixture tests in batch Emacs, the unit tests of the goatbetween and of `hcs`, and mypy. With pytest arguments after `--`, only those: `task test -- -k lost` |
| `task integration-test` | The tests to run now and then (see below): against a throwaway hc core, Emacs daemon and ECA server. With pytest arguments after `--`, only those: `task integration-test -- tests/live/test_goatbetween_tab.py` |
| `task gate` | Everything to run before a merge, side by side: `test`, `integration-test` (its ERT and pytest halves apart), `compile` and `checkdoc`. Prints one line as each ends, then the log of each that failed; exits non-zero when one did |
| `task typecheck` | mypy --strict on the goatbetween and its tests |
| `task compile` | Byte-compile the sources, warnings as errors. Leaves no `.elc` |
| `task checkdoc` | Check the docstrings of the sources and test helpers |
| `task fixtures:record` | Record new contract fixtures (see [Recording fixtures](#recording-fixtures)) |
| `task install:goatbetween` | Put `eca-herdr-goatbetween` on `PATH` (`uv tool install --editable` from this checkout), so herdr.el can start ECA chats |
| `task install:eca-module` | Link the ECA module into ECA's user modules |
| `task clean` | Remove `.elc` and autoloads files |

### test or integration-test

A test belongs in `integration-test`, not `test`, when it is slow, or is
run seldom for another reason:

- it needs the machine set up in a certain way (`hc` or an ECA server
  installed);
- it can disturb other work on the machine;
- other work can disturb it: a test that starts real programs and waits
  for them can time out under load.

Run `integration-test` before a merge and after an update of hc, ECA or
herdr.el.

The pytest tests run with [rstest](https://github.com/KovantAI/rstest),
a pytest-compatible runner, 6 at a time. `task integration-test
WORKERS=2` runs 2, and `-n 0` after `--` runs one at a time, as `--pdb`
needs. rstest passes the pytest arguments it does not know on to pytest.
It keeps each test's history in `goatbetween/.rstest_cache/`; it does not
set aside a test that fails now and then (`auto-quarantine = 0` in
`goatbetween/pyproject.toml`). Arguments after `--` replace the task's default paths, so name a
path with them to stay in one layer.

### What the tests load

The contract tests load [herdr.el](https://github.com/srnnkls/herdr.el)
from a checkout. Its dependencies (transient, magit-section, compat,
cond-let, llama), plus ido-completing-read+ and memoize, come from an
ELPA directory. Nothing is downloaded. Set:

| Variable | Default |
| --- | --- |
| `HERDR_EL_DIR` | `~/code/srnnkls-herdr.el` |
| `HERDR_ELPA_DIR` | `~/.emacs.d/elpa` (the newest copy of each package) |

The goatbetween's tests also run this checkout's `hcs` and
`subagent-eca` template, with this checkout's goatbetween, never the one
installed on `PATH`.

## The ERT tests

All are in `test/`.

### Unit tests

`bagatelle--eca-herdr-beads-<file>-test.el` holds the unit tests of
`bagatelle--eca-herdr-beads-<file>.el`. They use a
fake ECA (no ECA process), stubs of herdr.el's public functions
(`herdr-agent-sessions`, `herdr-read-agent`, `herdr-agent-prompt`) and a
fake notifier. They never run `bd`, reach a herdr core or show a
notification.

`bagatelle--eca-herdr-beads-goatbetween-test.el`, those of the
goatbetween's Emacs side, never load ECA, except two tests that
run only with `task integration-test`.

### Contract tests

`bagatelle--eca-herdr-beads-herdr-contract-test.el` holds the contract
tests. They call the real herdr.el and this package's functions on it.
The tests of sending replace only herdr.el's socket wrappers:

- `herdr-api-terminal-list` answers with a `terminal.list` result
  recorded from a real core;
- `herdr-api-terminal-get` answers a terminal from that same result;
- `herdr-api-terminal-send` records what would be sent;
- `herdr-input-send`, which types the stash key as a viewer, is recorded
  too.

They pin what this package assumes about herdr.el: the fields of an
agent entry (`terminal_id`, `agent`, `name`), that a Claude terminal's
agent is exactly `"claude"`, and that plain shells and exited agents are
left out.

The file also tests the goatbetween harness: the resume picker, the
start advice and visiting a chat. Those tests replace more of herdr.el.

### Live tests

`bagatelle--eca-herdr-beads-herdr-live-test.el` holds the live tests.
They run this package and herdr.el against a real herdr core, so they
are opt-in: they are skipped unless `BAGATELLE_LIVE=1`, and `task test`
leaves them out. Run them with:

```sh
task integration-test
```

They need `hc` on `PATH` (or `$HC`) and `python3`.

- Each test starts its own core, with its own home and state directory
  and a socket under `/tmp`. The core you use every day is never
  touched.
- Each test stops its core and deletes its files at the end, even when
  it fails.
- A wait for text on a screen gives up after 5 seconds, and the whole
  run is stopped after 60 seconds (its cores are still stopped).
- When `hc --version` differs from `test/fixtures/hc-version`, the
  version the fixtures were recorded with, the run prints a warning and
  goes on.

The Claude agents are `test/fake-claude`, run under the name `claude`
because herdr takes a terminal for a Claude agent by its program's name.
The fake draws an input line like Claude Code's (`❯ <draft>` between two
rules), echoes each submitted line as `you said: <line>`, and sets the
draft aside on C-s as Claude Code does.

The tests check that:

- `gm/bagatelle-herdr-agents` lists the fake Claude and not a plain
  shell;
- `gm/bagatelle-herdr-read-agent` offers both of two fakes, the one sent
  to last first, and returns the pick, also under ido-completing-read+
  with no empty `""` choice;
- text sent with `gm/bagatelle-herdr-send` shows up on the agent's
  screen (`herdr-agent-read`);
- `herdr-agent-prompt` keeps a half-typed draft: herdr.el sends C-s, the
  message is submitted, and the draft comes back;
- `gm/bagatelle-herdr-send` does the same: with a draft typed, its text
  is submitted and the draft comes back;
- a goatbetween started from herdr.el shows its chat once labelled, and
  one that was refused says why.

## The goatbetween's tests

They come in three layers, in `goatbetween/tests/`:

| Layer | Directory | Task | What is real |
| --- | --- | --- | --- |
| Unit | `unit/` | `task test` | Nothing: emacsclient is `tests/fake-emacsclient` |
| Contract | `contract/` | `task integration-test` | A throwaway hc core; emacsclient is still the fake |
| Live | `live/` | `task integration-test` (sets `ECA_HERDR_LIVE=1`) | A throwaway hc core and a throwaway `emacs --daemon` with this repo's goatbetween file and a fake ECA chat loaded; for the module, a real ECA server (`$ECA`, default `~/.emacs.d/eca/eca`; skipped when missing) |

`hcs`'s own unit tests are in `goatbetween/tests/hcs/`, run by `task
test`. They never run hc or bd: they stub `herdr.hc` (one JSON call),
`herdr.run_hc` (every hc command), `bd.run_bd` (every bd command), or the
module function a test is not about. `launch`, `finish` and `register`
raise what failed; the tests run them through `hcs.outcome`, the one
place that says errors, as `main` does, and check what the user would
see and the exit code.

### Settings

The goatbetween's and `hcs`'s timeouts are settings, read with
[misty-config](https://github.com/gmarceau/misty-config-py) from
`goatbetween/src/eca_herdr_goatbetween/config/default.yml`, which says
what each one is, deep-merged with a `local.yml` beside it when there is
one (git ignores it). Each entry point loads them once and passes them
down; bad settings are said on stderr, exit 2. The tests use the
shipped ones (`tests/support.py`).

### The fake emacsclient

The fake emacsclient (fixture `fake_emacsclient`) writes each call's
arguments to a log and answers from a list of scripted answers, chosen
by text in the `-e` expression. An answer can replace the list when it
is given (`then`), as a submit makes an idle chat run.

### The throwaway core

The `hc_core` fixture starts a core with its own HOME and XDG
directories and a socket in a private directory under `/private/tmp`.
It stops the core and deletes its files at the end. The core you use
every day is never touched.

- It needs `hc` on `PATH` (or `$HC`). The contract layer warns when `hc
  --version` differs from `test/fixtures/hc-version`. Re-run `task
  integration-test` after an hc update.
- `hc run` gives the new terminal the core's environment, not the
  caller's: pass settings to a program under test as arguments.

### The throwaway Emacs

The `emacs_daemon` fixture starts `emacs -Q` as a daemon with its own
HOME, `user-emacs-directory` and a server socket in a private directory
under `/private/tmp`, and kills it at the end.

It loads `tests/live/fake-eca/eca-chat.el` as ECA: no ECA server and no
model, only the few ECA functions the goatbetween file calls. The tests
call its `fake-eca-` functions to add a chat, set its status, list the
prompts it got, end its turn (sending a queued prompt, as ECA does) or
kill it, and read its count of the stops of its turn.

### The ECA module's live tests

The module's live tests (`live/test_eca_module.py`) start the real `eca
server` with only that module added, a config of their own and their own
XDG directories, which keep it off your config and logins.

- Its one model is a fake provider, so a prompt
  that reached a model would fail at once rather than call a real one.
  `/hc-registration` answers without a model.
- A `chatStart` hook in that config runs a shell command of the chat's
  own, and a fake `hc` on its `PATH` makes the herdr tab lookup fail.

### herdr.el with ECA chats

`live/test_herdr_el.py` checks [ECA chats in herdr.el](herdr-el.md) in a
real Emacs running herdr.el and the fake ECA, on a real core: herdr.el
lists a goatbetween and sends to it, and its own start and resume run
the goatbetween from the core's `PATH`, with the resume picker offering
the chats.

## Recording fixtures

Re-record the fixtures after an hc or herdr.el upgrade:

```sh
task fixtures:record
git diff test/fixtures/
task test
```

`scripts/record-fixtures.sh` needs `hc` and `python3`. It starts a
throwaway core with its own home and socket, plus a second core reached
as the machine `box`. On them it runs:

- fake `claude`, `codex` and `pi` scripts;
- a plain zsh;
- a claude that exits;
- a claude on `box`;
- a fake goatbetween (a program named `goat` that reports its status as
  app `eca`).

It saves the `terminal.list` answers as
`test/fixtures/terminal-list.json` (live terminals) and
`terminal-list-all.json` (with `all: true`), and `hc --version` as
`test/fixtures/hc-version`, then stops both cores. The temporary
directory is written as `/fixture` and the host name as `host`.

To run the tests on other fixtures, set `BAGATELLE_FIXTURES_DIR`.
