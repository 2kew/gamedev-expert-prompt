#!/usr/bin/env python3
"""Serve Game Dev Translator's interactive pages on IPv4 loopback until Ctrl+C."""

import argparse
import errno
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import socket
import socketserver
import stat
import sys
import threading
import time
import webbrowser

import lessons

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
DEFAULT_PORT = 8765
PAGES = {
    "guide": "index.html",
    "games": "profiles/index.html",
    "designer": "designer/index.html",
    "labs": "labs/index.html",
    "references": "references/index.html",
    "motion": "playground/index.html",
}
ASSETS = """
labs/fog.html labs/fog.css labs/fog.js
assets/icon.svg web/catalog.js web/guide.js web/guide.css web/handoff.js
profiles/catalog.js profiles/app.js profiles/profiles.css
designer/designer.js designer/designer.css designer/examples.js designer/model.js
labs/labs.css labs/labs.js labs/scenes.js labs/stage.js labs/light.js labs/terrain.js
labs/dynamics.js labs/motion.js labs/image.js labs/surface.js
references/reference.css references/reference.js references/measure.js
playground/app.js playground/brief.js playground/physics.js playground/scene.js playground/style.css
""".split()
ROUTES = {"/" + name: name for name in (*PAGES.values(), *ASSETS)}
ROUTES.update({"/" + name.removesuffix("index.html"): name for name in PAGES.values()})
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}


def open_public(name):
    """Only called with fixed route values. Inspect each component before descending."""
    path = ROOT
    for part in Path(name).parts:
        path /= part
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise FileNotFoundError
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise FileNotFoundError
    return path.open("rb")


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass  # Request targets may contain private queries.

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass  # The browser cancelled a download.

    def allowed(self):
        authority = HOST if self.server.server_port == 80 else f"{HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [authority]:
            return False
        if self.headers.get_all("Origin", []) not in ([], ["http://" + authority]):
            return False
        site = self.headers.get("Sec-Fetch-Site")
        return site in (None, "none", "same-origin") or (
            self.headers.get("Sec-Fetch-Mode") == "navigate"
            and self.headers.get("Sec-Fetch-Dest") == "document"
        )

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        name = ROUTES.get(self.path.partition("?")[0])
        if not name:
            return self.send_error(404)
        try:
            with open_public(name) as asset:
                data = asset.read()
        except OSError:
            return self.send_error(404)
        self.server.last_access = time.monotonic()
        self.send_response(200)
        self.send_header("Content-Type", TYPES[Path(name).suffix] + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(data)

    do_HEAD = do_GET


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        # Avoid HTTPServer's reverse DNS lookup and Windows shared port binding.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def run(self, idle_seconds):
        self.last_access = time.monotonic()
        while True:
            if idle_seconds:
                remaining = idle_seconds - (time.monotonic() - self.last_access)
                if remaining <= 0:
                    return
                self.timeout = min(remaining, 0.5)
            else:
                self.timeout = 0.5
            self.handle_request()


def listen(port):
    try:
        return LocalServer((HOST, DEFAULT_PORT if port is None else port), Handler)
    except OSError as error:
        # Winsock can also deny access to an exclusively bound or reserved port.
        unavailable = error.errno in (errno.EADDRINUSE, 10013) or getattr(error, "winerror", None) == 10013
        if port is not None or not unavailable:
            raise
        return LocalServer((HOST, 0), Handler)


def open_tab(url):
    # Some browser controllers wait for the tab to close. The request loop
    # must be free to serve it even in that case.
    try:
        if webbrowser.open_new_tab(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print("Could not launch a browser. Open the printed URL manually.", file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--page", choices=PAGES, default="guide")
    target.add_argument("--lesson", help="verified experiment ID from an answer")
    target.add_argument("--request", help="short player description, or - to read one line from stdin")
    parser.add_argument("--open", action="store_true", help="open the selected example in the local browser")
    parser.add_argument("--port", type=int, help="default 8765 with automatic fallback, 0 for random")
    parser.add_argument("--json", action="store_true", help="print one JSON line when ready")
    parser.add_argument("--idle-minutes", type=float, default=120, help="default 120, 0 disables")
    args = parser.parse_args()
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if not math.isfinite(args.idle_minutes) or args.idle_minutes < 0:
        parser.error("idle minutes must be finite and nonnegative")
    lesson = None
    if args.request is not None:
        query = sys.stdin.readline(502) if args.request == "-" else args.request
        if not 1 <= len(query.strip()) <= 500:
            parser.error("provide a description of 1 to 500 characters")
        lesson = lessons.recommend(query.strip())
    elif args.lesson is not None:
        lesson = lessons.by_id(args.lesson)
    if (args.lesson is not None or args.request is not None) and not lesson:
        parser.error("no matching lesson; clarify the desired effect before opening a lab")
    try:
        server = listen(args.port)
    except OSError as error:
        port = DEFAULT_PORT if args.port is None else args.port
        parser.error(f"cannot listen on {HOST}:{port}: {error}")
    with server:
        # Check the whole advertised site before emitting a ready line. Avoid
        # loading the large catalogs into memory until a browser requests them.
        for name in dict.fromkeys(ROUTES.values()):
            try:
                with open_public(name) as asset:
                    if not asset.read(1):
                        parser.error(f"empty page or asset: {name}")
            except OSError:
                parser.error(f"cannot read packaged page or asset: {name}")
        port = server.server_port
        pages = {key: f"http://{HOST}:{port}/{path}" for key, path in PAGES.items()}
        url = f"http://{HOST}:{port}/{lesson['path']}" if lesson else pages[args.page]
        ready = dict(url=url, pages=pages, port=port, pid=os.getpid())
        if lesson:
            ready["lesson"] = lesson
        print(json.dumps(ready) if args.json else url, flush=True)
        if args.open:
            threading.Thread(target=open_tab, args=(url,), daemon=True).start()
        try:
            server.run(args.idle_minutes * 60)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
