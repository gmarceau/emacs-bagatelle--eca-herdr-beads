"""Layer 1: the command line of eca-herdr-goatbetween."""

import os
import subprocess

import pytest

from eca_herdr_goatbetween.cli import GoatbetweenApp
from tests.support import GOATBETWEEN, FakeEmacsclient


@pytest.mark.parametrize("argv", [[], ["--new", "Fix the tests"]], ids=["neither", "both"])
def test_the_tab_wants_either_a_chat_or_a_new_one(
    argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    # obligation: entity-optional.HerdrTab.wanted
    # A herdr tab wants a chat by its id or title, or no chat (--new); not both, not neither.
    _, code = GoatbetweenApp.run(["eca-herdr-goatbetween", *argv], exit=False)
    assert code == 2
    assert "give either CHAT or --new" in capsys.readouterr().err


def test_the_help_says_a_new_chat_outside_every_session_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    GoatbetweenApp.run(["eca-herdr-goatbetween", "--help"], exit=False)
    help_text = " ".join(capsys.readouterr().out.split())
    assert "any running session" not in help_text
    assert "When no ECA session holds --cwd, it exits 1 and makes no chat." in help_text


def test_the_help_says_a_title_matches_without_regard_to_case(
    capsys: pytest.CaptureFixture[str],
) -> None:
    GoatbetweenApp.run(["eca-herdr-goatbetween", "--help"], exit=False)
    help_text = " ".join(capsys.readouterr().out.split())
    assert 'A title matches the open and the saved chats without regard to case: "qa twin" finds "QA Twin".' in help_text
    assert "An id is matched exactly." in help_text
    assert "create one titled CHAT, exactly as typed," in help_text


def test_a_refused_tab_with_no_terminal_on_stdin_prints_only_why(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    """The editor once left a stray 'Future exception was never retrieved' trace."""
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "no such chat"})
    with open(os.devnull) as devnull:
        done = subprocess.run([GOATBETWEEN, "--emacsclient", fake_emacsclient.path, "Fix"],
                              stdin=devnull, capture_output=True, text=True, timeout=20)
    assert done.returncode == 1
    assert "Future" not in done.stderr and "Closed" not in done.stderr
    assert done.stdout.endswith("eca-herdr-goatbetween: no such chat\n")


def test_the_help_lists_the_keys(capsys: pytest.CaptureFixture[str]) -> None:
    GoatbetweenApp.run(["eca-herdr-goatbetween", "--help"], exit=False)
    help_text = " ".join(capsys.readouterr().out.split())
    assert ("Ctrl-D on an empty line leaves: it exits 0 and the chat stays open in Emacs,"
            " its turn going on.") in help_text


@pytest.mark.parametrize("switch", ["--model", "--agent"])
def test_a_model_or_agent_is_only_for_a_new_chat(
    switch: str, fake_emacsclient: FakeEmacsclient,
) -> None:
    """A chat found by id or title keeps its own: refused as any other, with no chat looked for."""
    with open(os.devnull) as devnull:
        done = subprocess.run([GOATBETWEEN, "--emacsclient", fake_emacsclient.path,
                               switch, "x", "Fix the tests"],
                              stdin=devnull, capture_output=True, text=True, timeout=20)
    assert done.returncode == 1
    assert done.stdout.endswith("--model and --agent are only for a new chat (--new):"
                                " Fix the tests would keep its own\n")
    assert fake_emacsclient.calls() == []


def test_a_new_chat_gets_the_model_and_agent_from_the_command_line(
    fake_emacsclient: FakeEmacsclient,
) -> None:
    """--model and --agent reach Emacs's create; an unknown one ends the tab with Emacs's words."""
    fake_emacsclient.answer_json("goatbetween-create",
                                 {"error": "No ECA model m9; this session has: m1, m2"})
    with open(os.devnull) as devnull:
        done = subprocess.run([GOATBETWEEN, "--emacsclient", fake_emacsclient.path, "--new",
                               "--model", "m9", "--agent", "plan", "--cwd", "/w"],
                              stdin=devnull, capture_output=True, text=True, timeout=20)
    assert done.returncode == 1
    assert done.stdout.endswith("No ECA model m9; this session has: m1, m2\n")
    [create] = [call for call in fake_emacsclient.calls() if "goatbetween-create" in call[-1]]
    assert create[-1].startswith('(gm/bagatelle-eca-herdr-goatbetween-create "/w" "')
    assert create[-1].endswith('" "m9" "plan")')
