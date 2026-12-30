"""Tests for herdr.space(): which Herdr space a child's herdr tab goes to (dotfiles-6jj).

The rule: the first space, in Herdr's order, whose first terminal is now in
the same project as --cwd (project = git root, else the folder itself); none
such: a fixed id made from the project, which Herdr turns into a new space.

The fake layout is cut from a real `herdr-app` document read with doc.get on
2026-12-29 (ids kept, tabs dropped). Set HCS_LIVE=1 to also check the real
Herdr's document has that shape (read only).
"""

import json
import os
import shutil
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

import pytest

from eca_herdr_goatbetween import herdr
from eca_herdr_goatbetween.errors import HcFailed, HerdrError, NoHerdrLayout
from tests.support import HCS_SETTINGS, FakeRunHc

LAYOUT_TIMEOUT = HCS_SETTINGS.layout_timeout

Json = dict[str, Any]


def tab(tab_id: str, *terminals: str, mod: bool = False) -> Json:
    """A herdr tab as the herdr-app document stores it: a row of blocks."""
    mods: list[Json] = [{"content": {"mod": "files", "props": {}}, "id": "pmod", "type": "block"}]
    blocks: list[Json] = [*(mods if mod else []),
                          *({"content": {"terminal": t}, "id": f"adopt:p:{t}", "type": "block"}
                            for t in terminals)]
    return {"id": tab_id, "name": "", "root": {"children": blocks, "id": tab_id, "type": "row"}}


# Recorded shape: {"spaces": [{"folder", "id", "name", "tabs": [{"id", "name", "root"}]}]}
LAYOUT: Json = {"spaces": [
    {"folder": "/Users/g", "id": "spc50f5", "name": "",
     "tabs": [tab("tb1874", "t1br"), tab("tab-dotfiles-ctr.1", "t1n6")]},
    {"folder": "/Users/g/code/triefocals", "id": "spb7874", "name": "",
     "tabs": [tab("tbe534", "t19p")]},
    {"folder": "/Users/g/code/ynab-charts", "id": "sp8a584", "name": "",
     "tabs": [tab("tb16dc", "t1h5")]},
]}

# hc get, as recorded: 'cwd' is where it started, foreground.cwd where it is now
TERMINALS: dict[str, Json | None] = {
    "t1br": {"cwd": "/Users/g/skills", "foreground": {"cwd": "/Users/g/code/ynab-charts"}},
    "t1n6": {"cwd": "/Users/g/dotfiles", "foreground": {"cwd": "/Users/g/dotfiles"}},
    "t19p": {"cwd": "/Users/g/code/triefocals", "foreground": {"cwd": "/Users/g/code/triefocals/src"}},
    "t1h5": {"cwd": "/Users/g/code/ynab-charts", "foreground": None},
}

REPOS = ("/Users/g/skills", "/Users/g/dotfiles", "/Users/g/code/triefocals",
         "/Users/g/code/ynab-charts")


def fake_project(path: str, on: str | None) -> str:
    """Git root: the repo path is a prefix of, else the path itself."""
    return next((repo for repo in REPOS if (path + "/").startswith(repo + "/")), path)


@dataclass
class Asked:
    """What the stubs of the `herdr` fixture were asked, in order."""

    layout: list[str | None] = field(default_factory=list)
    project: list[tuple[str, str | None]] = field(default_factory=list)
    get: list[str] = field(default_factory=list)


@dataclass
class Herdr:
    """The `fake_herdr` fixture: what was asked, and hc get's terminals (tests change them)."""

    asked: Asked
    terminals: dict[str, Json | None]


@pytest.fixture
def fake_herdr(hcs: ModuleType, monkeypatch: pytest.MonkeyPatch) -> Herdr:
    """Stub herdr_layout, project and hc get; records what each was asked."""
    stub = Herdr(Asked(), dict(TERMINALS))

    def get(command: str, address: str) -> Json:
        assert command == "get"
        stub.asked.get.append(address)
        name = address.rpartition("/")[2]
        found = stub.terminals.get(name)
        return {"address": address, **found} if found else \
            {"error": {"kind": "not_found", "message": name}}

    def layout(on: str | None, timeout: float) -> herdr.Layout:
        assert timeout == LAYOUT_TIMEOUT
        stub.asked.layout.append(on)
        return herdr.Layout.model_validate(LAYOUT)

    def project(path: str, on: str | None) -> str:
        stub.asked.project.append((path, on))
        return fake_project(path, on)

    monkeypatch.setattr(herdr, "herdr_layout", layout)
    monkeypatch.setattr(herdr, "project", project)
    monkeypatch.setattr(herdr, "hc", get)
    return stub


def test_space_is_the_one_whose_first_terminal_is_now_in_the_project(
    hcs: ModuleType, fake_herdr: Herdr,
) -> None:
    """A subfolder of the repo is the same project; the space's live folder
    counts (t19p is in triefocals/src), the folder it was made in does not."""
    assert herdr.space("/Users/g/code/triefocals/tests", None, LAYOUT_TIMEOUT) == "spb7874"


def test_space_uses_the_live_folder_not_the_start_one(hcs: ModuleType, fake_herdr: Herdr) -> None:
    """t1br started in skills but is now in ynab-charts: its space is ynab-charts'."""
    assert herdr.space("/Users/g/code/ynab-charts", None, LAYOUT_TIMEOUT) == "spc50f5"
    assert herdr.space("/Users/g/skills", None, LAYOUT_TIMEOUT).startswith("hcs-")


def test_space_without_a_live_folder_uses_the_start_one(hcs: ModuleType, fake_herdr: Herdr) -> None:
    """t1h5 reports no foreground: its start cwd stands in."""
    fake_herdr.terminals["t1br"] = {"error": {"kind": "not_found", "message": "gone"}}
    assert herdr.space("/Users/g/code/ynab-charts", None, LAYOUT_TIMEOUT) == "sp8a584"


def test_several_matching_spaces_give_the_first_in_herdr_order(
    hcs: ModuleType, fake_herdr: Herdr,
) -> None:
    """spc50f5 and sp8a584 are both in ynab-charts now; spc50f5 comes first."""
    assert herdr.space("/Users/g/code/ynab-charts/src", None, LAYOUT_TIMEOUT) == "spc50f5"


def test_only_the_first_terminal_counts(hcs: ModuleType, fake_herdr: Herdr) -> None:
    """spc50f5's second herdr tab is in dotfiles, but its first terminal is not."""
    assert herdr.space("/Users/g/dotfiles", None, LAYOUT_TIMEOUT) != "spc50f5"


def test_no_matching_space_gives_a_fixed_id_per_project(hcs: ModuleType, fake_herdr: Herdr) -> None:
    """The id is the same from any folder of the project, so the next child
    joins the space Herdr made for the first; other projects get another."""
    new = herdr.space("/Users/g/dotfiles", None, LAYOUT_TIMEOUT)
    assert new.startswith("hcs-")
    assert herdr.space("/Users/g/dotfiles/emacs", None, LAYOUT_TIMEOUT) == new
    assert herdr.space("/Users/g/elsewhere", None, LAYOUT_TIMEOUT) not in (new, "spc50f5",
                                                                         "spb7874", "sp8a584")


def test_a_closed_first_terminal_skips_the_space(hcs: ModuleType, fake_herdr: Herdr) -> None:
    fake_herdr.terminals["t19p"] = None
    assert herdr.space("/Users/g/code/triefocals", None, LAYOUT_TIMEOUT).startswith("hcs-")


def test_a_first_terminal_hc_cannot_say_is_raised(
    hcs: ModuleType, fake_herdr: Herdr, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An hc get error other than not_found is said, not taken for a
    space that does not match."""
    answer = herdr.hc

    def get(command: str, address: str) -> Json:
        if address == "t19p":
            return {"error": {"kind": "runtime", "message": "busy"}}
        return answer(command, address)  # type: ignore[return-value]

    monkeypatch.setattr(herdr, "hc", get)
    with pytest.raises(HcFailed, match="hc get failed: busy"):
        herdr.space("/Users/g/code/triefocals", None, LAYOUT_TIMEOUT)


def test_space_on_a_machine_reads_that_machines_layout_and_terminals(
    hcs: ModuleType, fake_herdr: Herdr,
) -> None:
    """--on: the machine's own document, its terminals as MACHINE/t, its git."""
    assert herdr.space("/Users/g/code/triefocals", "vm", LAYOUT_TIMEOUT) == "spb7874"
    assert fake_herdr.asked.layout == ["vm"]
    assert fake_herdr.asked.get == ["vm/t1br", "vm/t19p"]
    assert {on for _path, on in fake_herdr.asked.project} == {"vm"}


def test_first_terminal_skips_mods_and_descends_splits(hcs: ModuleType) -> None:
    nested = {"type": "row", "children": [
        {"type": "block", "content": {"mod": "files"}},
        {"type": "column", "children": [{"type": "block", "content": {"terminal": "t7"}},
                                        {"type": "block", "content": {"terminal": "t8"}}]}]}
    assert herdr.first_terminal(herdr.Node.model_validate(nested)) == "t7"
    assert herdr.first_terminal(herdr.Node.model_validate(tab("x", mod=True)["root"])) is None


def test_a_mod_only_first_tab_falls_through_to_the_next_tab(
    hcs: ModuleType, fake_herdr: Herdr, monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = {"spaces": [{"id": "spm", "tabs": [tab("tm", mod=True), tab("tt", "t19p")]}]}
    monkeypatch.setattr(herdr, "herdr_layout", lambda on, timeout: herdr.Layout.model_validate(layout))
    assert herdr.space("/Users/g/code/triefocals", None, LAYOUT_TIMEOUT) == "spm"


# --- herdr_layout and project: what they make of hc's replies ----------------

def stub_run(monkeypatch: pytest.MonkeyPatch, code: int = 0, out: str = "",
             err: str = "") -> FakeRunHc:
    """Stub herdr.run_hc, which runs every hc command: it answers `code`, `out`
    and `err`; return the stub, which records each hc's argv and stdin."""
    run = FakeRunHc(code, out, err)
    monkeypatch.setattr(herdr, "run_hc", run)
    return run


def test_herdr_layout_reads_the_document_with_doc_get(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply = {"id": 1, "jsonrpc": "2.0", "result": {"value": LAYOUT, "version": 1442}}
    run = stub_run(monkeypatch, out=json.dumps(reply) + "\n")
    assert herdr.herdr_layout("vm", LAYOUT_TIMEOUT) == herdr.Layout.model_validate(LAYOUT)
    [(argv, stdin)] = run.calls
    assert stdin is not None and argv == ["hc", "connect"]
    assert json.loads(stdin)["method"] == "doc.get"
    assert json.loads(stdin)["params"] == {"name": "herdr-app", "on": "vm"}


@pytest.mark.parametrize(("reply", "error", "match"), [
    ({"id": 1, "jsonrpc": "2.0", "error": {"code": -32000, "data": {"kind": "unavailable"}}},
     HerdrError, "cannot read the Herdr layout"),
    # never written: Herdr never ran on that core (the goatbetween then asks no space)
    ({"id": 1, "jsonrpc": "2.0", "result": {"value": None, "version": 0}},
     NoHerdrLayout, "no Herdr layout: Herdr has not run there"),
], ids=["unavailable", "never written"])
def test_herdr_layout_fails_loud_when_there_is_no_layout(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch, reply: dict[str, Any],
    error: type[HerdrError], match: str,
) -> None:
    """Never quietly fall back to the active space."""
    stub_run(monkeypatch, out=json.dumps(reply) + "\n")
    with pytest.raises(error, match=match):
        herdr.herdr_layout(None, LAYOUT_TIMEOUT)


def test_herdr_layout_fails_loud_when_hc_fails(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub_run(monkeypatch, code=1, err="no server")
    with pytest.raises(HerdrError, match="no server"):
        herdr.herdr_layout(None, LAYOUT_TIMEOUT)


def test_project_is_the_git_root_found_on_the_machine(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = stub_run(monkeypatch, out="/repo\n")
    assert herdr.project("/repo/sub", "vm") == "/repo"
    assert run.calls[0][0] == ["hc", "exec", "--on", "vm", "git", "-C", "/repo/sub",
                           "rev-parse", "--show-toplevel"]


def test_project_outside_git_is_the_folder_itself(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub_run(monkeypatch, code=128,
             err="fatal: not a git repository (or any of the parent directories): .git")
    assert herdr.project("/tmp/x/", None) == "/tmp/x"


def test_project_fails_loud_on_other_errors(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub_run(monkeypatch, code=1, err="machine vm is down")
    with pytest.raises(HerdrError, match="machine vm is down"):
        herdr.project("/repo", "vm")


# --- the real Herdr, opt-in ---------------------------------------------------

@pytest.mark.skipif(not os.environ.get("HCS_LIVE") or not shutil.which("hc"),
                    reason="set HCS_LIVE=1 to read the real Herdr layout")
def test_real_layout_has_the_shape_of_the_fake(
    hcs: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read only: the real document's spaces have ids and herdr tab roots whose
    first terminals hc knows and reports a cwd for, as the fake assumes."""
    monkeypatch.setenv("HOME", os.path.expanduser(f"~{os.environ.get('USER', '')}"))
    spaces = herdr.herdr_layout(None, LAYOUT_TIMEOUT).spaces
    assert spaces
    for spc in spaces:
        assert spc.tabs
        terminal = next(filter(None, (herdr.first_terminal(t.root) for t in spc.tabs)), None)
        assert terminal, spc.id
        try:
            assert herdr.get(terminal).cwd
        except HcFailed:
            pass
