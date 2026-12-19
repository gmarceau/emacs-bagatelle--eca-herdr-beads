"""The goatbetween's own tab in herdr-core, as `hc` sees it.

An ECA chat sends as its goatbetween's tab: when the chat runs `hc`,
ECA's module eca-module/gm_eca_herdr.clj gives the command the tab's
HC_TERMINAL_ID and HC_TERMINAL_SOCKET, so the core tags the chat's
sends with the tab, makes the tab the parent of what the chat runs,
and types its notes into the tab.  The module finds the tab by
convention, with no file between them: the goatbetween labels its tab
`eca.chat=<chat id>` and `eca.socket=<the core's socket>`.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from plumbum import CommandNotFound, local

CHAT_LABEL = "eca.chat"
SOCKET_LABEL = "eca.socket"


class HcError(Exception):
    """hc failed."""


@dataclass(frozen=True)
class OwnTab:
    """The tab this program runs in: its address `terminal` on the core at `socket`.

    `hc` is the hc to run.
    """

    terminal: str
    socket: str
    hc: str = "hc"

    @classmethod
    def of(cls, env: Mapping[str, str], hc: str = "hc") -> "OwnTab | None":
        """Return the tab the core says, in `env`, this program runs in; None outside one.

        The core sets HC_TERMINAL_ID and HC_TERMINAL_SOCKET in each of its tabs.
        """
        terminal = env.get("HC_TERMINAL_ID")
        socket = env.get("HC_TERMINAL_SOCKET")
        if not terminal or not socket:
            return None
        return cls(terminal, socket, hc)

    def label(self, chat_id: str) -> None:
        """Label this tab as the tab of chat `chat_id`; raise `HcError` when hc fails."""
        args = ["label", "--json", self.terminal,
                f"{CHAT_LABEL}={chat_id}", f"{SOCKET_LABEL}={self.socket}"]
        try:
            with local.env(HC_SOCKET=self.socket):
                code, _out, stderr = local[self.hc][args].run(retcode=None)
        except (CommandNotFound, OSError) as err:
            raise HcError(f"{self.hc} not found: {err}") from err
        if code != 0:
            raise HcError(f"hc label exited {code}: {stderr.strip()}")
