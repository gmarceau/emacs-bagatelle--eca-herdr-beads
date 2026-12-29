"""Layer 2: the real hcs launches and resumes goatbetweens on a real core.

hcs lives in the skills repo ($HCS, default ~/skills/skills/hc-subagents/hcs);
these tests are skipped without it.  They run a copy of it and of the
eca-herdr skill beside it, in the core's home.  The goatbetween starts slowly here:
hc names the sender of a text only once the tab it goes to has
reported, so a launcher that does not wait sends a task from nobody
(dotfiles-h1r).
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support import (GOATBETWEEN, FakeEmacsclient, HcCore, lead_tab,
                           wait_until)

HCS = Path(os.environ.get("HCS", "~/skills/skills/hc-subagents/hcs")).expanduser()

# Seconds the goatbetween takes to start. Long enough that a launcher
# that does not wait for the chat sends its task before the tab reported
# (checked: an hcs whose wait_for_chat returns at once fails the test).
SLOW_START = 1

pytestmark = pytest.mark.skipif(not HCS.exists(), reason=f"no hcs at {HCS}")


def copied_hcs(hc_core: HcCore) -> Path:
    """Return where the core's home has its copy of hcs."""
    return Path(hc_core.env["HOME"]) / "skills" / "skills" / "hc-subagents" / "hcs"


def prepare_home(hc_core: HcCore, fake: FakeEmacsclient) -> None:
    """Give the core's home hcs, what it reads, and a slow goatbetween on `fake`."""
    home = Path(hc_core.env["HOME"])
    (home / ".config").symlink_to(hc_core.env["XDG_CONFIG_HOME"])
    view = home / ".config" / "herdr-app" / "view.json"
    view.parent.mkdir(parents=True)
    view.write_text(json.dumps({"active": "s1"}))
    skills = copied_hcs(hc_core).parent.parent
    for skill in ("hc-subagents", "eca-herdr"):
        shutil.copytree(HCS.parent.parent / skill, skills / skill)
    goatbetween = skills / "eca-herdr" / "goatbetween"
    goatbetween.write_text(
        f"#!/bin/sh\nsleep {SLOW_START}\n"
        f"export FAKE_EMACSCLIENT_LOG={shlex.quote(str(fake.log))}\n"
        f"export FAKE_EMACSCLIENT_ANSWERS={shlex.quote(str(fake.answers_file))}\n"
        f"exec {shlex.quote(GOATBETWEEN)} --emacsclient {shlex.quote(fake.path)}"
        ' --interval 0.2 "$@"\n')
    goatbetween.chmod(0o755)


def hcs(hc_core: HcCore, cwd: Path, *args: str, exit: int = 0) -> str:
    """Run hcs with ARGS against this core, check it exits EXIT; return what it prints."""
    ran = subprocess.run(
        [sys.executable, str(copied_hcs(hc_core)), *args], cwd=cwd, env={**os.environ, **hc_core.env},
        capture_output=True, text=True, timeout=60)
    assert ran.returncode == exit, ran.stdout + ran.stderr
    return ran.stdout


def test_a_launched_task_names_its_sender(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.TabForAgents.LaunchersWaitForTheChat
    # obligation: invariant.AgentMessagesNameTheirSender
    # obligation: rule-entity-creation.AcceptMessage.1
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    prepare_home(hc_core, fake_emacsclient)
    lead, as_lead = lead_tab(hc_core, tmp_path / "lead.log")

    out = hcs(as_lead, tmp_path, "launch", "--agent", "eca", "--cwd", str(tmp_path), "w1")
    assert "task sent" in out
    wait_until(lambda: bool(fake_emacsclient.submitted()), timeout=15)
    [task] = fake_emacsclient.submitted()
    assert task.startswith(f'<hc from="{lead} lead">')
    assert task.endswith("w1</hc>")


def test_a_resume_that_finds_no_chat_says_it_failed(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.TabForAgents.LaunchersWaitForTheChat
    # obligation: when-set.RefuseUnknownId.Tab.outcome
    fake_emacsclient.answer_json("goatbetween-attach", {"error": "No chat has the id x"})
    prepare_home(hc_core, fake_emacsclient)

    out = hcs(hc_core, tmp_path, "resume", "--agent", "eca", "--session", "x", "w1", exit=1)
    assert "w1: resume failed: its tab ended, exit 1" in out
