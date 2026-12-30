"""A real ECA server for the live tests, driven over its JSON-RPC protocol.

It runs with only the module under test added, its own config and its
own XDG directories, and its one model is a fake provider on a closed
local port: a prompt that reached a model would fail at once, never
call a real one.  Module commands (`/name`) answer without a model,
and so do hooks (`hooks`, in ECA's config format): a chatStart hook is
how a test runs a shell command of the chat's own.  ECA reads its home
from the system, not from $HOME, so the XDG directories are what keep it off your own config and logins.
"""

import json
import os
import queue
import subprocess
import threading
import time
from typing import Any

from plumbum import LocalPath, local

from tests.support import read_lossily

ECA = os.environ.get("ECA", str(local.env.expand("~/.emacs.d/eca/eca")))
MODEL = "fake/m"
CONFIG = {
    "providers": {"fake": {"api": "openai-chat", "url": "http://127.0.0.1:9", "key": "x",
                           "models": {"m": {}}}},
    "defaultModel": MODEL,
}


class EcaServer:
    """`eca server` on workspace `root`, with the module `module`, the environment
    `env` and the hooks `hooks`."""

    def __init__(self, root: LocalPath, module: LocalPath, env: dict[str, str],
                 hooks: dict[str, Any] | None = None) -> None:
        self.root = root
        root.mkdir()
        (root / "config.json").write_text(json.dumps({**CONFIG, "hooks": hooks or {}}))
        folders = {name: root / name.lower() for name in (
            "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")}
        for folder in folders.values():
            folder.mkdir()
        full = {"PATH": os.environ.get("PATH", ""), **env,
                **{name: str(folder) for name, folder in folders.items()}}
        self.stderr = (root / "stderr.log").open("wb")
        self.process = subprocess.Popen(
            [ECA, "server", "--config-file", str(root / "config.json"),
             "--module", str(module)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr,
            env=full, cwd=root)
        self.messages: queue.Queue[dict[str, Any]] = queue.Queue()
        self.last_id = 0
        threading.Thread(target=self.read, daemon=True).start()

    def read(self) -> None:
        """Queue each message the server writes, until it exits."""
        assert self.process.stdout is not None
        out = self.process.stdout
        while True:
            headers: dict[str, str] = {}
            while (line := out.readline().decode().strip()):
                name, value = line.split(":", 1)
                headers[name.lower()] = value.strip()
            if not headers:
                return
            self.messages.put(json.loads(out.read(int(headers["content-length"]))))

    def write(self, message: dict[str, Any]) -> None:
        """Send `message` to the server."""
        assert self.process.stdin is not None
        body = json.dumps(message).encode()
        self.process.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.process.stdin.flush()

    def request(self, method: str, params: dict[str, Any],
                timeout: float = 60) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Send a request; return its answer and the notifications that came before it.

        Requests from the server get a null answer.
        """
        self.last_id += 1
        self.write({"jsonrpc": "2.0", "id": self.last_id, "method": method, "params": params})
        seen: list[dict[str, Any]] = []
        deadline = time.monotonic() + timeout
        while True:
            message = self.messages.get(timeout=max(0.01, deadline - time.monotonic()))
            if message.get("id") == self.last_id and "method" not in message:
                return message, seen
            if "method" in message and "id" in message:
                self.write({"jsonrpc": "2.0", "id": message["id"], "result": None})
            seen.append(message)

    def __enter__(self) -> "EcaServer":
        """Start the server (see `start`); stop it when the `with` block ends,
        or when it fails to start."""
        try:
            self.start()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_exc: object) -> None:
        self.stop()

    def start(self) -> None:
        """Initialize the server on its workspace and wait until its modules loaded."""
        self.request("initialize", {
            "processId": os.getpid(), "clientInfo": {"name": "goatbetween-tests"},
            "capabilities": {}, "workspaceFolders": [
                {"uri": self.root.as_uri(), "name": "ws"}]})
        self.write({"jsonrpc": "2.0", "method": "initialized", "params": {}})
        log = self.root / "stderr.log"
        deadline = time.monotonic() + 30
        while "Loaded module :gm/eca-herdr" not in read_lossily(log):
            if time.monotonic() > deadline or self.process.poll() is not None:
                raise RuntimeError(f"the module did not load: {log.read_text()[-2000:]}")
            time.sleep(0.2)

    def command(self, chat_id: str, text: str, timeout: float = 30) -> str:
        """Type `text`, a command, into chat `chat_id`; return what the chat shows for it."""
        _answer, seen = self.request("chat/prompt", {"chatId": chat_id, "message": text,
                                                     "model": MODEL})
        deadline = time.monotonic() + timeout
        while True:
            for message in seen:
                params = message.get("params", {})
                content = params.get("content", {})
                if (message.get("method") == "chat/contentReceived"
                        and params.get("chatId") == chat_id
                        and params.get("role") != "user" and content.get("type") == "text"):
                    return str(content["text"]).strip()
            seen = [self.messages.get(timeout=max(0.01, deadline - time.monotonic()))]

    def stop(self) -> None:
        """Stop the server."""
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.stderr.close()
