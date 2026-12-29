"""Layer 2: the subagent-eca template on a real core, on the fake emacsclient.

The template's body is the subagent protocol (the skills repo's
eca-herdr/subagent-eca.md, $SKILLS_DIR); its command starts a
goatbetween on a new chat (`--new`).  `hc run subagent-eca '<task>'`
gives the task as the template's first message, which the core holds
until the tab's first report: the tab makes none until it has its chat,
so the task reaches the chat, in hc's envelope naming the caller.  When
the tab never gets a chat, the core does not send the task and says so.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.support import (GOATBETWEEN, SUBAGENT_ECA, FakeEmacsclient, HcCore, first_message,
                           lead_tab, template_body, wait_until)

pytestmark = pytest.mark.skipif(not SUBAGENT_ECA.exists(), reason=f"no {SUBAGENT_ECA}")

TASK = "dotfiles-x: do it"

# Seconds Emacs takes to create the chat: long enough that a task typed
# before the chat is there would show (the core types 0.1 s after a report).
SLOW_CREATE = 2


def add_subagent_eca(hc_core: HcCore, fake: FakeEmacsclient) -> str:
    """Give the core the subagent-eca template, running the goatbetween on `fake`.

    Its body is the real template's; return that body.
    """
    body = template_body(SUBAGENT_ECA)
    hc_core.add_template(
        "subagent-eca", "env", f"FAKE_EMACSCLIENT_LOG={fake.log}",
        f"FAKE_EMACSCLIENT_ANSWERS={fake.answers_file}",
        GOATBETWEEN, "--emacsclient", fake.path, "--interval", "0.2", "--new", body=body)
    return body


def run_subagent_eca(as_lead: HcCore, cwd: Path) -> dict[str, Any]:
    """Run `hc run --bg subagent-eca TASK` from the lead; return hc's answer."""
    answer: dict[str, Any] = json.loads(as_lead.hc(
        "run", "--bg", "--json", "--name", "w1", "--cwd", str(cwd), "subagent-eca", TASK))
    return answer


def test_one_hc_run_gives_the_new_chat_the_protocol_and_the_task_naming_the_caller(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: surface-guarantee.TabForAgents.TaskWaitsForTheChat
    # obligation: rule-success.AttachToNewChat
    # obligation: rule-success.ReportOnAttach
    # obligation: rule-entity-creation.AcceptMessage.1
    # obligation: entity-optional.Message.sender
    # obligation: invariant.AgentMessagesNameTheirSender
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"}, sleep=SLOW_CREATE)
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    body = add_subagent_eca(hc_core, fake_emacsclient)
    assert body.strip().startswith("You are a subagent.")
    lead, as_lead = lead_tab(hc_core, tmp_path / "lead.log")

    worker = run_subagent_eca(as_lead, tmp_path)
    assert (worker["parent"], worker["template"]) == (lead, "subagent-eca")
    assert worker["first_message"]["sent"] is True
    assert fake_emacsclient.called("create") == 1
    assert fake_emacsclient.called("attach") == 0
    assert hc_core.get("w1")["labels"]["eca.chat"] == "c1"
    wait_until(lambda: bool(fake_emacsclient.submitted()), timeout=15)
    assert fake_emacsclient.submitted() == [first_message(lead, body, TASK)]


def test_nothing_is_reported_while_the_chat_is_created(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: rule-entity-creation.StartTab.1
    # obligation: entity-optional.Tab.report
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"}, sleep=SLOW_CREATE)
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    out = hc_core.hc(
        "run", "--bg", "--json", "--name", "w1", "--cwd", str(tmp_path), "env",
        f"FAKE_EMACSCLIENT_LOG={fake_emacsclient.log}",
        f"FAKE_EMACSCLIENT_ANSWERS={fake_emacsclient.answers_file}",
        GOATBETWEEN, "--emacsclient", fake_emacsclient.path, "--interval", "0.2", "--new")
    address = json.loads(out)["address"]
    wait_until(lambda: fake_emacsclient.called("create") == 1, timeout=10)
    tab = hc_core.get(address)
    assert (tab["reported"], tab.get("status")) == (False, None)
    wait_until(lambda: "creating a new chat in Emacs" in hc_core.hc("read", address))
    wait_until(lambda: hc_core.get(address)["reported"], timeout=15)
    assert hc_core.get(address)["status"]["state"] == "idle"
    assert hc_core.get(address)["labels"]["eca.chat"] == "c1"


@pytest.mark.parametrize(("refuse", "said"), [
    ({"error": "No ECA session holds /w; the sessions hold: /a"}, "No ECA session holds /w"),
    (None, "can't find socket"),
], ids=["refused", "emacs fails"])
def test_a_chat_that_is_not_created_leaves_the_task_unsent_and_says_so(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
    refuse: dict[str, str] | None, said: str,
) -> None:
    # obligation: surface-guarantee.TabForAgents.TaskWaitsForTheChat
    # obligation: rule-success.RefuseNewChatOutsideEverySession
    # obligation: rule-success.GiveUpOnANewChatEmacsFailedToCreate
    if refuse is not None:
        fake_emacsclient.answer_json("goatbetween-create", refuse)
    else:
        fake_emacsclient.answer("goatbetween-create", "", exit=1, stderr=said)
    add_subagent_eca(hc_core, fake_emacsclient)
    lead, as_lead = lead_tab(hc_core, tmp_path / "lead.log")

    worker = run_subagent_eca(as_lead, tmp_path)
    # hc run exits 0 all the same: only first_message tells.
    assert worker["first_message"] == {"sent": False, "reason": "it exited before it was ready"}
    assert fake_emacsclient.submitted() == []
    assert said in hc_core.hc("read", worker["address"])
    wait_until(lambda: f"{worker['address']} w1 exited (exit 1)"
               in (tmp_path / "lead.log").read_text(errors="replace"), timeout=10)
