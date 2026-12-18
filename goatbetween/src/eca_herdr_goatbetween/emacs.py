"""Talk to Emacs through emacsclient."""

from dataclasses import dataclass

from plumbum import local


class EmacsError(Exception):
    """emacsclient failed."""


@dataclass(frozen=True)
class Emacs:
    """An Emacs server reached with CLIENT (an emacsclient), on SOCKET if given."""

    client: str = "emacsclient"
    socket: str | None = None

    def eval(self, expr: str) -> str:
        """Evaluate EXPR in Emacs and return what emacsclient prints, stripped."""
        args = (["-s", self.socket] if self.socket else []) + ["-e", expr]
        code, out, err = local[self.client][args].run(retcode=None)
        if code != 0:
            raise EmacsError(f"emacsclient exited {code}: {err.strip()}")
        return str(out).strip()
