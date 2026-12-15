"""Serve a folder over HTTP on a free local port (``serve:`` in project.yaml).

Used by the offline demo project, and handy for any static prototype or design mock-up.
"""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def serve(folder: Path) -> tuple[str, ThreadingHTTPServer]:
    handler = functools.partial(_QuietHandler, directory=str(folder))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True, name="bddkit-devserver").start()
    return f"http://127.0.0.1:{server.server_address[1]}", server
