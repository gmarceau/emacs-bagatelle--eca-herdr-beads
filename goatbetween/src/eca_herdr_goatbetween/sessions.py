"""Finding the session a bead's child had, for `hcs resume`, after its herdr
tab is gone: its Claude Code session, or its ECA chat.

A HACK, to be replaced with something proper (dotfiles-17t): hcs keeps no
record of a child's session. Instead this reads the harness's own saved
transcripts, which are not a published interface, and looks for the task
hcs gave the child ('Your name: BEAD' then 'Bead: ...', see
hcs.task_text) at the start of the first user message. Other transcripts
merely mention it (the lead's, a reviewer's, this one's): they are not
the child's. Of the transcripts that are, the most recent one to have
worked on the bead wins: the one whose last entry is the latest (a
file's mtime can be off: the harness touches old files)."""
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from plumbum import LocalPath

from eca_herdr_goatbetween.herdr import home


@dataclass(frozen=True)
class Session:
    """A child's saved session: its id (Claude's session id, ECA's chat id),
    when it last worked, and the file it was found in."""

    id: str
    last: datetime
    path: LocalPath


def task_start(bead: str) -> str:
    """The start of the task hcs gives the child named `bead` (see hcs.task_text)."""
    return f"Your name: {bead}\nBead: "


def claude_projects(cwd: str) -> LocalPath:
    """The folder of Claude Code's transcripts for sessions started in `cwd`:
    ~/.claude/projects/ and cwd with each character but letters and digits
    as '-' (/Users/me/x.y gives -Users-me-x-y)."""
    return home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd)


def latest(found: Iterable[Session]) -> Session | None:
    """The session of `found` that worked last; None when there is none."""
    return max(found, key=lambda session: session.last, default=None)


def claude_session(cwd: str, bead: str) -> Session | None:
    """The Claude Code session of the child `bead` started in `cwd`, the
    latest (see the module's docstring); None when there is none."""
    folder = claude_projects(cwd)
    files = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
    return latest(session for path in files
                  if (session := claude_transcript(path, bead)) is not None)


def _escaped(text: str) -> str:
    """`text` as it is written inside a JSON string: a file without it is
    skipped unparsed."""
    return json.dumps(text)[1:-1]


def claude_transcript(path: LocalPath, bead: str) -> Session | None:
    """`path`'s session when its first user message holds the task of
    `bead`, else None. A line that is not JSON is skipped: a transcript
    being written can end in half a line."""
    if _escaped(task_start(bead)) not in path.read("utf-8"):
        return None
    entries = list(_json_lines(path))
    first = next((entry for entry in entries
                  if entry.get("type") == "user" and not entry.get("isMeta")), None)
    if first is None or task_start(bead) not in _text(first.get("message", {}).get("content")):
        return None
    stamps = [stamp for entry in entries if isinstance(stamp := entry.get("timestamp"), str)]
    if not stamps:
        return None
    return Session(path.stem, max(map(_utc, stamps)), path)


def _json_lines(path: LocalPath) -> Iterator[dict[str, Any]]:
    for line in path.read("utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            yield entry


def _text(content: Any) -> str:
    """The text of a Claude message's content: a string, or a list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content
                         if isinstance(part, dict) and isinstance(part.get("text"), str))
    return ""


def _utc(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def eca_chats() -> LocalPath:
    """The folder of ECA's caches: ~/.cache/eca, a folder per workspace with
    its saved chats in chats/<chat id>.transit.json."""
    return home() / ".cache" / "eca"


def eca_chat(bead: str) -> Session | None:
    """The ECA chat of the child `bead`, the latest (see the module's
    docstring), among the chats of every workspace: a chat's id is its
    own, and the goatbetween asks the servers for it. None when there is
    none."""
    folder = eca_chats()
    files = sorted(folder.glob("*/chats/*.transit.json")) if folder.is_dir() else []
    return latest(session for path in files
                  if (session := eca_transcript(path, bead)) is not None)


def eca_transcript(path: LocalPath, bead: str) -> Session | None:
    """`path`'s chat when its first message is the user's and holds the task
    of `bead`, else None. The file is Transit JSON: a map key after its
    first use is a cache code ('^L'), so the first message is read by its
    strings that are no keyword ('~:...') and no code ('^...'): its role,
    'user', then its text."""
    raw = path.read("utf-8")
    if _escaped(task_start(bead)) not in raw:
        return None
    try:
        whole = json.loads(raw)
    except ValueError:
        return None
    chat = _transit_map(whole[-1]) if isinstance(whole, list) and whole else {}
    messages = chat.get("~:messages")
    if not isinstance(messages, list) or not messages:
        return None
    words = [word for word in _strings(messages[0]) if not word.startswith(("~", "^"))]
    if words[:1] != ["user"] or len(words) < 2 or task_start(bead) not in words[1]:
        return None
    updated = chat.get("~:updated-at")
    if not isinstance(updated, int):
        return None
    return Session(path.name.removesuffix(".transit.json"),
                   datetime.fromtimestamp(updated / 1000, UTC), path)


def _transit_map(value: Any) -> dict[str, Any]:
    """A Transit map (["^ ", key, value, ...]) as a dict; {} for anything else."""
    if not (isinstance(value, list) and value and value[0] == "^ "):
        return {}
    return {key: item for key, item in zip(value[1::2], value[2::2]) if isinstance(key, str)}


def _strings(value: Any) -> Iterator[str]:
    """Every string in `value`, depth first, in order."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
