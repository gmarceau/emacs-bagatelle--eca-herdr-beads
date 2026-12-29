"""Layer 1: the command line of eca-herdr-goatbetween."""

import pytest

from eca_herdr_goatbetween.cli import GoatbetweenApp


@pytest.mark.parametrize("argv", [[], ["--new", "Fix the tests"]], ids=["neither", "both"])
def test_the_tab_wants_either_a_chat_or_a_new_one(
    argv: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    # obligation: entity-optional.Tab.wanted
    # A tab wants a chat by its id or title, or no chat (--new); not both, not neither.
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
