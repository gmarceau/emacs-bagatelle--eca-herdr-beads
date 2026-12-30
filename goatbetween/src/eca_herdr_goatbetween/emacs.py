"""Talk to Emacs through emacsclient."""

# subprocess runs only the detached emacsclient of `Emacs.eval_detached`, which
# plumbum cannot: that call must stop waiting at a timeout and leave the
# emacsclient running, but plumbum's timeouts (`run`, `wait`) kill the
# process, and its `popen` gives no typed `communicate(timeout=...)`.
import subprocess
from dataclasses import dataclass

from plumbum import local
from plumbum.commands.processes import ProcessTimedOut

# Seconds Emacs has to answer, unless a call allows more: past this it
# is taken for hung (specs/goatbetween.allium, config emacs_timeout).
EMACS_TIMEOUT = 10.0


class EmacsError(Exception):
    """emacsclient failed, or Emacs did not answer in time."""


class EmacsTimeout(EmacsError):
    """Emacs did not answer in time: it may still evaluate the expression."""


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
        past that, emacsclient is killed and `EmacsTimeout` raised.  Emacs
        may still evaluate `expr` later.
        """
        limit = self.timeout if timeout is None else timeout
        try:
            code, out, err = local[self.client][self.args(expr)].run(retcode=None, timeout=limit)
        except ProcessTimedOut as timed_out:
            raise EmacsTimeout(f"Emacs gave no answer within {limit:g} s") from timed_out
        if code != 0:
            raise EmacsError(f"emacsclient exited {code}: {err.strip()}")
        return str(out).strip()

    def args(self, expr: str) -> list[str]:
        """Return the arguments of an emacsclient that evaluates `expr`."""
        return (["-s", self.socket] if self.socket else []) + ["-e", expr]

    def eval_detached(self, expr: str, wait: float) -> str | None:
        """Evaluate `expr` from an emacsclient in a session of its own.

        Return what it prints, stripped, or None when it has not answered
        within `wait` seconds: it then goes on waiting, also once this
        process is gone.  Emacs drops a request whose emacsclient died
        before Emacs read it, and `hc kill` signals the herdr tab's whole
        process group: this emacsclient is not in it, so a busy Emacs
        still gets `expr` once it is free.  Raise `EmacsError` when
        emacsclient fails within `wait`.
        """
        client = subprocess.Popen(
            [self.client, *self.args(expr)], start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            out, err = client.communicate(timeout=wait)
        except subprocess.TimeoutExpired:
            return None
        if client.returncode != 0:
            raise EmacsError(f"emacsclient exited {client.returncode}: {err.strip()}")
        return out.strip()
