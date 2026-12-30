"""bd (beads), as hcs uses it: read a bead, claim it for its child."""
from collections.abc import Sequence

from plumbum import CommandNotFound, local
from plumbum.commands.processes import ProcessTimedOut
from pydantic import BaseModel, ConfigDict, TypeAdapter

# Seconds bd has to claim a bead.
CLAIM_TIMEOUT = 60.0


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


def read_bead(cwd: str, bead: str) -> Bead | None:
    """The bead as one bd show --json in the children's cwd gives it, or None
    when bd can't (missing bead, no beads db there, bd trouble, an answer
    that is no bead): then the child gets the bare id, and no Model: line."""
    try:
        code, out, _err = run_bd(["show", bead, "--json", "--brief-deps"], cwd)
        return _SHOWN.validate_json(out)[0] if code == 0 else None
    except Exception:  # a failed lookup never blocks a launch
        return None


def claim(cwd: str, bead: str) -> str | None:
    """Claim the bead for its child (bd update --claim in the children's cwd,
    as the user, like the child itself would): None when claimed, else why
    not, in one line: bd's Error: line, which may follow a notice, else its
    last line."""
    try:
        code, out, err = run_bd(["update", bead, "--claim"], cwd, timeout=CLAIM_TIMEOUT)
    except CommandNotFound:
        return "bd not found on PATH"
    except (OSError, ProcessTimedOut) as failed:
        return str(failed)
    if code == 0:
        return None
    said = [line.strip() for line in (err + out).splitlines() if line.strip()]
    errors = [line for line in said if line.startswith("Error")]
    if errors:
        return errors[0]
    return said[-1] if said else f"bd exited {code}"
