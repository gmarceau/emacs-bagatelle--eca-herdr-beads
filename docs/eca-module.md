# The chat sends as its herdr tab

What an ECA chat runs with `hc` goes out as the chat's
[goatbetween](goatbetween.md), its herdr tab. This makes the chat an
agent like any other in herdr-core:

- Its `hc send` arrives tagged with the herdr tab, as `<hc from="t2
  fix">…</hc>`, and the receiver can answer with `hc send t2 …`.
- What it starts with `hc run` is the herdr tab's child. When the child
  exits, the core types its note (`<hc>t5 kid exited (exit 0). Last
  lines: … Read: hc read t5</hc>`) into the herdr tab, and the
  goatbetween hands it to the chat as its next prompt: the chat is woken
  with a new turn.
- `hc wait --children any` (or `all`) from the chat waits on its own
  children.

This takes two pieces, which find each other by convention, with no file
between them: the labels the goatbetween puts on its herdr tab, and the
ECA module that reads them.

## The labels

Once it has found its chat, the goatbetween labels its own herdr tab
`eca.chat=<chat id>` and `eca.socket=<the core's socket>` (`hc label`;
`--hc` names the hc to run). When hc fails, the status line says `hc
error, retrying` and it tries again at the next poll.
Outside a herdr tab it labels nothing.

## The ECA module

The ECA module `gm/eca-herdr`, in `goatbetween/eca-module/gm_eca_herdr.clj`, handles
ECA's `:shell/before-exec` event, which runs before a shell command ECA
runs.

For the command's chat, it runs `hc ls --label eca.chat=<chat id>` and
`hc get` on the herdr tab found. It then sets the command's
`HC_TERMINAL_ID` to the tab's address and `HC_TERMINAL_SOCKET` to its
`eca.socket`. hc needs both, and an address: a herdr tab's name in
`HC_TERMINAL_ID` is not taken as the sender.

- A command of a chat with no herdr tab, or of no chat, gets both
  variables empty, which hc reads as unset. Otherwise it would send as
  the terminal Emacs was started from.
- When the lookup fails (hc missing, failing or printing no
  JSON, or a herdr tab with no `eca.socket`), the module cannot tell
  whether the chat has a tab: the chat's `hc` commands then fail and
  print why (`gm/eca-herdr: hc refused: …`, exit 1).
- The module does this by running the command after an exported bash
  function `hc`, so the chat's other commands run as usual even when the
  core is down.
- An `hc` called by its full path is not caught, and sends as nobody.
- `/hc-registration` in a chat shows what its commands get, or why its
  `hc` fails.
- The lookup costs two `hc` calls per shell command of a chat with a
  herdr tab, and one for a chat with none.

## Install

Copy or link the module's file into `~/.config/eca/modules/` (or
`$XDG_CONFIG_HOME/eca/modules/`).

From a checkout, `task install:eca-module` makes the link. Run it from
the checkout that stays, as the link points into it.
