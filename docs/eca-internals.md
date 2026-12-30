# ECA internals this package uses

The package uses some ECA internals (names with `--`), next to ECA's
public hooks. All exist in eca 20261014.

## Pseudocode from an ECA chat

ECA has no public way to send a prompt to one given chat, read its
draft, start a chat for a given session, or read workspace folders and
chat titles (the public `eca-chat-title` gives a placeholder for an
untitled chat). For these, the command uses the internals
`eca-chat--send-prompt`, `eca-chat--prompt-content`,
`eca-chat--new-chat`, `eca-chat--get-last-buffer`,
`eca--session-workspace-folders`, `eca--sessions`, `eca-chat--title` and
`eca-chat--custom-title`.

The turn end comes from the public `eca-chat-finished-hook`, set
buffer-locally in the chat.

## The goatbetween's Emacs side

To reopen a saved chat, and to tell the server the title of a new one:

- `eca-api-request-sync` (bounded by `eca-api-response-timeout`) for
  `chat/list` and `chat/open`;
- `eca-api-request-async` for `chat/update` (the title);
- `eca-chat--begin-opening`, `eca-chat--finish-opening` and
  `eca-chat--handle-open-response`.

To keep a person's draft through a send, it reads
`eca-chat--prompt-field-start-point` and advises
`eca-chat--send-queued-prompt`.

It also uses, to find, make, drive and stop a chat: `eca--sessions`,
`eca--session-workspace-folders`, `eca--session-models`,
`eca--session-chat-agents`, `eca--session-chat-default-model`,
`eca--session-chat-default-agent`, `eca-chat--id`,
`eca-chat--chat-loading`, `eca-chat--pending-questions`,
`eca-chat--selected-model`, `eca-chat--selected-agent`,
`eca-chat--new-chat`, `eca-chat--get-last-buffer`,
`eca-chat--send-prompt`, `eca-chat--queue-prompt`,
`eca-chat--stop-prompt`, `eca-chat--invalidate-tab-line-cache`,
`eca-chat--notify-status-changed`, `eca-chat--title` and
`eca-chat--custom-title`.

## Notifications

- Approvals and questions come from the public
  `eca-chat-tool-call-functions` hook and advice after the public
  `eca-chat-handle-ask-question`. A question's workspace folder comes
  from `eca--session-workspace-folders`.
- A turn end comes from the public `eca-chat-finished-hook`, set
  globally, and the public `eca-chat-status`, which tells when the chat
  is busy again.
- The `Finished:` body reads `eca-chat--title` and
  `eca-chat--custom-title`.
- To know a turn you stopped, it uses two more internals: advice before
  `eca-chat--set-chat-loading`, and the variable
  `eca-chat--chat-loading`.
