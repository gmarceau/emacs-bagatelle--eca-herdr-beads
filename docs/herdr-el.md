# ECA chats in herdr.el

[herdr.el](https://github.com/srnnkls/herdr.el) sees ECA chats through
their [goatbetweens](goatbetween.md) (their herdr tabs), like any other
agent.

## The harness

The package's herdr file registers the goatbetween as a herdr.el
harness, `eca-herdr-goatbetween` (label "ECA"), and maps the app `eca`
the herdr tabs report to it in `herdr-agent-app-kinds`.

- The harness is named after the program because herdr.el starts a
  harness by running its name. The herdr tab still shows as agent `eca`
  in `hc ls`.
- herdr.el's harness column shows `eca-herdr-goatbetween`, since
  herdr.el shows the kind there, not the label.
- Setting `herdr-agent-app-kinds` yourself after the package loads drops
  the mapping: goatbetweens would then show as agent `eca`, and
  visiting one would attach its herdr tab in a terminal instead of
  showing the chat.

## Lists and sends

herdr.el's lists, pickers and dashboard show ECA chats. `C-c e h` and
herdr.el's own send commands send to them. The harness has no stash key.

## Visiting a chat

Visiting an ECA chat from herdr.el shows the chat's own Emacs buffer,
not its herdr tab in a terminal. This covers `RET`, `o` or a click on
its dashboard row, and `herdr-toggle-agent`, `herdr-switch-agent` and
`herdr-attach-agent`. Other harnesses still attach their terminal.

The chat is the one whose id the herdr tab's `eca.chat` label names
(`gm/bagatelle-herdr-harness--show-chat`, on herdr.el's
`herdr-attach-functions`). A herdr tab with no `eca.chat` label yet, or
whose chat has no open buffer, is a `user-error`; there is no fallback
to a terminal.

## Starting a chat

Starting the harness from herdr.el runs `eca-herdr-goatbetween --new`
in the project: a new chat, in the ECA session whose workspace holds it.
With no such session it fails.

On herdr.el's dashboard, the package makes the keys that start an
agent ask for the harness every time, whatever the row at point:

- `n` asks "Harness", offering `eca-herdr-goatbetween`, and starts
  the agent: `RET` alone starts an ECA chat.
- `r` asks for the harness to resume, offering the row's harness, or
  `eca-herdr-goatbetween` away from a row.
- In the Terminals section, `n` still opens a terminal without asking.

`N`, herdr.el's new-agent menu, is left as herdr.el has it: it opens
with the row's harness, or `herdr-status-new-harness` away from a row,
and `-h` changes it.

Any other harness can be typed at the prompt. herdr.el's own
`herdr-status-new-harness` is left alone: the package does not set it.

The dashboard's key help (`?`) still labels `n` with the harness of the
row at point, as herdr.el words it.

## Resuming a chat

Resuming runs `eca-herdr-goatbetween CHAT`. Its picker
(`gm/bagatelle-herdr-harness-resumable-chats`) offers the ECA chats of the
directory's sessions, newest first, each once:

- those open in Emacs (`gm/bagatelle-goatbetween-chats-in`);
- those closed but kept by the sessions' ECA servers (`chat/list`,
  `gm/bagatelle-goatbetween-saved-chats-in`);
- less those that already have a live goatbetween, matched by its herdr
  tab's `eca.chat` label.

Picking a closed chat reopens it.

- Only the servers of the sessions that hold the directory are asked,
  each waited for at most `gm/bagatelle-goatbetween-open-timeout` seconds.
  One that fails or does not answer in time is a `user-error` that names
  it.
- When every chat has a herdr tab, resuming is a `user-error` that says
  there is none to resume.
- When herdr-core cannot list its herdr tabs, resuming fails rather than
  offer every chat. The goatbetween still refuses a chat that has a
  herdr tab.

## What Emacs does on start and resume

herdr.el normally holds Emacs, on start and resume, until the new herdr
tab reports its status. A goatbetween reports nothing until this same
Emacs gave it its chat, so the two would wait on each other.

To avoid that, the package advises `herdr-agent-start-session` to start
the goatbetween harness with `:wait nil` (as herdr.el's dashboards start
agents), and herdr.el takes up the herdr tab's status once it comes. The
same advice passes `:attach nil`: the chat is already an Emacs buffer,
so start and resume (`herdr-agent-start`, `herdr-agent-resume`, the
dashboard) show no terminal and load no terminal backend.

Instead, Emacs then goes to the chat's buffer, as visiting its row does.
A timer looks at the new herdr tab, without waiting for herdr-core's
answer, until it has its `eca.chat` label.

- Should the goatbetween end first (the chat has a herdr tab already, or
  no ECA session holds the folder), Emacs shows the last line it
  printed, which says why.
- After `gm/bagatelle-herdr-harness-chat-start-seconds` (30) without either,
  Emacs says the herdr tab has no chat.

herdr.el labels the terminals it starts with `ws` only, so Herdr would
not show the herdr tab. The goatbetween gives itself a place in Herdr
(see [its place in Herdr](goatbetween.md#its-place-in-herdr)): a new
tab in its project's Herdr space. herdr.el's other harnesses (Claude,
Codex) started from the dashboard still get no tab in Herdr.

Chats started by `hcs`, `hc run` or another agent do not go through
herdr.el: they stay in the background
(`gm/bagatelle-goatbetween-display-chats`).

## The goatbetween on the core's PATH

For start and resume, `eca-herdr-goatbetween` must be on herdr-core's
`PATH` (the core's own environment, as the core was started). The
[install steps](install-eca-herdr.md) install it there.

From a checkout, `task install:goatbetween` installs it with `uv tool
install --force --editable` into `~/.local/bin`, with `hcs`.
