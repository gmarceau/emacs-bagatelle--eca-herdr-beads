"""Talk to Emacs through emacsclient."""

from dataclasses import dataclass

from plumbum import local
from plumbum.commands.processes import ProcessTimedOut

# Seconds Emacs has to answer, unless a call allows more: past this it
# is taken for hung (goatbetween.allium, config emacs_timeout).
EMACS_TIMEOUT = 10.0


class EmacsError(Exception):
    """emacsclient failed, or Emacs did not answer in time."""


@dataclass(frozen=True)
class Emacs:
    """An Emacs server, reached by running `client` (an emacsclient) on `socket`.

    With no socket, emacsclient finds the default server.  Emacs has
    `timeout` seconds to answer a call.
    """

    client: str = "emacsclient"
    socket: str | None = None
    timeout: float = EMACS_TIMEOUT

    def eval(self, expr: str, timeout: float | None = None) -> str:
        """Evaluate `expr` in Emacs and return what emacsclient prints, stripped.

        Emacs has `timeout` seconds to answer (by default `self.timeout`);
        past that, emacsclient is killed and `EmacsError` raised.  Emacs
        may still evaluate `expr` later.
        """
        limit = self.timeout if timeout is None else timeout
        args = (["-s", self.socket] if self.socket else []) + ["-e", expr]
        try:
            code, out, err = local[self.client][args].run(retcode=None, timeout=limit)
        except ProcessTimedOut as timed_out:
            raise EmacsError(f"Emacs gave no answer within {limit:g} s") from timed_out
        if code != 0:
            raise EmacsError(f"emacsclient exited {code}: {err.strip()}")
        return str(out).strip()
