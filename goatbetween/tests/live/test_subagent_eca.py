"""Layer 3: an ECA subagent launched with the subagent-eca template, end to end.

Real core, real Emacs, fake ECA chat.  A lead tab runs the template with
its task, in one `hc run`; the template's body (the real one, from
$SKILLS_DIR) and the task reach a new chat as one message from the lead;
the chat (its shell commands run as its tab, as ECA's module gm/eca-herdr
arranges) sends its report back with `hc send`, and the lead gets it
tagged with the subagent's tab.
"""

import json
import shutil
from pathlib import Path

from eca_herdr_goatbetween.emacs import Emacs
from tests.contract.test_goatbetween_identity import as_the_chat
from tests.live.test_goatbetween_send import finish_turn, prompts
import pytest

from tests.support import (GOATBETWEEN, SUBAGENT_ECA, HcCore, first_message, lead_tab,
                           template_body, wait_for, wait_until)

REPORT = "REPORT: done — the tests pass"
TASK = "dotfiles-x: run the tests"

pytestmark = pytest.mark.skipif(not SUBAGENT_ECA.exists(), reason=f"no {SUBAGENT_ECA}")


def test_a_task_sent_to_a_subagent_eca_tab_comes_back_as_a_report(
    hc_core: HcCore, emacs_daemon: Emacs, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.TabForAgents.TaskWaitsForTheChat
    # obligation: rule-success.AttachToNewChat
    # obligation: rule-entity-creation.AcceptMessage.1
    assert emacs_daemon.socket is not None
    emacs_daemon.eval(f'(fake-eca-add-session "{tmp_path}")')
    body = template_body(SUBAGENT_ECA)
    hc_core.add_template(
        "subagent-eca", GOATBETWEEN, "--new", "--interval", "0.2",
        "--emacsclient", shutil.which("emacsclient") or "emacsclient",
        "--socket", emacs_daemon.socket, body=body)
    log = tmp_path / "lead.log"
    lead, as_lead = lead_tab(hc_core, log)

    run = json.loads(as_lead.hc("run", "--bg", "--json", "--name", "w1",
                                "--cwd", str(tmp_path), "subagent-eca", TASK))
    assert run["first_message"]["sent"] is True
    worker = str(run["address"])
    chat_id = hc_core.get(worker)["labels"]["eca.chat"]
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == [first_message(lead, body, TASK)]
    wait_for(lambda: hc_core.find("w1", "working"), timeout=10)

    as_the_chat(hc_core, chat_id).send(lead, REPORT)
    wait_until(lambda: f'<hc from="{worker} w1">{REPORT}</hc>'
               in log.read_text(errors="replace"), timeout=15)
    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("w1", "idle"), timeout=10)
