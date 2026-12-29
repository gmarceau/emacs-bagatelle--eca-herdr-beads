"""Layer 2: the subagent-eca template on a real core, on the fake emacsclient.

The template has no body: its command starts a goatbetween on a new
chat (`--new`), and the caller sends the task with `hc send`, so that it
reaches the chat in hc's <hc from> envelope, naming the caller.
"""

import json
from pathlib import Path

from tests.support import GOATBETWEEN, FakeEmacsclient, HcCore, lead_tab, wait_until


def add_subagent_eca(hc_core: HcCore, fake: FakeEmacsclient) -> None:
    """Give the core a subagent-eca template that runs the goatbetween on `fake`."""
    hc_core.add_template(
        "subagent-eca", "env", f"FAKE_EMACSCLIENT_LOG={fake.log}",
        f"FAKE_EMACSCLIENT_ANSWERS={fake.answers_file}",
        GOATBETWEEN, "--emacsclient", fake.path, "--interval", "0.2", "--new")


def test_the_template_starts_a_tab_on_a_new_chat_and_the_task_comes_as_a_send(
    hc_core: HcCore, fake_emacsclient: FakeEmacsclient, tmp_path: Path,
) -> None:
    # obligation: rule-success.AttachToNewChat
    # obligation: rule-entity-creation.AcceptMessage.1
    # obligation: entity-optional.Message.sender
    # obligation: invariant.AgentMessagesNameTheirSender
    fake_emacsclient.answer_json("goatbetween-create", {"chat_id": "c1"})
    fake_emacsclient.answer_json("goatbetween-submit", {"queued": False})
    fake_emacsclient.answer_json("goatbetween-status",
                                 {"live": True, "title": "Empty chat", "status": "idle"})
    add_subagent_eca(hc_core, fake_emacsclient)
    lead, as_lead = lead_tab(hc_core, tmp_path / "lead.log")

    worker = json.loads(as_lead.hc("run", "--bg", "--json", "--name", "w1", "--cwd",
                                   str(tmp_path), "subagent-eca"))
    assert (worker["parent"], worker["template"]) == (lead, "subagent-eca")
    # Idle comes before the chat is there; the label comes once it is.
    wait_until(lambda: "eca.chat" in hc_core.get("w1")["labels"], timeout=10)
    assert fake_emacsclient.called("create") == 1
    assert fake_emacsclient.called("attach") == 0
    assert hc_core.get("w1")["labels"]["eca.chat"] == "c1"
    # The template has no body: nothing is typed into the tab on its own.
    assert fake_emacsclient.submitted() == []

    as_lead.send("w1", "dotfiles-x: do it")
    wait_until(lambda: bool(fake_emacsclient.submitted()), timeout=15)
    assert fake_emacsclient.submitted() == [
        f'<hc from="{lead} lead">dotfiles-x: do it</hc>']
