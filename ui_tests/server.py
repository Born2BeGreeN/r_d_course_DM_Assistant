"""Private loopback fixture. Run with HW4's locked Python, under smoke.py."""
import logging
from pathlib import Path
import secrets
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn

from hw4.api import Settings, create_app
from hw4.http_contracts import Grant
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.test_public_policy import Native, Script


def stop_on_eof(server):
    sys.stdin.buffer.read()
    server.should_exit = True


def main():
    logging.disable(logging.INFO)
    # The parent passes a one-run credential over a private pipe, never via argv.
    campaign_key = sys.stdin.buffer.readline().strip().decode("ascii")
    grants = {
        campaign_key: Grant("test-dm", ("A",)),
        secrets.token_hex(32): Grant("test-dm", ("A",), can_confirm=True),
        secrets.token_hex(32): Grant("test-reader"),
    }
    with TemporaryDirectory(prefix="adventure-ui-") as state, socket.socket() as listener:
        settings = Settings(grants, state_dir=Path(state), persist_notes=True)
        app = create_app(settings, search_factory=Native, model_factory=lambda _: Script())
        use_fake_controls(app)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error"))
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        print(listener.getsockname()[1], flush=True)
        Thread(target=stop_on_eof, args=(server,), daemon=True).start()
        server.run(sockets=[listener])


if __name__ == "__main__":
    main()
