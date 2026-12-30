"""Layer 2: what the goatbetween assumes of hc, pinned on a real core."""

import sys

import pydash as py_

from eca_herdr_goatbetween.osc import report
from tests.support import HcCore, wait_for

# A program that reports as ECA, then waits.  hc run does not pass the
# caller's environment to the new terminal, so it takes its text as argv.
REPORTER = "import sys, time; sys.stdout.write(sys.argv[1]); sys.stdout.flush(); time.sleep(600)"


def test_a_terminal_that_reports_app_eca_is_agent_eca(hc_core: HcCore) -> None:
    hc_core.hc("run", "--bg", "--name", "chat", sys.executable, "-c", REPORTER,
               report("idle", msg="Fix the tests"))

    terminal = wait_for(
        lambda: py_.find(hc_core.ls(), lambda t: t.name == "chat" and t.agent == "eca"))
    assert terminal.status == "idle"
