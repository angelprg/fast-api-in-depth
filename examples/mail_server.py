"""A tiny mail server for tests and experiments.

It runs in threads, so it answers even while the event loop of a test is busy.
"""

import argparse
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
    # How many connections may wait to be accepted. The default of 5 is too few for
    # experiments with many emails at once.
    request_queue_size = 128
    # Otherwise the port stays blocked for a while after the server was stopped.
    allow_reuse_address = True

    def __init__(self, delay: float = 0, port: int = 0) -> None:
        # Port 0 lets the operating system pick a free one.
        super().__init__(("127.0.0.1", port), Conversation)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="A mail server that can be slow.")
    parser.add_argument("--port", type=int, default=2525)
    parser.add_argument("--delay", type=float, default=0.5, help="seconds per email")
    options = parser.parse_args()
    with MailServer(options.delay, options.port) as server:
        print(f"Port {server.port}, {server.delay} s per email. Stop with Ctrl+C.")
        threading.Event().wait()
