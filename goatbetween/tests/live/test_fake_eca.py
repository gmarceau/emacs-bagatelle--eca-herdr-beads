"""Layer 3: the fake ECA's server answers as a real ECA server does.

The fake ECA (fake-eca/eca-chat.el) pretends what ECA's server does
with chat/update, chat/list and chat/open, and the live tests of
finding, reopening and titling chats trust it.  The same steps run on
the fake, in a throwaway Emacs, and on a real `eca server` (see
eca_server.py), and must give the same answers.  Skipped when the ECA
server ($ECA) is missing.
"""

import json
import time
import uuid
from pathlib import Path
from typing import Any, Protocol

from eca_herdr_goatbetween.emacs import Emacs
from tests.live.eca_server import MODEL, EcaServer
from tests.live.test_eca_module import MODULE, require_eca


class Server(Protocol):
    """What the steps do to an ECA server, and to the chats Emacs shows."""

    def new_chat(self) -> str:
        """Make a chat, with no prompt yet; return its id."""

    def prompt(self, chat_id: str) -> None:
        """Send a prompt to the chat `chat_id`."""

    def close(self, chat_id: str) -> None:
        """Kill the chat's buffer, if Emacs has one."""

    def request(self, method: str, params: dict[str, str]) -> Any:
        """Send METHOD with PARAMS to the server; return its answer."""


class FakeServer:
    """The fake ECA in the Emacs `emacs`, its one session on /w."""

    def __init__(self, emacs: Emacs) -> None:
        self.emacs = emacs
        emacs.eval('(fake-eca-add-session "/w")')

    def new_chat(self) -> str:
        return str(json.loads(self.emacs.eval(
            "(with-current-buffer (eca-chat--new-chat (cdar eca--sessions)) eca-chat--id)")))

    def prompt(self, chat_id: str) -> None:
        self.emacs.eval(f'(with-current-buffer (fake-eca--buffer "{chat_id}")'
                        ' (eca-chat--send-prompt (eca-session) "hello"))')

    def close(self, chat_id: str) -> None:
        self.emacs.eval(f'(fake-eca-kill "{chat_id}")')

    def request(self, method: str, params: dict[str, str]) -> Any:
        plist = " ".join(f':{name} "{value}"' for name, value in params.items())
        return json.loads(json.loads(self.emacs.eval(
            f'(json-encode (eca-api-request-sync (cdar eca--sessions)'
            f' :method "{method}" :params (list {plist})))')))


class RealServer:
    """A real ECA server; Emacs's buffers are not its business."""

    def __init__(self, server: EcaServer) -> None:
        self.server = server

    def new_chat(self) -> str:
        return str(uuid.uuid4())

    def prompt(self, chat_id: str) -> None:
        self.request("chat/prompt", {"chatId": chat_id, "message": "hello", "model": MODEL})

    def close(self, chat_id: str) -> None:
        pass

    def request(self, method: str, params: dict[str, str]) -> Any:
        answer, _ = self.server.request(method, params, timeout=30)
        return answer["result"]


def journey(server: Server) -> list[Any]:
    """Take a chat that never had a prompt and one that had, rename and
    close both, then list and open them; return what the server said."""
    def found(chat_id: str) -> tuple[bool, str | None]:
        got = server.request("chat/open", {"chatId": chat_id})
        return bool(got.get("found")), got.get("title")

    def titles() -> list[str | None]:
        return [chat.get("title") for chat in server.request("chat/list", {})["chats"]]

    seen: list[Any] = []
    quiet = server.new_chat()
    # ECA's server learns of a chat at its first prompt: before, a rename is dropped.
    server.request("chat/update", {"chatId": quiet, "title": "Too soon"})
    server.close(quiet)
    seen += [titles(), found(quiet)]
    chat = server.new_chat()
    server.prompt(chat)
    server.request("chat/update", {"chatId": chat, "title": "Renamed"})
    server.close(chat)
    seen += [titles(), found(chat), found(str(uuid.uuid4()))]
    return seen


def test_the_fake_eca_server_answers_as_a_real_one(
    emacs_daemon: Emacs, tmp_path: Path,
) -> None:
    require_eca()
    expected = [[], (False, None), ["Renamed"], (True, "Renamed"), (False, None)]
    assert journey(FakeServer(emacs_daemon)) == expected
    real = EcaServer(tmp_path / "eca", MODULE, {})
    try:
        real.start()
        assert journey(RealServer(real)) == expected
    finally:
        real.stop()


def test_a_real_servers_chat_list_dates_each_chat_in_milliseconds(tmp_path: Path) -> None:
    """herdr.el's resume picker sorts closed chats by chat/list's updatedAt,
    which its unit tests take for milliseconds since the epoch, with the
    chat's id and title beside it."""
    require_eca()
    real = EcaServer(tmp_path / "eca", MODULE, {})
    try:
        real.start()
        server = RealServer(real)
        chat = server.new_chat()
        before = time.time() * 1000
        server.prompt(chat)
        server.request("chat/update", {"chatId": chat, "title": "Dated"})
        listed = server.request("chat/list", {})["chats"]
        after = time.time() * 1000
    finally:
        real.stop()
    assert [(entry["id"], entry["title"]) for entry in listed] == [(chat, "Dated")]
    assert before - 1000 <= listed[0]["updatedAt"] <= after
