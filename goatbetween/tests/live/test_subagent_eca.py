"""Layer 3: an ECA subagent launched with the subagent-eca template, end to end.

Real core, real Emacs, fake ECA chat.  A lead tab runs the template and
sends it the task; the task reaches a new chat as a send from the lead;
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
from tests.support import GOATBETWEEN, HcCore, lead_tab, wait_for, wait_until

REPORT = "REPORT: done — the tests pass"


def test_a_task_sent_to_a_subagent_eca_tab_comes_back_as_a_report(
    hc_core: HcCore, emacs_daemon: Emacs, tmp_path: Path,
) -> None:
    # obligation: rule-success.AttachToNewChat
    # obligation: rule-entity-creation.AcceptMessage.1
    assert emacs_daemon.socket is not None
    emacs_daemon.eval(f'(fake-eca-add-session "{tmp_path}")')
    hc_core.add_template(
        "subagent-eca", GOATBETWEEN, "--new", "--interval", "0.2",
        "--emacsclient", shutil.which("emacsclient") or "emacsclient",
        "--socket", emacs_daemon.socket)
    log = tmp_path / "lead.log"
    lead, as_lead = lead_tab(hc_core, log)

    worker = str(json.loads(as_lead.hc("run", "--bg", "--json", "--name", "w1",
                                       "--cwd", str(tmp_path), "subagent-eca"))["address"])
    # Idle comes before the chat is there; the label comes once it is.
    wait_until(lambda: "eca.chat" in hc_core.get(worker)["labels"], timeout=15)
    chat_id = hc_core.get(worker)["labels"]["eca.chat"]
    assert json.loads(emacs_daemon.eval("(fake-eca-titles)")) == "Empty chat"

    as_lead.send("w1", "dotfiles-x: run the tests")
    wait_until(lambda: bool(prompts(emacs_daemon, chat_id)), timeout=15)
    assert prompts(emacs_daemon, chat_id) == [
        f'<hc from="{lead} lead">dotfiles-x: run the tests</hc>']
    wait_for(lambda: hc_core.find("w1", "working"), timeout=10)

    as_the_chat(hc_core, chat_id).send(lead, REPORT)
    wait_until(lambda: f'<hc from="{worker} w1">{REPORT}</hc>'
               in log.read_text(errors="replace"), timeout=15)
    finish_turn(emacs_daemon, chat_id)
    wait_for(lambda: hc_core.find("w1", "idle"), timeout=10)
