"""Layer 1: OSC 7501 reports."""

from eca_herdr_goatbetween.osc import report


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
