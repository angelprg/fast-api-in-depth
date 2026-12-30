"""A tiny mail server for tests and experiments.

It runs in threads, so it answers even while the event loop of a test is busy.
"""

import threading
import time
from email import message_from_bytes
from email.message import Message
from socketserver import StreamRequestHandler, ThreadingTCPServer
from typing import Self


class Conversation(StreamRequestHandler):
    server: MailServer

    def reply(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self) -> None:
        self.reply("220 ready")
        while line := self.rfile.readline():
            match line.split()[0].upper():
                case b"DATA":
                    self.reply("354 go ahead")
                    lines = iter(self.rfile.readline, b".\r\n")
                    message = message_from_bytes(b"".join(lines))
                    time.sleep(self.server.delay)
                    self.server.messages.append(message)
                    self.reply("250 accepted")
                case b"QUIT":
                    self.reply("221 bye")
                    return
                case _:
                    self.reply("250 ok")


class MailServer(ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, delay: float = 0) -> None:
        # Port 0 lets the operating system pick a free one.
        super().__init__(("127.0.0.1", 0), Conversation)
        self.messages: list[Message] = []
        self.delay = delay

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def __enter__(self) -> Self:
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *error: object) -> None:
        self.shutdown()
        self.server_close()
