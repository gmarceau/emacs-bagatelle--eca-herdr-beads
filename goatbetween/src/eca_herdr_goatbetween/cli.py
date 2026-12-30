"""The `eca-herdr-goatbetween` command: run in a herdr tab for one ECA chat.

`hc run` does not pass the caller's environment to the new herdr tab, so
every setting is an option.
"""

import asyncio
import os
import sys

from misty_config import ConfigError
from plumbum import cli, colors

from eca_herdr_goatbetween import config, tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.own_tab import OwnTab


class GoatbetweenApp(cli.Application):
    """Stand in for the ECA chat CHAT (its id or its title) in this herdr tab.

    A title matches the open and the saved chats without regard to case:
    "qa twin" finds "QA Twin".  When several chats have the title, it
    exits 1 and lists their ids.  An id is matched exactly.  With no
    chat of that id, it exits 1 and makes no chat.

    With no chat of that title, create one titled CHAT, exactly as
    typed, in the ECA session whose workspace holds --cwd.  With --new
    instead of CHAT, always create a new chat there, untitled: ECA
    titles it from its first prompt, and --model and --agent pick its
    model and agent among those the ECA session offers (it exits 1 on
    one it does not offer, and when given with CHAT).  When no ECA
    session holds --cwd, it exits 1 and makes no chat.  The
    subagent-eca template runs this: unless a text is sent to it
    first, the herdr tab reports no status until it has its chat, and
    herdr-core holds the template's first message (the task) until
    then.

    Text pasted (as `hc send` does) or typed into the herdr tab goes to
    the chat as its next prompt when Enter is pressed.  Esc (`hc
    interrupt`) or Ctrl-C stops the chat's turn; with no turn running,
    Ctrl-C says how to leave.  With no terminal on stdin it reads
    nothing.  A text sent before the chat is found makes the herdr tab
    report working, and goes to the chat if it is found in time.

    Exits when the chat buffer is killed.  Ctrl-D on an
    empty line leaves: it exits 0 and the chat stays open in Emacs, its
    turn going on.  But Emacs closes a chat it created or reopened for
    this goatbetween when Ctrl-D comes before the chat is found, or
    within gm/bagatelle-goatbetween-orphan-delay (2) seconds of it.  A
    hangup (`hc kill`) or SIGTERM stops the chat,
    kills its buffer and exits 0.  When it ends in a shell that lives
    on, it takes its labels off that shell first, so the chat can get
    another herdr tab at once.

    A chat that has a live herdr tab already gets no second one: this
    exits 1, naming that herdr tab, and leaves the chat open.

    When this runs in a herdr tab that Herdr does not show (no
    herdr.space label: started from herdr.el's dashboard, or by `hc run`
    by hand), it labels it herdr.space=<the Herdr space of --cwd's
    project, as hcs picks it> and herdr.tab=tab-<its terminal id>, so
    Herdr shows it in a new tab it names.  It does so beside the chat,
    never delaying it; a failure is said under the status line.  A core
Herdr never ran on (no Herdr layout) gets no such labels.

    When this runs in a herdr tab, it labels that herdr tab
    eca.chat=<the chat's id> and eca.socket=<the core's socket>: ECA's
    module gm/eca-herdr then runs the chat's shell commands as this
    herdr tab, so its `hc send` and `hc run` go out as the herdr tab and
    the notes of what it ran come back here, as the chat's next prompt.
    """

    PROGNAME = "eca-herdr-goatbetween"
    USAGE = "    {progname} [SWITCHES] CHAT\n    {progname} [SWITCHES] --new\n"

    socket = cli.SwitchAttr("--socket", str, help="the Emacs server socket")
    emacsclient = cli.SwitchAttr("--emacsclient", str, default="emacsclient",
                                 help="the emacsclient to run")
    cwd = cli.SwitchAttr("--cwd", str, help="where a new chat works (default: here)")
    interval = cli.SwitchAttr("--interval", float, default=1.0,
                              help="seconds between two polls")
    hc = cli.SwitchAttr("--hc", str, default="hc", help="the hc to run")
    new = cli.Flag("--new", help="stand in for a new chat, instead of CHAT")
    model = cli.SwitchAttr("--model", str, default="",
                           help="the new chat's model (default: the ECA session's)")
    agent = cli.SwitchAttr("--agent", str, default="",
                           help="the new chat's agent (default: the ECA session's)")

    def main(self, chat: str = "") -> int:
        """Stand in for CHAT, or a new chat, until its buffer is killed."""
        if (chat == "") != self.new:
            print("eca-herdr-goatbetween: give either CHAT or --new", file=sys.stderr)
            return 2
        settings = config.load().goatbetween
        emacs = Emacs(client=self.emacsclient, socket=self.socket, timeout=settings.emacs_timeout)
        return asyncio.run(tab.run(Chats(emacs), chat or None, self.cwd or os.getcwd(),
                                   sys.stdout, interval=self.interval,
                                   own=OwnTab.of(os.environ, settings.hc_timeout, self.hc),
                                   model=self.model, agent=self.agent,
                                   attach_timeout=settings.attach_timeout,
                                   layout_timeout=settings.layout_timeout))


def main() -> None:
    """Entry point of the console script: bad settings (config/default.yml
    and local.yml beside it) are said on stderr, in red, exit 2."""
    try:
        GoatbetweenApp.run()
    except ConfigError as err:
        said = f"eca-herdr-goatbetween: bad settings: {err}"
        print(colors.red | said if sys.stderr.isatty() else said, file=sys.stderr)
        sys.exit(2)
