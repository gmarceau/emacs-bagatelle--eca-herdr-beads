"""Layer 2: the real hcs launches goatbetweens on a real core.

hcs is this checkout's console script, its prelude skills/eca-herdr's.  The
subagent-eca template runs `eca-herdr-goatbetween` from the core's PATH:
here a slow wrapper, first on that PATH, around this checkout's
goatbetween on the fake emacsclient, so the installed one is never run.
The goatbetween starts slowly: the task must wait for the chat, or it
would reach the chat from nobody (dotfiles-h1r).
"""

import json
import os
import shlex
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from plumbum import local

from tests.conftest import throwaway_core
from tests.support import (GOATBETWEEN, HC, HCS, PRELUDE, FakeEmacsclient, HcCore,
                           first_message, lead_tab, wait_until)

# Seconds the goatbetween takes to start. Long enough that a task sent
# before the chat is there would show.
SLOW_START = 1


@pytest.fixture
def goat_bin(tmp_path: Path) -> Path:
    """An empty folder, first on the PATH of the core `goat_core` starts."""
    folder = tmp_path / "bin"
    folder.mkdir()
    return folder


@pytest.fixture
def goat_core(goat_bin: Path, tmp_path: Path) -> Iterator[HcCore]:
    """A throwaway core whose PATH starts with `goat_bin`.

    Only `goat_bin` may hold an eca-herdr-goatbetween.  A folder of the
    test's PATH that holds one (such as ~/.local/bin, with hc beside it)
    is replaced by a folder of links to its other programs.
    """
    others = tmp_path / "others"
    others.mkdir()
    path = [str(goat_bin)]
    for folder in map(Path, filter(None, os.environ.get("PATH", "").split(os.pathsep))):
        if not (folder / "eca-herdr-goatbetween").exists():
            path.append(str(folder))
            continue
        for program in folder.iterdir():
            link = others / program.name
            if program.name != "eca-herdr-goatbetween" and not link.exists():
                link.symlink_to(program)
        if str(others) not in path:
            path.append(str(others))
    with throwaway_core(PATH=os.pathsep.join(path)) as core:
        yield core


def prepare_home(hc_core: HcCore, goat_bin: Path, fake: FakeEmacsclient | None) -> None:
    """Give the core's home what hcs reads, and `goat_bin` a slow goatbetween on `fake`.

    hcs reads the Herdr layout from the core's herdr-app document: an
    empty one, so it opens each herdr tab in a space of the project's own.
    Without `fake`, the core's PATH has no goatbetween at all.
    """
    home = Path(hc_core.env["HOME"])
    (home / ".config").symlink_to(hc_core.env["XDG_CONFIG_HOME"])
    set_doc = {"jsonrpc": "2.0", "id": 1, "method": "doc.set",
               "params": {"name": "herdr-app", "value": {"spaces": []}, "version": 0}}
    with local.env(**hc_core.env):
        reply = json.loads((local[HC]["connect"] << json.dumps(set_doc) + "\n")().splitlines()[0])
    assert "error" not in reply, reply
    if fake is None:
        return
    goatbetween = goat_bin / "eca-herdr-goatbetween"
    goatbetween.write_text(
        f"#!/bin/sh\nsleep {SLOW_START}\n"
        f"export FAKE_EMACSCLIENT_LOG={shlex.quote(str(fake.log))}\n"
        f"export FAKE_EMACSCLIENT_ANSWERS={shlex.quote(str(fake.answers_file))}\n"
        f"exec {shlex.quote(GOATBETWEEN)} --emacsclient {shlex.quote(fake.path)}"
        ' --interval 0.2 "$@"\n')
    goatbetween.chmod(0o755)


def hcs(hc_core: HcCore, cwd: Path, *args: str, exit: int = 0,
        env: dict[str, str] | None = None) -> str:
    """Run this checkout's hcs with ARGS against this core, and the
    environment variables ENV, check it exits EXIT; return what it prints."""
    ran = subprocess.run(
        [str(HCS), *args], cwd=cwd,
        env={**os.environ, **hc_core.env, **(env or {})},
        capture_output=True, text=True, timeout=60)
    assert ran.returncode == exit, ran.stdout + ran.stderr
    return ran.stdout


def test_a_launched_task_names_its_sender(
    goat_core: HcCore, goat_bin: Path, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.TaskWaitsForTheChat
    # obligation: invariant.AgentMessagesNameTheirSender
    # obligation: rule-entity-creation.AcceptMessage.1
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    prepare_home(goat_core, goat_bin, fake_emacsclient)
    lead, as_lead = lead_tab(goat_core, tmp_path / "lead.log")

    out = hcs(as_lead, tmp_path, "launch", "--harness", "eca", "--cwd", str(tmp_path), "w1",
              exit=1)
    # No beads database in tmp_path: the claim fails, said after the started line.
    assert out == (f"w1: started {goat_core.get('w1')['address']} as eca\n"
                   "w1: bead NOT claimed: Error: no beads database found\n")
    wait_until(lambda: bool(fake_emacsclient.submitted()), timeout=15)
    body = PRELUDE.read_text()
    assert fake_emacsclient.submitted() == [first_message(lead, body, "Your name: w1\nBead: w1")]


def test_a_team_launches_by_name_and_done_closes_a_bead_with_its_reviewer(
    goat_core: HcCore, goat_bin: Path, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    """--name: the reviewer w1-reviewer and the integrator get herdr tabs of
    their own names and Herdr tabs, a task naming them, and no claim (so no
    claim error on the line). `hcs done w1` closes w1 and w1-reviewer;
    the integrator stays."""
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    prepare_home(goat_core, goat_bin, fake_emacsclient)
    lead, as_lead = lead_tab(goat_core, tmp_path / "lead.log")
    eca = ("launch", "--harness", "eca", "--cwd", str(tmp_path))

    hcs(as_lead, tmp_path, *eca, "w1", exit=1)  # its claim fails: no beads database
    out = hcs(as_lead, tmp_path, *eca, "--name", "w1-reviewer", "w1")
    assert out == f"w1-reviewer: started {goat_core.get('w1-reviewer')['address']} as eca\n"
    out = hcs(as_lead, tmp_path, *eca, "--name", "integrator")
    assert out == f"integrator: started {goat_core.get('integrator')['address']} as eca\n"
    assert goat_core.get("w1-reviewer")["labels"]["herdr.tab"] == "tab-w1-reviewer"
    assert goat_core.get("integrator")["labels"]["herdr.tab"] == "tab-integrator"
    body = PRELUDE.read_text()
    wait_until(lambda: len(fake_emacsclient.submitted()) == 3, timeout=20)
    assert sorted(fake_emacsclient.submitted()) == sorted(
        first_message(lead, body, task) for task in (
            "Your name: w1\nBead: w1", "Your name: w1-reviewer\nBead: w1",
            "Your name: integrator\nBead: none"))

    out = hcs(as_lead, tmp_path, "done", "w1")
    assert out == "w1: removed\nw1-reviewer: removed\n"
    assert [t.name for t in goat_core.ls() if t.name != "lead"] == ["integrator"]


def test_a_launch_whose_chat_is_not_created_exits_1_and_says_the_task_was_not_sent(
    goat_core: HcCore, goat_bin: Path, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.HerdrTabForAgents.TaskWaitsForTheChat
    fake_emacsclient.answer_json("goatbetween-create", {"error": "No ECA session holds /w"})
    prepare_home(goat_core, goat_bin, fake_emacsclient)
    _, as_lead = lead_tab(goat_core, tmp_path / "lead.log")

    out = hcs(as_lead, tmp_path, "launch", "--harness", "eca", "--cwd", str(tmp_path), "w1",
              exit=1)
    assert "w1: task NOT sent (it exited before it was ready)" in out
    assert fake_emacsclient.submitted() == []



def test_a_launch_whose_goatbetween_is_not_installed_says_how_to_install_it(
    goat_core: HcCore, goat_bin: Path, tmp_path: Path,
) -> None:
    prepare_home(goat_core, goat_bin, None)
    _, as_lead = lead_tab(goat_core, tmp_path / "lead.log")

    out = hcs(as_lead, tmp_path, "launch", "--harness", "eca", "--cwd", str(tmp_path), "w1",
              exit=1)
    assert "w1: task NOT sent (it exited before it was ready)" in out
    assert "eca-herdr-goatbetween is not on the hc core's PATH" in out
    assert "uv tool install" in out


# A shell command of ECA chat c1 with no herdr tab, as ECA's module runs it.
CHAT_C1 = {"ECA_CHAT_ID": "c1", "HC_TERMINAL_ID": "", "HC_TERMINAL_SOCKET": ""}


def test_register_gives_the_chat_a_herdr_tab_its_next_command_finds(
    goat_core: HcCore, goat_bin: Path, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    """`hcs register` returns once the goatbetween has labelled its tab with the
    chat: the lookup ECA's module makes for the chat's next shell command
    (hc ls --label eca.chat=c1) finds it at once. The herdr tab has no parent.
    A second `hcs register` is refused."""
    fake_emacsclient.answer_chat("Lead chat")
    prepare_home(goat_core, goat_bin, fake_emacsclient)

    out = hcs(goat_core, tmp_path, "register", "--cwd", str(tmp_path), env=CHAT_C1)
    tab = goat_core.get("orchestrator")
    assert out.startswith(f"registered ECA chat c1: herdr tab {tab['address']} (orchestrator)"), out
    found = json.loads(goat_core.hc("ls", "--json", "--label", "eca.chat=c1"))["terminals"]
    assert [t["address"] for t in found] == [tab["address"]]
    assert not tab["parent"], tab

    again = hcs(goat_core, tmp_path, "register", exit=1, env=CHAT_C1)
    assert again == f"this chat already has herdr tab {tab['address']}: its shell commands send as it\n"


def test_register_outside_an_eca_chat_is_refused(goat_core: HcCore, tmp_path: Path) -> None:
    out = hcs(goat_core, tmp_path, "register", exit=1, env={"ECA_CHAT_ID": ""})
    assert out.startswith("not an ECA chat (no ECA_CHAT_ID)")
    assert goat_core.ls() == []


def test_register_without_the_goatbetween_says_how_to_install_it(
    goat_core: HcCore, goat_bin: Path, tmp_path: Path,
) -> None:
    prepare_home(goat_core, goat_bin, None)
    out = hcs(goat_core, tmp_path, "register", exit=1, env=CHAT_C1)
    assert out.startswith("eca-herdr-goatbetween is not on the hc core's PATH")
    assert goat_core.ls() == []


def test_register_has_no_parent_even_under_an_inherited_hc_terminal_id(
    goat_core: HcCore, goat_bin: Path, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    """Without ECA's module, a chat's command inherits Emacs's environment,
    here the HC_TERMINAL_ID of a live terminal: the herdr tab still gets no
    parent (it would end with it), and hcs warns that the module is missing."""
    fake_emacsclient.answer_chat("Lead chat")
    prepare_home(goat_core, goat_bin, fake_emacsclient)
    emacs_shell, _ = lead_tab(goat_core, tmp_path / "lead.log")

    out = hcs(goat_core, tmp_path, "register", env={**CHAT_C1, "HC_TERMINAL_ID": emacs_shell,
                                                "HC_TERMINAL_SOCKET": goat_core.socket})
    assert f"but this command had HC_TERMINAL_ID={emacs_shell}" in out
    assert not goat_core.get("orchestrator")["parent"]
