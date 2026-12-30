"""Layer 3: herdr.el sees ECA chats through their goatbetweens.

A real Emacs daemon runs herdr.el,
bagatelle--eca-herdr-beads-herdr-send.el,
bagatelle--eca-herdr-beads-herdr-harness.el and the fake ECA; a real hc
core runs the goatbetween.  herdr.el lists a goatbetween as an agent of
the goatbetween harness and sends to it, and its own start and resume
run the goatbetween program from the core's PATH.
"""

import base64
import json
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from eca_herdr_goatbetween.emacs import Emacs
from tests.conftest import throwaway_core
from tests.live.conftest import throwaway_emacs
from tests.live.test_goatbetween_send import open_chat, prompts
from tests.support import GOATBETWEEN, HcCore, wait_for, wait_until

HARNESS = "eca-herdr-goatbetween"


@pytest.fixture
def herdr_emacs() -> Iterator[Emacs]:
    """A throwaway Emacs daemon that also runs herdr.el and this repo's herdr files.

    herdr.el and its dependencies come from where `task test' takes them
    (test/test-deps.el), named here from the real HOME, since the daemon
    gets a HOME of its own.
    """
    env = {
        "HERDR_EL_DIR": os.path.expanduser(
            os.environ.get("HERDR_EL_DIR", "~/code/srnnkls-herdr.el")),
        "HERDR_ELPA_DIR": os.path.expanduser(
            os.environ.get("HERDR_ELPA_DIR", "~/.emacs.d/elpa")),
    }
    with throwaway_emacs("test-deps", "bagatelle--eca-herdr-beads-herdr-send",
                         "bagatelle--eca-herdr-beads-herdr-harness", **env) as emacs:
        yield emacs


@pytest.fixture
def goat_bin() -> Iterator[Path]:
    """A directory holding `eca-herdr-goatbetween`: the goatbetween, aimed at the test's Emacs.

    The Emacs socket is filled in by `aim`; herdr.el runs the program by
    its name alone, so it reaches the test's Emacs through this wrapper.
    """
    root = Path(tempfile.mkdtemp(prefix="goatbin."))
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


def aim(goat_bin: Path, emacs: Emacs) -> None:
    """Write the wrapper in GOAT_BIN that runs the goatbetween against EMACS."""
    assert emacs.socket is not None
    wrapper = goat_bin / HARNESS
    wrapper.write_text(
        "#!/bin/sh\n"
        f"exec '{GOATBETWEEN}' --emacsclient '{shutil.which('emacsclient')}'"
        f" --socket '{emacs.socket}' --interval 0.2 \"$@\"\n")
    wrapper.chmod(0o755)


@pytest.fixture
def goat_core(goat_bin: Path) -> Iterator[HcCore]:
    """A throwaway hc core with `goat_bin` first on its PATH."""
    with throwaway_core(PATH=f"{goat_bin}:{os.environ.get('PATH', '')}") as core:
        yield core


def herdr(emacs: Emacs, core: HcCore, form: str) -> Any:
    """Evaluate FORM in EMACS with herdr.el talking to CORE; return its value as JSON."""
    printed = emacs.eval(
        f'(let ((herdr-socket-path "{core.socket}") (herdr-auto-start-server nil))'
        f" (base64-encode-string (encode-coding-string (json-encode {form}) (quote utf-8)) t))")
    return json.loads(base64.b64decode(printed.strip('"')).decode("utf-8"))


AGENTS = ("(vconcat (mapcar (lambda (e) (vector (alist-get (quote name) e) (alist-get (quote agent) e)"
          " (alist-get (quote terminal_id) e))) (gm/bagatelle-herdr-agents)))")


def test_herdr_el_lists_a_goatbetween_tab_and_sends_to_it(
    hc_core: HcCore, herdr_emacs: Emacs,
) -> None:
    chat_id, address = open_chat(hc_core, herdr_emacs, "Fix the tests")
    assert herdr(herdr_emacs, hc_core, AGENTS) == [["goat", HARNESS, address]]

    herdr(herdr_emacs, hc_core,
          '(gm/bagatelle-herdr-send "hello from herdr.el" (car (gm/bagatelle-herdr-agents)))')
    wait_until(lambda: prompts(herdr_emacs, chat_id) == ["hello from herdr.el"], timeout=15)
    wait_for(lambda: hc_core.find("goat", "working"), timeout=10)


def test_herdr_el_starts_and_resumes_eca_chats(
    goat_bin: Path, goat_core: HcCore, herdr_emacs: Emacs, tmp_path: Path,
) -> None:
    aim(goat_bin, herdr_emacs)
    project = tmp_path.resolve()
    herdr_emacs.eval(f'(fake-eca-add-session "{project}")')
    start = (f'(herdr-agent-session-terminal (herdr-agent-start "{HARNESS}" nil'
             f' :project-root "{project}" :attach nil))')

    # Start: a new, untitled chat and its herdr tab.
    new_tab = herdr(herdr_emacs, goat_core, start)
    wait_for(lambda: any(t.address == new_tab and t.agent == "eca" and t.status == "idle"
                         for t in goat_core.ls()), timeout=20)
    assert goat_core.get(new_tab)["argv"][:2] == [HARNESS, "--new"]
    assert [a[1] for a in herdr(herdr_emacs, goat_core, AGENTS)] == [HARNESS]
    # The herdr tab has no name: herdr.el's pickers label it with the chat's
    # title, and follow a rename (dotfiles-5px.20).
    label = "(herdr--entry-label (car (gm/bagatelle-herdr-agents)))"
    wait_until(lambda: herdr(herdr_emacs, goat_core, label) == "Empty chat", timeout=10)
    new_id = goat_core.get(new_tab)["labels"]["eca.chat"]
    herdr_emacs.eval(f'(with-current-buffer (fake-eca--buffer "{new_id}")'
                     ' (setq eca-chat--custom-title "Renamed"))')
    wait_until(lambda: herdr(herdr_emacs, goat_core, label) == "Renamed", timeout=10)

    # Resume: herdr.el's picker offers the directory's chats, less the
    # renamed one, whose herdr tab the core runs (dotfiles-5px.21); the chosen
    # one's tab follows that chat.
    old_id = json.loads(herdr_emacs.eval('(fake-eca-add-chat "Old chat")'))
    offered, picked = herdr(herdr_emacs, goat_core,
                            "(let* ((offered nil)"
                            "       (picked (cl-letf (((symbol-function (quote completing-read))"
                            "  (lambda (_p collection &rest _)"
                            "   (setq offered (all-completions \"\" collection))"
                            "   (seq-find (lambda (c) (string-match-p \"Old chat\" c)) offered))))"
                            f'  (herdr-agent-read-session "{HARNESS}" "{project}"))))'
                            " (list offered picked))")
    assert len(offered) == 1 and "Old chat" in offered[0]
    assert picked == old_id
    resumed = herdr(herdr_emacs, goat_core,
                    f'(herdr-agent-session-terminal (herdr-agent-resume "{HARNESS}" nil'
                    f' "{old_id}" :project-root "{project}" :attach nil))')
    wait_for(lambda: 'ECA chat "Old chat"' in goat_core.hc("read", resumed), timeout=20)
