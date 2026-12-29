"""Layer 1: OSC 7501 reports."""

from eca_herdr_goatbetween.osc import report, title


def test_report_encodes_msg_as_base64() -> None:
    assert report("idle", msg="Fix the tests") == (
        "\x1b]7501;state=idle:app=eca:msg=Rml4IHRoZSB0ZXN0cw==\x07"
    )


def test_report_without_msg() -> None:
    assert report("working") == "\x1b]7501;state=working:app=eca\x07"


def test_report_with_kind() -> None:
    assert report("blocked", kind="permission") == (
        "\x1b]7501;state=blocked:app=eca:kind=permission\x07"
    )


def test_title_sets_the_terminal_title() -> None:
    assert title("Fix the tests") == "\x1b]2;Fix the tests\x07"


def test_title_drops_control_characters() -> None:
    # The title goes into an escape sequence: a BEL or ESC would end it.
    assert title("Fix\x07 the\x1b]2;x\x1b\\\n tests\x9c") == "\x1b]2;Fix the ]2;x \\ tests\x07"


def test_a_blank_title_is_never_empty() -> None:
    assert title(" \x07\n") == "\x1b]2;ECA chat\x07"
