"""The `eca-herdr-goatbetween` command: run in a herdr-core tab for one ECA chat.

`hc run` does not pass the caller's environment to the new tab, so every
setting is an option.
"""

import os
import sys

from plumbum import cli

from eca_herdr_goatbetween.chat import Chats
from eca_herdr_goatbetween.emacs import Emacs
from eca_herdr_goatbetween.goatbetween import Goatbetween


class GoatbetweenApp(cli.Application):
    """Stand in for the ECA chat CHAT (its id or its title) in this tab.

    With no chat of that id or title, create one titled CHAT in the ECA
    session whose workspace holds --cwd, else in any running session.
    Exits when the chat buffer is killed.
    """

    PROGNAME = "eca-herdr-goatbetween"

    socket = cli.SwitchAttr("--socket", str, help="the Emacs server socket")
    emacsclient = cli.SwitchAttr("--emacsclient", str, default="emacsclient",
                                 help="the emacsclient to run")
    cwd = cli.SwitchAttr("--cwd", str, help="where a new chat works (default: here)")
    interval = cli.SwitchAttr("--interval", float, default=1.0,
                              help="seconds between two polls")

    def main(self, chat: str) -> int:
        """Poll CHAT until its buffer is killed."""
        emacs = Emacs(client=self.emacsclient, socket=self.socket)
        return Goatbetween(Chats(emacs), chat, self.cwd or os.getcwd(),
                           sys.stdout, interval=self.interval).run()


def main() -> None:
    """Entry point of the console script."""
    GoatbetweenApp.run()
