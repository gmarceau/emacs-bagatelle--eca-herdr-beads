"""What hcs makes of payloads that are not what it expects, and how a
failure ends hcs: one line on stderr, exit 2; a bug, in a traceback
(dotfiles-zzd)."""

import sys
from pathlib import Path
from types import ModuleType
import pytest
from plumbum import colors, local

from eca_herdr_goatbetween import herdr
from eca_herdr_goatbetween.errors import HcFailed, HerdrError
from tests.support import FakeRunHc, LaunchCall, script


def answers(monkeypatch: pytest.MonkeyPatch, code: int, out: str = "", err: str = "") -> None:
    """Every hc command ends with `code`, printing `out` and `err`."""
    monkeypatch.setattr(herdr, "run_hc", FakeRunHc(code, out, err))


def test_hc_printing_no_json_is_a_herdr_error(monkeypatch: pytest.MonkeyPatch) -> None:
    answers(monkeypatch, 0, out="hc: ok, I guess")
    with pytest.raises(HerdrError, match="hc ls printed no JSON: 'hc: ok, I guess'"):
        herdr.ls()


def test_hcs_error_json_is_hc_failed_with_its_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    answers(monkeypatch, 3, err='{"error": {"kind": "not_found", "message": "no terminal \\"x\\""}}')
    with pytest.raises(HcFailed) as failed:
        herdr.get("x")
    assert (failed.value.kind, failed.value.message) == ("not_found", 'no terminal "x"')
    assert str(failed.value) == 'hc get failed: no terminal "x"'


def test_an_error_without_its_kind_is_a_herdr_error(monkeypatch: pytest.MonkeyPatch) -> None:
    answers(monkeypatch, 1, err='{"error": "bad"}')
    with pytest.raises(HerdrError, match="unreadable error"):
        herdr.get("x")


@pytest.mark.parametrize("out", ['{"terminals": [{"name": "no address"}]}', "[]",
                                 '{"terminals": "t5"}'])
def test_an_answer_of_the_wrong_shape_is_a_herdr_error(
    monkeypatch: pytest.MonkeyPatch, out: str,
) -> None:
    answers(monkeypatch, 0, out=out)
    with pytest.raises(HerdrError, match="hc ls printed an unexpected answer"):
        herdr.ls()


def test_the_terminals_hc_lists_are_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fields hcs does not read are ignored; a number where a string is
    meant is taken as its digits."""
    answers(monkeypatch, 0, out='{"terminals": [{"address": "t5", "name": "b1", "turn": 3, '
                                '"labels": {"eca.chat": "c1"}}, {"address": 7}]}')
    assert herdr.ls() == [herdr.Terminal(address="t5", name="b1", labels={"eca.chat": "c1"}),
                          herdr.Terminal(address="7")]


@pytest.mark.usefixtures("launch_env")
def test_a_failure_hcs_cannot_go_on_from_is_one_line_on_stderr_exit_2(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """hc's layout unreadable mid-launch: no traceback, the reason, exit 2."""
    monkeypatch.setattr(herdr, "write_template", lambda name, text: None)

    def space(cwd: str, on: str | None, timeout: float) -> str:
        raise HerdrError("cannot read the Herdr layout: hc connect exited 1: no server")

    monkeypatch.setattr(herdr, "space", space)
    assert hcs.main(["hcs", "launch", "b1"]) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "hcs: cannot read the Herdr layout: hc connect exited 1: "
                              "no server\n")


def test_hc_not_on_path_is_one_line_on_stderr_exit_2(
    hcs: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """plumbum's own CommandNotFound, from the real run_hc: said, no traceback."""
    with local.env(PATH=str(tmp_path)):
        assert hcs.main(["hcs", "done", "x"]) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "hcs: hc not found on PATH\n")


def test_hc_connect_past_its_timeout_is_one_line_on_stderr_exit_2(
    hcs: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """The layout read past its timeout: plumbum's ProcessTimedOut, said."""
    script(tmp_path / "hc", "#!/bin/sh\nexec /bin/sleep 5\n")
    with local.env(PATH=str(tmp_path)):
        assert hcs.outcome(lambda: herdr.herdr_layout(None, 0.2) and 0) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "hcs: hc gave no answer in time: hc connect\n")


def test_a_failure_is_red_on_a_terminal(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """plumbum's colors, when they are on (a terminal, no NO_COLOR), and
    stderr is a terminal too; never in a log."""
    monkeypatch.setattr(colors, "use_color", 1)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)

    def fails() -> int:
        raise HerdrError("no server")

    assert hcs.outcome(fails) == 2
    assert capsys.readouterr().err == "\x1b[31mhcs: no server\x1b[39m\n"
    monkeypatch.setattr(sys.stderr, "isatty", lambda: False)  # hcs ... 2>log
    assert hcs.outcome(fails) == 2
    assert capsys.readouterr().err == "hcs: no server\n"


def test_a_bug_in_hcs_still_ends_in_a_traceback(hcs: ModuleType) -> None:
    """Only FAILURES are said; anything else is a bug, and goes on as itself,
    alone or in a group of children's failures."""
    def bug() -> int:
        raise TypeError("a bug")

    with pytest.raises(TypeError):
        hcs.outcome(bug)

    def group() -> int:
        raise ExceptionGroup("hcs launch", [HerdrError("said"), TypeError("a bug")])

    with pytest.raises(ExceptionGroup) as raised:
        hcs.outcome(group)
    assert [type(err) for err in raised.value.exceptions] == [TypeError]


def test_options_may_follow_the_bead_names(
    hcs: ModuleType, launches: list[LaunchCall],
) -> None:
    """plumbum.cli takes switches anywhere before `--` (argparse took them
    only before the beads)."""
    assert hcs.main(["hcs", "launch", "b1", "--model", "opus", "b2", "--on", "vm"]) == 0
    assert [(call.beads, call.given, call.on) for call in launches] == [
        (["b1", "b2"], {"model": "opus"}, "vm")]
