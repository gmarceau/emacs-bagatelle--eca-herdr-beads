"""Fixtures shared by every layer of the goatbetween's tests."""

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from plumbum import local

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent.parent


@pytest.fixture
def tmp(tmp_path: Path) -> Any:
    """The test's temporary directory as a plumbum path."""
    return local.path(str(tmp_path))


@dataclass
class FakeEmacsclient:
    """The fake emacsclient: its path, the calls it got, the answers it gives."""

    path: str
    log: Path
    answers_file: Path

    def answer(self, match: str, stdout: str, exit: int = 0) -> None:
        """Answer STDOUT (and exit EXIT) to an -e expression containing MATCH."""
        answers = json.loads(self.answers_file.read_text())
        answers.append({"match": match, "stdout": stdout, "exit": exit})
        self.answers_file.write_text(json.dumps(answers))

    def calls(self) -> list[list[str]]:
        """Return the arguments of each call so far."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@pytest.fixture
def fake_emacsclient(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[FakeEmacsclient]:
    """A fake emacsclient that records its calls and serves scripted answers.

    Its settings go through the environment, so a program the test starts
    (even inside an hc terminal, given that environment) sees them too.
    """
    fake = FakeEmacsclient(
        path=str(TESTS / "fake-emacsclient"),
        log=tmp_path / "emacsclient-calls.jsonl",
        answers_file=tmp_path / "emacsclient-answers.json",
    )
    fake.answers_file.write_text("[]")
    settings = {
        "FAKE_EMACSCLIENT_LOG": str(fake.log),
        "FAKE_EMACSCLIENT_ANSWERS": str(fake.answers_file),
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    # plumbum keeps its own copy of the environment, taken at import.
    with local.env(**settings):
        yield fake


def env_flag(name: str) -> bool:
    """Return whether the environment variable NAME is 1."""
    return os.environ.get(name) == "1"
