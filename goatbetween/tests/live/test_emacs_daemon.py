"""Layer 3: the goatbetween reaches a real Emacs through emacsclient."""

from eca_herdr_goatbetween.emacs import Emacs


def test_the_daemon_has_the_eca_herdr_file_loaded(emacs_daemon: Emacs) -> None:
    assert emacs_daemon.eval("(featurep 'bagatelle--eca-herdr-beads-goatbetween)") == "t"
