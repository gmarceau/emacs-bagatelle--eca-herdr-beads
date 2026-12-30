"""hcs's domain errors. The modules below the command line only raise them;
hcs's entry point alone says them: a Refusal on stdout and exit 1, a
UsageError on stderr with a pointer to the help, any other CLIError in one
line on stderr; both exit 2."""


class CLIError(Exception):
    """A failure that ends an hcs command: hcs cannot go on without what failed."""


class UsageError(CLIError):
    """The command line `prog` (such as 'hcs launch') was given is not one it
    takes: `message` says why."""

    def __init__(self, prog: str, message: str) -> None:
        super().__init__(message)
        self.prog = prog
        self.message = message


class HerdrError(CLIError):
    """hc failed, or printed what hcs cannot read."""


class NoHerdrLayout(HerdrError):
    """The core has no Herdr layout (doc.get gives null): Herdr never ran on it."""


class HcFailed(HerdrError):
    """hc answered a call with its error JSON: `kind` (such as not_found)
    and `message`."""

    def __init__(self, command: str, kind: str, message: str) -> None:
        super().__init__(f"hc {command} failed: {message}")
        self.kind = kind
        self.message = message


class HarnessError(CLIError):
    """A harness can't run a child as asked, or can't say what it offers."""


class BdError(CLIError):
    """bd failed: `said` is its error, in one line."""

    def __init__(self, command: str, said: str) -> None:
        super().__init__(said)
        self.command = command


class ModelLineError(CLIError):
    """A bead's Model: lines are not hcs launch's options alone, or differ."""


class Refusal(CLIError):
    """hcs said no, or one of several children failed while the others went
    on: said on stdout, exit 1."""


class ChildFailed(Refusal):
    """What failed for the child (herdr tab) `name`, as `what` says, because
    of `cause` when there is one; the other children go on."""

    def __init__(self, name: str, what: str, cause: BaseException | None = None) -> None:
        super().__init__(name, what, cause)
        self.name = name
        self.what = what
        self.cause = cause
