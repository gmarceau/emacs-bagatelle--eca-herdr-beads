"""Layer 2: what the goatbetween assumes of hc, pinned on a real core."""

import sys
from typing import Any

from eca_herdr_goatbetween.osc import report
from tests.contract.conftest import HcCore, wait_for

# A program that reports as ECA, then waits.  hc run does not pass the
# caller's environment to the new terminal, so it takes its text as argv.
REPORTER = "import sys, time; sys.stdout.write(sys.argv[1]); sys.stdout.flush(); time.sleep(600)"


def test_a_terminal_that_reports_app_eca_is_agent_eca(hc_core: HcCore) -> None:
    hc_core.hc("run", "--bg", "--name", "chat", sys.executable, "-c", REPORTER,
               report("idle", msg="Fix the tests"))

    def chat() -> dict[str, Any] | None:
        return next((t for t in hc_core.ls()
                     if t.get("name") == "chat" and t.get("agent") == "eca"), None)

    terminal = wait_for(chat)
    assert terminal["status"] == "idle"
