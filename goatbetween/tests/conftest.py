"""Fixtures shared by every layer of the goatbetween's tests."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from plumbum import local

from tests.support import TESTS, FakeEmacsclient


@pytest.fixture
def tmp(tmp_path: Path) -> Any:
    """The test's temporary directory as a plumbum path."""
    return local.path(str(tmp_path))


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

