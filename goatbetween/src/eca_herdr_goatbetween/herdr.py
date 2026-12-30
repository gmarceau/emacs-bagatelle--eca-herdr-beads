"""Herdr, as hcs sees it: the hc core (terminals, templates, its Herdr
layout document) and the Herdr app's view."""
import hashlib
import json
import os
import subprocess
from typing import Any


def hc(*args: str) -> Any:
    """One hc JSON call: its JSON, or on failure hc's error JSON from stderr,
    {'error': {'kind': ..., 'message': ...}}. Non-JSON output crashes."""
    # --json goes right after the subcommand: after hc run's trailing task
    # words it would become part of the task text.
    command, *rest = args
    out = subprocess.run(["hc", command, "--json", *rest], capture_output=True, text=True)
    return json.loads(out.stdout if out.returncode == 0 else out.stderr)


def herdr_layout(on: str | None) -> Any:
    """The machine's Herdr layout: its core's 'herdr-app' document, read (never
    written) with doc.get over `hc connect`. Crashes when it can't be read."""
    params = {"name": "herdr-app", **({"on": on} if on else {})}
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "doc.get", "params": params})
    out = subprocess.run(["hc", "connect"], input=request + "\n", capture_output=True,
                         text=True, check=True, timeout=30)
    reply = json.loads(out.stdout.splitlines()[0])
    if "error" in reply or not isinstance(reply["result"]["value"], dict):
        raise RuntimeError(f"cannot read the Herdr layout{' on ' + on if on else ''}: {reply}")
    return reply["result"]["value"]


def project(path: str, on: str | None) -> str:
    """The git root of path on the machine, else path itself."""
    out = subprocess.run(["hc", "exec", *(["--on", on] if on else []),
                          "git", "-C", path, "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if out.returncode == 0:
        return out.stdout.strip()
    if "not a git repository" in out.stderr:
        return os.path.normpath(path)
    raise RuntimeError(f"cannot find the project of {path}: {out.stderr.strip()}")


def first_terminal(node: Any) -> Any:
    """The first terminal id in a layout tree (a herdr tab's root), depth first."""
    if "terminal" in node.get("content", {}):
        return node["content"]["terminal"]
    return next(filter(None, map(first_terminal, node.get("children", []))), None)


def space(cwd: str, on: str | None) -> str:
    """The Herdr space id for children working in cwd: the first space (in
    Herdr's order) whose first terminal is now in the same project (git root of
    cwd, else cwd), else a fixed id made from the project, which Herdr turns
    into a new space, the same one for the next child."""
    wanted = project(cwd, on)
    for spc in herdr_layout(on)["spaces"]:
        terminal = next(filter(None, (first_terminal(tab["root"]) for tab in spc["tabs"])), None)
        got = terminal and hc("get", f"{on}/{terminal}" if on else terminal)
        if not got or "error" in got:
            continue
        where = (got.get("foreground") or {}).get("cwd") or got["cwd"]  # live, else start
        if project(where, on) == wanted:
            return str(spc["id"])
    return "hcs-" + hashlib.sha1(wanted.encode()).hexdigest()[:16]


def write_template(name: str, text: str) -> None:
    """Write template `name`, its file's `text`, into hc's templates folder, for this launch and
    for `hc run` by hand. Replaces whatever is there, a link from an older hcs
    included, never writing through it."""
    dest = os.path.expanduser(f"~/.config/herdr-core/templates/{name}.md")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = f"{dest}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, dest)  # replaces a link itself, not the file it points to


def push_template(name: str, text: str, on: str) -> None:
    """Write template `name`, its file's `text`, onto machine `on`: its own core resolves
    templates, and starts with none. Overwrites, so the machine never keeps a
    stale copy. Crashes on failure, since a launch could not find the template
    anyway."""
    out = subprocess.run(
        ["hc", "file", "write", "--on", on, f".config/herdr-core/templates/{name}.md", "--json"],
        input=text, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"cannot copy template {name} to {on}: {out.stderr.strip()}")


def address(name: str, on: str | None) -> str:
    """How hc names a terminal: the bare name, or MACHINE/name on a machine."""
    return f"{on}/{name}" if on else name


def free_name(wanted: str) -> str:
    """`wanted` when no live terminal has that name, else the first of
    wanted-2, wanted-3, ... that none has. Crashes when hc ls fails."""
    listed = hc("ls")
    if "error" in listed:
        raise RuntimeError(f"hc ls failed: {err_text(listed)}")
    taken = {terminal.get("name") for terminal in listed["terminals"]}
    return next(name for n in range(1, len(taken) + 2)
                if (name := wanted if n == 1 else f"{wanted}-{n}") not in taken)


def chat_tabs(chat: str) -> list[str]:
    """The addresses of the live herdr tabs labelled with ECA chat `chat`."""
    listed = hc("ls", "--label", f"eca.chat={chat}")
    if "error" in listed:
        raise RuntimeError(f"hc ls failed: {err_text(listed)}")
    return [terminal["address"] for terminal in listed["terminals"]]


def last_lines(terminal: str, count: int = 5) -> str:
    """The last `count` non-blank lines of `terminal`'s screen, for a message."""
    out = subprocess.run(["hc", "read", terminal], capture_output=True, text=True)
    lines = [line for line in (out.stdout or out.stderr).splitlines() if line.strip()]
    return "\n".join("  " + line for line in lines[-count:])


def err_text(hc_json: Any) -> str:
    return str(hc_json["error"]["message"])


def focused_terminal() -> str | None:
    """The hc address of the terminal the visible Herdr window focuses:
    view.json's spaces[active] window, its focused pane 'adopt:p:t11' ->
    't11'. Herdr prefixes another machine's ids with 'MACHINE/'
    ('vm/adopt:p:t3' -> 'vm/t3'; unverified with a VM up). A background
    window's focused pane does not count; None when nothing is focused or
    the view can't be read (herdr down, an odd shape)."""
    try:
        with open(os.path.expanduser("~/.config/herdr-app/view.json")) as f:
            view = json.load(f)
        prefix, adopted, pane = view["tabs"][view["spaces"][view["active"]]]["focused"] \
            .partition("adopt:p:")
        return str(prefix + pane if adopted else prefix)
    except Exception:
        return None

