# Send text to an agent in herdr

`C-c e h` (`gm/bagatelle-herdr-send`) sends the region to an agent
running in herdr. The README has
[a summary](../README.md#send-text-to-an-agent-in-herdr) of this page.

## The text

With no region, the command reads the text in the minibuffer. RET there
on blank text shows `[Nothing to send]` and leaves the minibuffer open,
so you can keep typing.

## The agent

- herdr.el's own picker (`herdr-read-agent`) asks which agent gets the
  text. It shows state, name, harness, branch and folder, with the agent
  used last first.
- Every agent is offered: Claude Code, Codex, pi, and ECA chats. An ECA
  chat is reached through its goatbetween, a herdr tab (see
  [herdr-el.md](herdr-el.md)).
- The agent you pick becomes herdr.el's last used one, so it leads the
  next pick here and in herdr.el's own commands.

## The send

- The text is sent to the agent and submitted (`herdr-agent-prompt`),
  and the echo area says `Sent to <name>`. The agent's terminal is not
  shown, with one exception: for an agent with no stash key (Codex, pi)
  whose terminal this Emacs already holds in a buffer, herdr.el shows
  that buffer, to keep the draft in its prompt.
- A draft half typed in Claude's prompt, from Emacs or from a terminal
  attached elsewhere, is kept: herdr.el types Claude's stash key (C-s,
  then C-u) first.
- A Claude waiting on a dialog (a permission question) is refused with
  an error, since typing would answer the dialog.

## herdr.el's pickers under ido-completing-read+

herdr.el's pickers must match and give no default. With
ido-completing-read+, they would then lead with an empty `""` choice,
and RET would pick nothing. Once ido-completing-read+ loads, this
package advises `herdr-read-entry` to give the first choice as the
default while ido-completing-read+ is the `completing-read-function`.
Every herdr.el picker then leads with a real choice.

## For your own code

- `gm/bagatelle-herdr-agents` lists the agents as herdr.el entries.
- `gm/bagatelle-herdr-read-agent` picks one and returns its entry.
