# The goatbetween: sending to the chat

This page is about a [goatbetween](goatbetween.md), the herdr tab of an
ECA chat. The examples use a herdr tab named `fix`.

Under the status line the herdr tab has a one-line editor, so `hc read`
shows two lines:

```text
ECA chat "Fix the tests" · idle · no transcript here: instead of hc read, ask it to hc send you its result
> 
```

`hc send fix "Run the tests"` pastes the text and presses Enter. The
herdr tab turns on bracketed paste, so a pasted text arrives whole,
newlines included, and Enter sends it to the chat as its next prompt,
exactly as it came. The `<hc from="t3 lead">…</hc>` envelope the core
puts around a message from another agent, and the `<hc>…</hc>` notes it
types about exited children, reach the chat unchanged.

A person can type into the herdr tab too (`hc attach fix`):

| Key | What it does |
| --- | --- |
| Backspace | Edits the line |
| Enter | Sends the line; a blank line is not sent |
| Esc, Ctrl-C | Stops the chat's turn (see [stopping](goatbetween-stopping.md)) |
| Ctrl-D on an empty line | Leaves the herdr tab (see [stopping](goatbetween-stopping.md)) |
| Ctrl-D with text on the line | Deletes the character under the cursor |

Just after the herdr tab starts, hc holds a send until the tab's output
has settled, about a second. hc can also refuse the send ("its output
has not settled"): retry.

## Waiting for the turn

`hc send --wait fix "…"` returns when the turn that send started ends.

- A herdr tab that is `idle`, in `error`, or has not reported yet
  reports `working` as soon as Enter brings the text in, before it
  hands the text to Emacs, and `idle` once the chat is idle. A blocked
  chat stays `blocked`.
- Until Emacs has the text, the herdr tab reports no `idle`, so a poll
  that read the chat before the send cannot end the send's turn.

## Sending to a busy chat

Sending to a busy chat queues the text in ECA, which sends it when the
turn ends. Texts queued together go out as one prompt.

The herdr tab counts the turns the chat finishes. When one ends while
the chat works on (ECA sent the queued prompt), it reports a short
`idle`, so hc counts a turn ending, and `hc wait` from then on follows
the queued prompt's turn. It does so also while another send waits for
Emacs, unless that send turned a herdr tab `working` that was `idle`, in
`error` or had not reported yet (hc then saw no turn to end).

But hc ties a send to a busy herdr tab to the turn already running: `hc
send --wait` then returns when *that* turn ends, before the queued
prompt's turn. Use `hc send --if idle` to be sure, or wait again.

## Your draft in the chat's prompt

A send leaves alone what you are typing in the chat's own prompt in
Emacs. ECA's send would take that draft's @contexts with the text and
clear the prompt. To prevent that, Emacs sets the draft aside while it
sends, then puts it back, contexts and point included. The text goes out
without the draft, as sent.

For a busy chat, Emacs does the same when ECA sends the queued text at
the turn's end (around advice on `eca-chat--send-queued-prompt`, active
only in a chat where a herdr tab queued text).

## A text sent before the chat is found

A text sent before the chat is found reports `working`, waits up to 30
seconds for the chat (and the herdr tab's labels), then goes. After
that it is lost. When the attach is refused, the text is lost at once
and the herdr tab ends, printing the refusal and that the message was
not delivered.

## Lost messages

A message is lost when the chat is not found in time, when Emacs cannot
be reached, and when Emacs fails to pass it on or does not answer within
10 seconds.

- The herdr tab then stays in `error`, saying why, until a later message
  reaches the chat. Polls do not replace the error with `idle`, so a `hc
  wait` never takes the lost message for a finished turn.
- The herdr tab keeps no copy of the text: send it again.
- A text Emacs did not answer for in time may still reach the chat
  later, so the herdr tab never sends it again itself.
