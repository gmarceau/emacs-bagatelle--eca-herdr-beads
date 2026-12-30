"""bd (beads), as hcs uses it: read a bead, claim it for its child."""
from collections.abc import Sequence

import pydash as py_
from plumbum import CommandNotFound, local
from plumbum.commands.processes import ProcessTimedOut
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from eca_herdr_goatbetween.errors import BdError


class Bead(BaseModel):
    """A bead as `bd show --json` gives it; the fields not named here are ignored."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str | None = None
    description: str | None = None
    design: str | None = None
    notes: str | None = None


_SHOWN: TypeAdapter[list[Bead]] = TypeAdapter(list[Bead])


def run_bd(args: Sequence[str], cwd: str,
           timeout: float | None = None) -> tuple[int, str, str]:
    """Run bd with `args` in `cwd`: its exit code, stdout and stderr, whatever the code.
    plumbum's CommandNotFound, ProcessTimedOut past `timeout` seconds, and
    OSError go to the caller."""
    with local.cwd(cwd):
        code, out, err = local["bd"][tuple(args)].run(retcode=None, timeout=timeout)
    return int(code), str(out), str(err)


def read_bead(cwd: str, bead: str) -> Bead:
    """The bead as one bd show --json in the children's cwd gives it. Raises
    BdError when bd fails (a missing bead, no beads db there) or prints no
    bead; plumbum's CommandNotFound goes to the caller."""
    code, out, err = run_bd(["show", bead, "--json", "--brief-deps"], cwd)
    if code != 0:
        raise BdError("show", why(code, out, err))
    try:
        return _SHOWN.validate_json(out)[0]
    except (ValidationError, IndexError) as failed:
        raise BdError("show", f"bd show printed no bead: {out.strip()[:200]}") from failed


def claim(cwd: str, bead: str, timeout: float) -> None:
    """Claim the bead for its child (bd update --claim in the children's cwd,
    as the user, like the child itself would). Raises BdError when bd
    refuses; plumbum's CommandNotFound, and its ProcessTimedOut past
    `timeout` seconds, go to the caller."""
    code, out, err = run_bd(["update", bead, "--claim"], cwd, timeout=timeout)
    if code != 0:
        raise BdError("update --claim", why(code, out, err))


def why(code: int, out: str, err: str) -> str:
    """Why bd failed, in one line: its Error: line, which may follow a
    notice; else its last line on stderr but a Hint: (with --json, stdout
    holds the error again, as JSON); else on stdout; else its exit code."""
    def lines(text: str) -> list[str]:
        stripped = (line.strip() for line in text.splitlines())
        return [line for line in stripped if line and not line.startswith("Hint:")]

    return (py_.find(lines(f"{err}\n{out}"), lambda line: line.startswith("Error"))
            or py_.last(lines(err) or lines(out))
            or f"bd exited {code}")
