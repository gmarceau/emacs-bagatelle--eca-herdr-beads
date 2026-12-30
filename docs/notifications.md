# Notifications from ECA chats

An ECA chat that needs you raises a desktop notification. The values of
`gm/bagatelle-notify-on-finish` are in the
[README](../README.md#notifications).

## What notifies, and what it shows

A notification comes when a tool call waits for your approval, when the
agent asks you a question (ECA's `ask_user` tool), and when the chat's
turn ends.

- The title is `ECA`, and the subtitle is the chat's workspace folder
  name.
- For a question, the body is the question.
- For an approval, the body is the tool and its main argument:
  `shell_command: rm -rf build`, `edit_file: src/main.clj`. MCP tools
  show as `server/tool`.
- For a turn end, the body is `Finished: ` and the chat's title, or
  `Finished` alone when the chat has no title.
- The body is on one line, cut at 160 characters with `...`. On macOS
  the sound is `Morse`.
- One tool call notifies once, even when it waits for approval and then
  asks its question.

It runs inside Emacs, from ECA's own hooks, so there is no ECA hook to
set up in ECA's `config.json`. On macOS it starts `osascript` and does
not wait for it. A failed notification is ignored and never breaks a
chat.

## Other systems

Other systems get no notification until you set
`gm/bagatelle-notify-function` to a function of title, subtitle and
body, for example one that calls `notifications-notify`.

## Turn ends

An approval or a question always notifies. For a turn end,
`gm/bagatelle-notify-on-finish` says when. To change it, run `M-x
customize-variable RET gm/bagatelle-notify-on-finish`, or add a line to
the package's `use-package` block:

```elisp
:custom (gm/bagatelle-notify-on-finish 'hidden)
```

The limits:

- A turn you stopped does not notify. Nor does a turn followed at once
  by a queued prompt: the chat is still working.
- A turn that ended on an error notifies like any other.
- `background` trusts what `frame-focus-state` reports: any answer but
  focused counts as not focused.
- `hidden` does not know which app is in front. A chat shown in a frame
  that is visible but behind another app counts as shown, and does not
  notify.
