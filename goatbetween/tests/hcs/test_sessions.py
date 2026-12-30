"""Unit tests of the module sessions (dotfiles-lqr): how `hcs resume` finds
the session of a bead's child in the harness's saved transcripts, a hack
(dotfiles-17t). $HOME is tmp_path (the autouse fixture), so the
transcripts are files the tests write there, in the shapes Claude Code and
ECA write them."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eca_herdr_goatbetween import sessions

CWD = "/Users/me/my.proj"
TASK = "<hc from=\"t9 lead\">You are a subagent.\nYour name: bd-1\nBead: bd-1: Fix it</hc>"


def claude_file(home: Path, session: str, first: Any, stamps: list[str],
                cwd: str = CWD) -> Path:
    """A Claude Code transcript for `cwd`: a meta line, then the first user
    message `first` (its content), then an assistant line per stamp."""
    folder = home / ".claude" / "projects" / "-Users-me-my-proj"
    assert str(sessions.claude_projects(cwd)) == str(folder)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [{"type": "permission-mode", "sessionId": session},
             {"type": "user", "isMeta": True, "message": {"content": "hook said"},
              "timestamp": stamps[0]},
             {"type": "user", "message": {"role": "user", "content": first},
              "timestamp": stamps[0]},
             *({"type": "assistant", "timestamp": stamp} for stamp in stamps[1:])]
    path = folder / f"{session}.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n{\"half a li")
    return path


def test_claude_picks_the_latest_session_that_started_with_the_task(tmp_path: Path) -> None:
    """Of the transcripts whose first user message holds the task, the one
    that worked last; not the one whose file is newest, nor one that only
    mentions the task later."""
    claude_file(tmp_path, "old", TASK, ["2026-12-30T18:00:00Z", "2026-12-30T20:02:37.964Z"])
    newer_file = claude_file(tmp_path, "new", [{"type": "text", "text": TASK}],
                             ["2026-12-30T19:00:00Z", "2026-12-30T19:45:00Z"])
    claude_file(tmp_path, "lead", "launch bd-1",
                ["2026-12-30T21:00:00Z", "2026-12-30T22:00:00Z"])
    lead = tmp_path / ".claude/projects/-Users-me-my-proj/lead.jsonl"
    lead.write_text(lead.read_text() + json.dumps({"type": "user", "message": {
        "content": TASK}, "timestamp": "2026-12-30T22:00:00Z"}) + "\n")
    newer_file.touch()
    found = sessions.claude_session(CWD, "bd-1")
    assert found is not None
    assert found.id == "old"
    assert found.last == datetime(2026, 12, 30, 20, 2, 37, 964000, UTC)


def test_claude_another_bead_or_none(tmp_path: Path) -> None:
    """'Your name: bd-1' is not bd-10's task; no folder at all is no session."""
    assert sessions.claude_session(CWD, "bd-1") is None
    claude_file(tmp_path, "s", TASK.replace("bd-1", "bd-10"), ["2026-12-30T18:00:00Z"])
    assert sessions.claude_session(CWD, "bd-1") is None
    assert sessions.claude_session(CWD, "bd-10") is not None


def eca_file(home: Path, chat: str, first_text: str, updated: int,
             workspace: str = "proj_abc") -> Path:
    """An ECA saved chat, in Transit JSON as ECA writes it: map keys after
    their first use are cache codes."""
    folder = home / ".cache" / "eca" / workspace / "chats"
    folder.mkdir(parents=True, exist_ok=True)
    body = ["^ ", "~:version", 7, "~:chat",
            ["^ ", "~:updated-at", updated, "~:title", "Fix it", "~:messages",
             [["^ ", "~:role", "user", "~:content",
               [["^ ", "~:type", "~:text", "~:text", first_text]]],
              ["^ ", "^5", "assistant", "^6", [["^ ", "^7", "^8", "^8", TASK]]]]]]
    path = folder / f"{chat}.transit.json"
    path.write_text(json.dumps(body))
    return path


def test_eca_picks_the_latest_chat_whose_first_message_is_the_task(tmp_path: Path) -> None:
    """Any workspace's chats; a chat that only mentions the task later is
    not the child's."""
    eca_file(tmp_path, "c-old", TASK, 1_000)
    eca_file(tmp_path, "c-new", TASK, 3_000, workspace="other_xyz")
    eca_file(tmp_path, "c-lead", "launch bd-1", 9_000)
    found = sessions.eca_chat("bd-1")
    assert found is not None
    assert found.id == "c-new"
    assert found.last == datetime.fromtimestamp(3, UTC)


def test_eca_none(tmp_path: Path) -> None:
    """No cache folder, or no chat of the bead: None."""
    assert sessions.eca_chat("bd-1") is None
    eca_file(tmp_path, "c-lead", "launch bd-1", 9_000)
    (tmp_path / ".cache/eca/proj_abc/chats/broken.transit.json").write_text(
        json.dumps(TASK) + "[")
    assert sessions.eca_chat("bd-1") is None
