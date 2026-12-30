"""The goatbetween's own herdr tab, as `hc` sees it.

An ECA chat sends as its goatbetween's herdr tab: when the chat runs
`hc`, ECA's module goatbetween/eca-module/gm_eca_herdr.clj gives the
command that tab's HC_TERMINAL_ID and HC_TERMINAL_SOCKET, so the core
tags the chat's sends with it, makes it the parent of what the chat
runs, and types its notes into it.  The module finds the herdr tab by
convention, with no file between them: the goatbetween labels it
`eca.chat=<chat id>` and `eca.socket=<the core's socket>`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from plumbum import CommandNotFound
from plumbum.commands.processes import ProcessTimedOut
from pydantic import ValidationError

from eca_herdr_goatbetween.herdr import Terminals, run_hc

CHAT_LABEL = "eca.chat"
SOCKET_LABEL = "eca.socket"


class HcError(Exception):
    """hc failed."""


@dataclass(frozen=True)
class OwnTab:
    """The herdr tab this program runs in: its address `terminal` on the core at `socket`.

    `hc` is the hc to run, and `timeout` the seconds it has to answer (the
    settings' hc_timeout): past that, it is killed and `HcError` raised.
    """

    terminal: str
    socket: str
    hc: str = "hc"
    timeout: float = field(kw_only=True)

    @classmethod
    def of(cls, env: Mapping[str, str], timeout: float, hc: str = "hc") -> "OwnTab | None":
        """Return the herdr tab the core says, in `env`, this program runs in; None outside one.

        The core sets HC_TERMINAL_ID and HC_TERMINAL_SOCKET in each of its
        herdr tabs.
        """
        terminal = env.get("HC_TERMINAL_ID")
        socket = env.get("HC_TERMINAL_SOCKET")
        if not terminal or not socket:
            return None
        return cls(terminal, socket, hc, timeout=timeout)

    def run(self, *args: str) -> str:
        """Run hc with `args` on this herdr tab's core; return its output.

        Raise `HcError` when hc fails or gives no answer within `self.timeout`.
        """
        try:
            ran = run_hc(args, program=self.hc, socket=self.socket, timeout=self.timeout)
        except ProcessTimedOut as err:
            raise HcError(f"hc {args[0]} gave no answer within {self.timeout:g} s") from err
        except (CommandNotFound, OSError) as err:
            raise HcError(f"{self.hc} not found: {err}") from err
        if ran.code != 0:
            raise HcError(f"hc {args[0]} exited {ran.code}: {ran.err.strip()}")
        return ran.out

    def label(self, chat_id: str | None) -> None:
        """Label this herdr tab as the one of chat `chat_id`; raise `HcError` when hc fails or hangs.

        A `chat_id` of None takes both labels off (`key=` removes one).
        """
        if chat_id is None:
            self.run("label", "--json", self.terminal, f"{CHAT_LABEL}=", f"{SOCKET_LABEL}=")
        else:
            self.run("label", "--json", self.terminal,
                     f"{CHAT_LABEL}={chat_id}", f"{SOCKET_LABEL}={self.socket}")

    def others(self, chat_id: str) -> list[str]:
        """Return the addresses of the live herdr tabs, other than this one, of chat `chat_id`.

        Raise `HcError` when hc fails, hangs or prints no list of terminals.
        """
        out = self.run("ls", "--json", "--label", f"{CHAT_LABEL}={chat_id}")
        try:
            terminals = Terminals.model_validate_json(out).terminals
        except ValidationError as err:
            raise HcError(f"hc ls printed no list of terminals: {out.strip()!r}") from err
        return [t.address for t in terminals if t.address != self.terminal]
