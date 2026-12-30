"""bd (beads), as hcs uses it: read a bead, claim it for its child."""
import json
import subprocess
from typing import Any


def read_bead(cwd: str, bead: str) -> Any:
    """The bead as one bd show --json in the children's cwd gives it, or {}
    when bd can't (missing bead, no beads db there, bd trouble): then the
    child gets the bare id, and no Model: line."""
    try:
        out = subprocess.run(["bd", "show", bead, "--json", "--brief-deps"], cwd=cwd,
                             capture_output=True, text=True, check=True)
        return json.loads(out.stdout)[0]
    except Exception:  # a failed lookup never blocks a launch
        return {}


def claim(cwd: str, bead: str) -> str | None:
    """Claim the bead for its child (bd update --claim in the children's cwd,
    as the user, like the child itself would): None when claimed, else why
    not, in one line: bd's Error: line, which may follow a notice, else its
    last line."""
    try:
        out = subprocess.run(["bd", "update", bead, "--claim"], cwd=cwd,
                             capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as err:
        return str(err)
    if out.returncode == 0:
        return None
    said = [line.strip() for line in (out.stderr + out.stdout).splitlines() if line.strip()]
    errors = [line for line in said if line.startswith("Error")]
    if errors:
        return errors[0]
    return said[-1] if said else f"bd exited {out.returncode}"

