"""What hcs makes of payloads that are not what it expects, and how a
CLIError ends hcs: one line on stderr, exit 2 (dotfiles-zzd)."""

from types import ModuleType
from typing import Any

import pytest

from eca_herdr_goatbetween import bd, herdr
from eca_herdr_goatbetween.errors import HcFailed, HerdrError


def answers(monkeypatch: pytest.MonkeyPatch, code: int, out: str = "", err: str = "") -> None:
    """Every hc command ends with `code`, printing `out` and `err`."""
    monkeypatch.setattr(herdr, "run_hc", lambda *_a, **_k: herdr.Ran(code, out, err))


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


def test_a_failure_hcs_cannot_go_on_from_is_one_line_on_stderr_exit_2(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """hc's layout unreadable mid-launch: no traceback, the reason, exit 2."""
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    monkeypatch.setattr(bd, "read_bead", lambda cwd, bead: None)
    monkeypatch.setattr(herdr, "write_template", lambda name, text: None)

    def space(cwd: str, on: str | None) -> str:
        raise HerdrError("cannot read the Herdr layout: hc connect exited 1: no server")

    monkeypatch.setattr(herdr, "space", space)
    assert hcs.main(["hcs", "launch", "b1"]) == 2
    out, err = capsys.readouterr()
    assert (out, err) == ("", "hcs: cannot read the Herdr layout: hc connect exited 1: "
                              "no server\n")


def test_options_may_follow_the_bead_names(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """plumbum.cli takes switches anywhere before `--` (argparse took them
    only before the beads)."""
    got: list[Any] = []

    def launch(beads: list[str], cwd: str, given: Any, on: str | None,
               name: str | None = None) -> bool:
        got.append((beads, given, on))
        return True

    monkeypatch.setattr(hcs, "launch", launch)
    assert hcs.main(["hcs", "launch", "b1", "--model", "opus", "b2", "--on", "vm"]) == 0
    assert got == [(["b1", "b2"], {"model": "opus"}, "vm")]
