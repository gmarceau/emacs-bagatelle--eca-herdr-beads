"""Herdr, as hcs sees it: the hc core (terminals, templates, its Herdr
layout document) and the Herdr app's view.

Every hc command runs through `run_hc`; what hc prints as JSON is parsed
into the models below where it comes in, and a payload that does not fit
raises `HerdrError`.
"""
import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from plumbum import local
from plumbum.commands.base import BaseCommand
from plumbum.path import LocalPath
from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from eca_herdr_goatbetween.errors import HcFailed, HerdrError, NoHerdrLayout

_JSON: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)


class _Payload(BaseModel):
    """A JSON object hc prints: frozen, its fields not named here ignored."""

    model_config = ConfigDict(frozen=True, coerce_numbers_to_str=True)


class Foreground(_Payload):
    """What runs in front in a terminal: its live working directory."""

    cwd: str | None = None


class Terminal(_Payload):
    """A terminal as `hc ls` and `hc get` give it."""

    address: str
    name: str | None = None
    state: str | None = None
    cwd: str | None = None
    foreground: Foreground | None = None
    labels: Mapping[str, str] = {}


class Terminals(_Payload):
    """What `hc ls --json` prints: {"terminals": [...]}."""

    terminals: list[Terminal]


class FirstMessage(_Payload):
    """Whether `hc run` sent a template's first message (the task), and why not."""

    sent: bool = False
    reason: str | None = None


class Started(_Payload):
    """What `hc run --bg` prints: the new terminal's address, and its first message."""

    address: str
    first_message: FirstMessage | None = None


class Exec(_Payload):
    """What `hc exec` prints: the exit code and the output, base64-encoded."""

    code: int | None = None
    stdout: str = ""


class _ErrorBody(_Payload):
    kind: str
    message: str


class _Failure(_Payload):
    """hc's error JSON, on stderr: {"error": {"kind": ..., "message": ...}}."""

    error: _ErrorBody


class Node(_Payload):
    """A node of a herdr tab's layout tree: a terminal, or a split of nodes."""

    id: str = ""
    content: Mapping[str, JsonValue] = {}
    children: list["Node"] = []


class LayoutTab(_Payload):
    root: Node


class Space(_Payload):
    id: str
    tabs: list[LayoutTab]


class Layout(_Payload):
    """The Herdr layout: its spaces, in Herdr's order."""

    spaces: list[Space]


class _LayoutResult(_Payload):
    value: Layout


class _LayoutReply(_Payload):
    """The JSON-RPC reply to doc.get, when it holds a layout."""

    result: _LayoutResult


class _NoLayoutResult(_Payload):
    value: None


class _NoLayoutReply(_Payload):
    """The JSON-RPC reply to doc.get on a core Herdr never ran on: a null value."""

    result: _NoLayoutResult


class _ViewTab(_Payload):
    focused: str


class _View(_Payload):
    """The Herdr app's view.json: the shown space, each space's selected tab,
    each tab's focused pane."""

    active: str
    spaces: Mapping[str, str]
    tabs: Mapping[str, _ViewTab]


@dataclass(frozen=True)
class Ran:
    """How an hc command ended: its exit code, stdout and stderr."""

    code: int
    out: str
    err: str


def run_hc(args: Sequence[str], *, stdin: str | None = None, timeout: float | None = None,
           program: str = "hc", socket: str | None = None) -> Ran:
    """Run hc (`program`) with `args`, on the core at `socket` (default: hc's
    own choice), with `stdin` as its input. Returns how it ended, whatever
    its exit code; plumbum's ProcessTimedOut past `timeout` seconds, and
    CommandNotFound, go to the caller."""
    base: BaseCommand = local[program][tuple(args)]
    command = base if stdin is None else base << stdin
    with local.env(**({"HC_SOCKET": socket} if socket else {})):
        code, out, err = command.run(retcode=None, timeout=timeout)
    return Ran(int(code), str(out), str(err))


def hc(*args: str) -> JsonValue:
    """One hc JSON call: its JSON, or on failure hc's error JSON from stderr,
    {'error': {'kind': ..., 'message': ...}}. Raises HerdrError when hc
    prints no JSON."""
    # --json goes right after the subcommand: after hc run's trailing task
    # words it would become part of the task text.
    command, *rest = args
    ran = run_hc([command, "--json", *rest])
    printed = ran.out if ran.code == 0 else ran.err
    try:
        return _JSON.validate_json(printed)
    except ValidationError as err:
        raise HerdrError(f"hc {command} printed no JSON: {printed.strip()!r}") from err


def call[M: BaseModel](model: type[M], *args: str) -> M:
    """One hc JSON call parsed as `model`. Raises HcFailed when hc answers
    with its error JSON, HerdrError when the answer is not a `model`."""
    value = hc(*args)
    if isinstance(value, dict) and "error" in value:
        try:
            failure = _Failure.model_validate(value)
        except ValidationError as err:
            raise HerdrError(f"hc {args[0]} failed with an unreadable error: {value!r}") from err
        raise HcFailed(args[0], failure.error.kind, failure.error.message)
    try:
        return model.model_validate(value)
    except ValidationError as err:
        raise HerdrError(f"hc {args[0]} printed an unexpected answer: {value!r}") from err


class _Ack(_Payload):
    """Any JSON object: for the calls whose answer hcs does not read."""


def on_flag(on: str | None) -> list[str]:
    """hc's --on for machine `on`: none for the host."""
    return ["--on", on] if on else []


def get(terminal: str) -> Terminal:
    """`hc get`: the terminal at address `terminal`; HcFailed when hc has none."""
    return call(Terminal, "get", terminal)


def find(terminal: str) -> Terminal | None:
    """`hc get`: the terminal at address `terminal`, or None when hc has none
    (not_found); HcFailed when hc fails otherwise."""
    try:
        return get(terminal)
    except HcFailed as err:
        if err.kind == "not_found":
            return None
        raise


def ls(*args: str) -> list[Terminal]:
    """`hc ls` with `args` (such as --label KEY=VALUE): the live terminals."""
    return call(Terminals, "ls", *args).terminals


def exec_on(on: str | None, *argv: str) -> Exec:
    """`hc exec` of `argv` on machine `on` (None: here), in the core's environment."""
    return call(Exec, "exec", *on_flag(on), *argv)


def kill(terminal: str) -> None:
    """`hc kill`; HcFailed when hc can't."""
    call(_Ack, "kill", terminal)


def rm(terminal: str) -> None:
    """`hc rm`; HcFailed when hc can't."""
    call(_Ack, "rm", terminal)


def run_bg(*args: str) -> Started:
    """`hc run --bg` with `args`: the terminal it started; HcFailed when it did not."""
    return call(Started, "run", "--bg", *args)


def herdr_layout(on: str | None, timeout: float) -> Layout:
    """The machine's Herdr layout: its core's 'herdr-app' document, read (never
    written) with doc.get over `hc connect`, which has `timeout` seconds.
    Raises HerdrError when it can't be read, NoHerdrLayout when the core has none."""
    where = f" on {on}" if on else ""
    params = {"name": "herdr-app", **({"on": on} if on else {})}
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "doc.get", "params": params})
    ran = run_hc(["connect"], stdin=request + "\n", timeout=timeout)
    if ran.code != 0:
        raise HerdrError(f"cannot read the Herdr layout{where}: hc connect exited {ran.code}: "
                         f"{ran.err.strip()}")
    first = ran.out.splitlines()[0] if ran.out else ""
    try:
        return _LayoutReply.model_validate_json(first).result.value
    except ValidationError as err:
        try:
            _NoLayoutReply.model_validate_json(first)
        except ValidationError:
            raise HerdrError(f"cannot read the Herdr layout{where}: {first}") from err
        raise NoHerdrLayout(f"no Herdr layout{where}: Herdr has not run there") from err


def project(path: str, on: str | None) -> str:
    """The git root of path on the machine, else path itself."""
    ran = run_hc(["exec", *on_flag(on),
                  "git", "-C", path, "rev-parse", "--show-toplevel"])
    if ran.code == 0:
        return ran.out.strip()
    if "not a git repository" in ran.err:
        return str(local.path(path))
    raise HerdrError(f"cannot find the project of {path}: {ran.err.strip()}")


def first_terminal(node: Node) -> str | None:
    """The first terminal id in a layout tree (a herdr tab's root), depth first."""
    if "terminal" in node.content:
        return str(node.content["terminal"])
    return next(filter(None, map(first_terminal, node.children)), None)


def space(cwd: str, on: str | None, layout_timeout: float) -> str:
    """The Herdr space id for children working in cwd: the first space (in
    Herdr's order) whose first terminal is now in the same project (git root of
    cwd, else cwd), else a fixed id made from the project, which Herdr turns
    into a new space, the same one for the next child."""
    wanted = project(cwd, on)
    for spc in herdr_layout(on, layout_timeout).spaces:
        terminal = next(filter(None, (first_terminal(tab.root) for tab in spc.tabs)), None)
        if not terminal:
            continue
        got = find(address(terminal, on))
        if got is None:  # gone: this space is no guide
            continue
        where = (got.foreground and got.foreground.cwd) or got.cwd  # live, else start
        if where and project(where, on) == wanted:
            return spc.id
    return "hcs-" + hashlib.sha1(wanted.encode()).hexdigest()[:16]


def home() -> LocalPath:
    """The user's home ($HOME), where hc and Herdr keep their files."""
    return local.path(os.environ["HOME"])


def write_template(name: str, text: str) -> None:
    """Write template `name`, its file's `text`, into hc's templates folder, for
    this launch and for `hc run` by hand. Replaces whatever is there, a link
    from an older hcs included, never writing through it."""
    folder = home() / ".config" / "herdr-core" / "templates"
    folder.mkdir()
    tmp = folder / f"{name}.md.{os.getpid()}.tmp"
    tmp.write(text, encoding="utf-8")
    os.replace(tmp, folder / f"{name}.md")  # replaces a link itself, not the file it points to


def push_template(name: str, text: str, on: str) -> None:
    """Write template `name`, its file's `text`, onto machine `on`: its own
    core resolves templates, and starts with none. Overwrites, so the machine
    never keeps a stale copy. Raises HerdrError on failure, since a launch
    could not find the template anyway."""
    ran = run_hc(["file", "write", "--on", on, f".config/herdr-core/templates/{name}.md",
                  "--json"], stdin=text)
    if ran.code != 0:
        raise HerdrError(f"cannot copy template {name} to {on}: {ran.err.strip()}")


def address(name: str, on: str | None) -> str:
    """How hc names a terminal: the bare name, or MACHINE/name on a machine."""
    return f"{on}/{name}" if on else name


def free_name(wanted: str) -> str:
    """`wanted` when no live terminal has that name, else the first of
    wanted-2, wanted-3, ... that none has. Raises HerdrError when hc ls fails."""
    taken = {terminal.name for terminal in ls()}
    return next(name for n in range(1, len(taken) + 2)
                if (name := wanted if n == 1 else f"{wanted}-{n}") not in taken)


def chat_tabs(chat: str) -> list[str]:
    """The addresses of the live herdr tabs labelled with ECA chat `chat`."""
    return [terminal.address for terminal in ls("--label", f"eca.chat={chat}")]


def last_lines(terminal: str, count: int = 5) -> str:
    """The last `count` non-blank lines of `terminal`'s screen, for a message."""
    ran = run_hc(["read", terminal])
    lines = [line for line in (ran.out or ran.err).splitlines() if line.strip()]
    return "\n".join("  " + line for line in lines[-count:])


def focused_pane() -> str | None:
    """The id of the pane the visible Herdr window focuses, from view.json:
    the shown space (active), its selected tab (spaces, keyed by space id),
    that tab's focused pane. Another machine's ids carry 'MACHINE/'. None
    when Herdr has no view (never ran); HerdrError when it can't be read."""
    path = home() / ".config/herdr-app/view.json"
    if not path.exists():
        return None
    try:
        view = _View.model_validate_json(path.read())
        return view.tabs[view.spaces[view.active]].focused
    except (OSError, ValidationError, KeyError) as err:
        raise HerdrError(f"cannot tell which herdr tab is focused, from {path}: {err}") from err


def pane_node(node: Node, pane: str) -> Node | None:
    """The node with id `pane` in a layout tree, depth first."""
    if node.id == pane:
        return node
    return next(filter(None, (pane_node(child, pane) for child in node.children)), None)


def focused_terminal(layout_timeout: float) -> str | None:
    """The hc address of the terminal the visible Herdr window focuses: the
    focused pane (see focused_pane), looked up by id in the Herdr layout,
    whose blocks name their terminal. Pane ids are Herdr's own ('p3850...'),
    or 'adopt:p:t11' for a terminal hcs put in a tab: only the layout maps
    both. Another machine's pane 'vm/<id>' is looked up in vm's layout and
    gives 'vm/t3' (unverified with a VM up). A pane in a background tab or
    space does not count; None when nothing is focused, a mod pane (no
    terminal) is, or Herdr has no view. Raises HerdrError when the view or
    the layout can't be read, or the pane is not in the layout. Herdr
    offers focused() to its own mods only, and hc has no such query; view.json
    is Herdr's file, whose shape it has changed before (dotfiles-axs)."""
    pane = focused_pane()
    if pane is None:
        return None
    machine, _, local_pane = pane.rpartition("/")
    layout = herdr_layout(machine or None, layout_timeout)
    found = next(filter(None, (pane_node(tab.root, local_pane)
                               for spc in layout.spaces for tab in spc.tabs)), None)
    if found is None:
        raise HerdrError(f"cannot tell which herdr tab is focused: pane {pane} is not "
                         "in the Herdr layout")
    terminal = found.content.get("terminal")
    if terminal is None:
        return None
    return f"{machine}/{terminal}" if machine else str(terminal)
