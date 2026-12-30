# The goatbetween

A *goatbetween* is the herdr tab of one ECA chat (a go-between). The
herdr tab:

- shows one status line, and does not render the chat;
- reports the chat's state to the core (OSC 7501);
- carries what `hc send` types into it over to the chat in Emacs,
  through emacsclient.

The program is Python, in `goatbetween/` (a
[uv](https://docs.astral.sh/uv/) project: `uv run` sets it up on first
use). Its command is `eca-herdr-goatbetween`:

```sh
hc run --bg --name fix "$PWD"/goatbetween/.venv/bin/eca-herdr-goatbetween "Fix the tests"
```

The examples below use this herdr tab, named `fix`.

This page covers which chat the herdr tab stands for and what it
reports. Related pages:

- [Sending to the chat](goatbetween-sending.md): `hc send`, waiting for
  the turn, a busy chat, lost messages.
- [Stopping, leaving and killing](goatbetween-stopping.md): `hc
  interrupt`, Ctrl-D, `hc kill`.
- [How the chat sends as its herdr tab](eca-module.md).
- [ECA subagents](subagent-eca.md).
- [ECA chats in herdr.el](herdr-el.md).
- [The tests](development.md).

## The command line

```text
eca-herdr-goatbetween [SWITCHES] CHAT
eca-herdr-goatbetween [SWITCHES] --new
```

Given both a CHAT and `--new`, or neither, it exits 2.

| Switch | What it is |
| --- | --- |
| `--socket` | The Emacs server socket |
| `--emacsclient` | The emacsclient to run |
| `--cwd` | Where a new chat works, and the first place to look for a saved one (default: the directory it runs in) |
| `--interval` | Seconds between two polls of the chat (default 1) |
| `--hc` | The hc to run |
| `--new`, `--model`, `--agent` | A new chat: see [subagent-eca.md](subagent-eca.md) |

`hc run` does not pass your environment to the herdr tab, so the Emacs
server is chosen with `--socket` and the client with `--emacsclient`.

## Which chat

CHAT names the chat by its ECA chat id, or by its title, as
`eca-workspaces` lists it. The open chat buffers are searched first.
Once the goatbetween has found the chat, it follows it by id, so
renaming the chat does not lose it.

### By id

An id is a UUID, or the 64 hex digits of ECA's own subagent chats. It is
matched exactly.

An id that no open chat has is looked up on ECA's servers (`chat/list`):
first in the sessions whose workspace holds `--cwd`, then in the others.
The chat is then reopened (`chat/open`, as `eca-chat-resume` does). This
is how a herdr tab ended by `hc kill` is resumed.

- The chat reopens in the background, unless
  `gm/bagatelle-goatbetween-display-chats` is on.
- Emacs waits at most `gm/bagatelle-goatbetween-open-timeout` seconds
  (default 10) for each request to a server: to list its chats, then to
  reopen one.
- A server that fails does not stop the search.
- An id that no server keeps is an error, which names the servers that
  failed: the goatbetween exits 1 and makes no chat. A failed
  `chat/open` is an error too.

### By title

A title is looked for among the open chats and the chats every ECA
server keeps (`chat/list`). A saved chat with that title is reopened as
above.

- Case does not count, non-ASCII letters included: `qa twin` finds a
  chat titled `QA Twin`.
- An untitled chat has no title, so naming ECA's placeholder
  (`Empty chat`) does not find one.
- Every server must answer. When one fails, the title is an error, since
  that server might have a chat with it.
- Two chats with the title, open or saved, are an error that lists their
  ids: name one by its id. Titles that differ only by case are the same
  title, so chats titled `QA twin` and `qa TWIN` make `qa twin`
  ambiguous.

### A title that no chat has

A title that no chat has makes a new chat, with that title exactly as
typed. The chat is made in the ECA session whose workspace holds `--cwd`
(a folder that is `--cwd` or a parent of it). When no session holds
`--cwd`, that is an error: the goatbetween exits 1 and makes no chat,
rather than let the agent work in another project.

Emacs tells ECA's server the title (`chat/update`, as `eca-chat-rename`
does) when the chat's first turn ends.

## One herdr tab per chat

A chat gets one herdr tab. In a herdr tab, once it has found the chat or
made one for a new title, the goatbetween labels its tab with the chat,
then asks the core for the chat's other live tabs (`hc ls --label
eca.chat=<chat id>`). A chat made with `--new` is labelled without that
check.

- When there is one, the goatbetween takes its own label off, exits 1
  with `this chat already has herdr tab t5`, and leaves the chat open
  for that one.
- When hc cannot tell, or gives no answer within 10 seconds, it exits 1
  too.
- Of two herdr tabs attaching to one chat at once, at least one sees the
  other: both may be refused, never both kept. Start one again.
- Killed before that check, it leaves the chat alone.
- A chat open in Emacs with no herdr tab (such as a lead chat
  registering itself with `hcs register`) gets this one.

## Its place in Herdr

Herdr shows a terminal that has the labels `herdr.space` and
`herdr.tab`. `hcs launch`, `hcs resume` and `hcs register` set them as
they start a goatbetween. herdr.el's dashboard and `hc run` by hand do
not, so the goatbetween sets them itself when its herdr tab has no
`herdr.space` label:

- `herdr.space` is the Herdr space `hcs` would pick for `--cwd` (the
  folder it runs in, by default): the first space whose first terminal
  works in the same project (its git root, else the folder), else an
  id made from the project, which Herdr turns into a new space.
- `herdr.tab` is `tab-<its terminal id>`, an id Herdr does not know: a
  new tab, which Herdr names.

It does this beside finding the chat, so it never delays the herdr
tab's first report. Herdr's layout is waited for at most
`layout_timeout` seconds (30, in the settings). When hc fails or the
layout cannot be read, the herdr tab says `no Herdr tab: <why>` under
its status line, until a line is entered, and goes on, out of Herdr's
sight. A herdr tab that has a `herdr.space` label already keeps its
labels, and one on a core Herdr never ran on (no Herdr layout) gets
none.

## The status

About once a second (`--interval`) the goatbetween asks Emacs for the
chat's state and shows one line, such as:

```text
ECA chat "Fix the tests" · working · no transcript here: instead of hc read, ask it to hc send you its result
```

Each change also goes to the core as an OSC 7501 report with `app=eca`,
so `hc ls` lists the herdr tab as agent `eca`, with ECA's status mapped:

| The chat | The herdr tab reports |
| --- | --- |
| running or stopping | `working` |
| waiting for a tool approval | `blocked` (kind `permission`) |
| waiting for an answer | `blocked` (kind `question`) |
| idle | `idle` |
| any other status | `error`, and the line names the status |

An unknown status is not taken for `idle`: that would read as a finished
turn.

Unless a text is sent to it first (see
[sending](goatbetween-sending.md)), the herdr tab reports no status
until it has its chat. Its first report is the chat's own state, once
the herdr tab is labelled, or an error (Emacs cannot be reached, or hc
cannot label the tab or gives no answer within 10 seconds), so trouble
shows at once. Until then `hc ls` lists the herdr tab with no status,
and hc holds a template's first message (see
[subagent-eca.md](subagent-eca.md)).

### The terminal title

The herdr tab's terminal title (OSC 2, `title` in `hc get`) is the
chat's title, and follows a rename. Before the goatbetween finds the
chat, it is the chat asked for, or `a new chat`. Control characters in
the title become spaces, and a blank title becomes `ECA chat`.

herdr.el's pickers therefore label a herdr tab with no name (`hc run`
without `--name`) by its chat. A herdr tab with a name still shows its
name.

### When Emacs or the chat goes away

- When the chat buffer is killed, the goatbetween exits 0 and the herdr
  tab ends.
- When Emacs cannot be reached, answers a poll with an error, or gives
  no answer within 10 seconds (a hung Emacs), the line says why, the
  state is `error`, and the goatbetween keeps trying.
- Finding the chat may take longer than 10 seconds: Emacs asks each ECA
  server for its saved chats, and may reopen one. The goatbetween
  first asks Emacs how long those requests may take
  (`gm/bagatelle-goatbetween-open-timeout` each) and waits that much more.
- A refused attach (such as two chats with the title asked for, an id
  no chat has, or a chat that already has a herdr tab) makes it exit,
  with status 1.
- A new chat (`--new`) that Emacs does not create makes it exit 1 too:
  at once when Emacs cannot be reached, and also when Emacs gives no
  answer in time. Emacs may then create the chat all the same, and
  asking again could make a second one.

## The Emacs side

The goatbetween calls seven functions of the package's goatbetween file
through emacsclient. They answer in JSON, base64-encoded so that
emacsclient's printing leaves it intact.

| Function | What it does |
| --- | --- |
| `gm/bagatelle-goatbetween-open-limit` | Says how long an attach may wait on ECA's servers |
| `gm/bagatelle-goatbetween-attach` | Finds the chat by id or title, reopens a saved one, or makes one for a new title |
| `gm/bagatelle-goatbetween-create` | Makes a new chat, for `--new`, with its model and agent |
| `gm/bagatelle-goatbetween-status` | Gives the chat's state, and counts finished turns |
| `gm/bagatelle-goatbetween-submit` | Sends the text, or queues it while the chat is busy. The text goes base64 on the command line |
| `gm/bagatelle-goatbetween-stop` | Stops the turn |
| `gm/bagatelle-goatbetween-close` | Stops the turn, then kills the buffer |

`hcs launch --harness eca` calls an eighth,
`gm/bagatelle-goatbetween-choices`, for the models and agents
the session offers, to check `--model` and `--agent` before it starts
anything.
