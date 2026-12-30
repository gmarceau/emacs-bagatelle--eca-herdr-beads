"""hcs's domain errors: each a CLIError, which hcs's entry point prints as
one line on stderr before it exits 2."""


class CLIError(Exception):
    """A failure that ends an hcs command: not a bead's refusal, which is a
    printed line, but something hcs cannot go on without."""


class HerdrError(CLIError):
    """hc failed, or printed what hcs cannot read."""


class HcFailed(HerdrError):
    """hc answered a call with its error JSON: `kind` (such as not_found)
    and `message`."""

    def __init__(self, command: str, kind: str, message: str) -> None:
        super().__init__(f"hc {command} failed: {message}")
        self.kind = kind
        self.message = message


class HarnessError(CLIError):
    """hcs cannot learn what a harness offers, such as Claude Code's agents."""
