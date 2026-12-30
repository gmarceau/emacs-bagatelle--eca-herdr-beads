# The goatbetween: stopping, leaving and killing

This page is about a [goatbetween](goatbetween.md), the herdr tab of an
ECA chat. The examples use a herdr tab named `fix`.

## Stopping the turn

`hc interrupt fix` presses Esc. Esc, or Ctrl-C, in the herdr tab stops
the chat's running turn, as `eca-chat-stop-prompt` does (which also cancels questions the
turn waits on), and keeps the draft in the editor. The chat goes
`stopping` (`working`), then `idle`, and `hc interrupt` answers
`{"key":"esc","outcome":"stopped"}`.

A chat with no turn running is left alone; a chat that is already
`stopping` counts as one. After a Ctrl-C, the herdr tab then says that
Ctrl-D leaves it.

## Leaving with Ctrl-D

Ctrl-D on an empty line leaves: the goatbetween exits 0, and the chat
stays open in Emacs, a running turn going on, with no herdr tab. This is
how to leave a goatbetween run by hand in a shell.

- A message the herdr tab was handing to Emacs when Ctrl-D came is
  handed over first. If it did not get through, the goatbetween says so
  as it exits.
- Ctrl-D before the chat is found leaves too, once Emacs answers. Emacs
  closes a chat it opened for that goatbetween (see
  [Killing](#killing-the-herdr-tab)).
- Emacs also closes a chat that was not open before this goatbetween
  came, when the goatbetween exits within
  `gm/bagatelle-goatbetween-orphan-delay` (2) seconds of getting it.
- Run by hand in a shell that lives on, the goatbetween, once it exits
  after Ctrl-D or because its chat was closed, takes the `eca.chat` and
  `eca.socket` labels off that shell first. hc stops listing the shell
  as an `eca` agent, so the chat can get a new herdr tab at once.

With no terminal on stdin, the goatbetween reads no keys: it only polls
the chat, until the chat is closed or a hangup.

## Killing the herdr tab

`hc kill fix` hangs the herdr tab up, sends SIGTERM half a second later,
and SIGKILL after a second. On the hangup (or the SIGTERM) the
goatbetween stops the chat's turn, closes the chat and exits 0.

- It does not wait for Emacs to answer anything it asked before.
- If Emacs is busy, it closes the chat when it is free: the goatbetween
  sends the close from an emacsclient that hc does not kill with the
  herdr tab, and waits at most half a second for the answer.
- A herdr tab can be killed while it is still finding its chat
  (reopening a saved chat can take seconds). It is gone before Emacs
  answers, so Emacs closes the chat itself: the goatbetween gives Emacs
  its pid, and Emacs closes a chat it opened for a goatbetween that no
  longer runs. It looks as the attach ends, and again
  `gm/bagatelle-goatbetween-orphan-delay` (2) seconds later, and says so
  in `*Messages*`. A chat that was open before the herdr tab came stays
  open, and so does a chat another tab took over meanwhile.

Closing a chat does not delete it. As when you kill a chat buffer
yourself, ECA keeps the chat on its server, where it can be resumed. To
delete it, use `eca-chat-delete` in Emacs.

## What hc does when the herdr tab ends

However the herdr tab ends (its chat buffer killed in Emacs, `hc kill`,
or Ctrl-D), hc marks it `finished`. After `hc kill` the herdr tab's
`reason` is `killed`, else `exited`.

When the herdr tab was started by another terminal (`hc run` from inside
one), hc also types a note into that parent:

```text
<hc>t2 fix exited (exit 0). Read: hc read t2</hc>
```
