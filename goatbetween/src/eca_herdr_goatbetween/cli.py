"""The `eca-herdr-goatbetween` command: run in a herdr-core tab for one ECA chat.

`hc run` does not pass the caller's environment to the new tab, so every
setting is an option.
"""

import asyncio
import os
import sys

from plumbum import cli

from eca_herdr_goatbetween import tab
from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs


class GoatbetweenApp(cli.Application):
    """Stand in for the ECA chat CHAT (its id or its title) in this tab.

    With no chat of that id or title, create one titled CHAT in the ECA
    session whose workspace holds --cwd, else in any running session.
    Exits when the chat buffer is killed.  Text pasted (as `hc send`
    does) or typed into the tab goes to the chat as its next prompt when
    Enter is pressed.  Esc (`hc interrupt`) or Ctrl-C stops the chat's
    turn; a hangup (`hc kill`) or SIGTERM stops it, kills its buffer and
    exits 0.
    """

    PROGNAME = "eca-herdr-goatbetween"

    socket = cli.SwitchAttr("--socket", str, help="the Emacs server socket")
    emacsclient = cli.SwitchAttr("--emacsclient", str, default="emacsclient",
                                 help="the emacsclient to run")
    cwd = cli.SwitchAttr("--cwd", str, help="where a new chat works (default: here)")
    interval = cli.SwitchAttr("--interval", float, default=1.0,
                              help="seconds between two polls")

    def main(self, chat: str) -> int:
        """Stand in for CHAT until its buffer is killed."""
        emacs = Emacs(client=self.emacsclient, socket=self.socket)
        return asyncio.run(tab.run(Chats(emacs), chat, self.cwd or os.getcwd(),
                                   sys.stdout, interval=self.interval))


def main() -> None:
    """Entry point of the console script."""
    GoatbetweenApp.run()
