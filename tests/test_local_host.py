"""Exercise the local host using real IPv4 loopback sockets."""

from http.client import HTTPConnection
import json
from pathlib import Path
import queue
import re
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from urllib.parse import urljoin, urlsplit

import local_host as host


class RequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = host.listen(0)
        cls.addClassCleanup(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, status=200, method="GET", **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            conn.request(method, path, headers=headers)
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, status, path)
            return response.headers, body
        finally:
            conn.close()

    def test_pages_aliases_and_all_local_dependencies(self):
        paths = set()
        for name in (*host.PAGES.values(), "labs/fog.html"):
            path = "/" + name
            headers, body = self.request(path)
            self.assertEqual(headers.get_content_type(), "text/html")
            self.assertEqual(body, (host.ROOT / name).read_bytes())
            self.assertEqual(body, self.request(path.removesuffix("index.html") + "?x=1")[1])
            paths.add(path)
            for link in re.findall(r'(?:href|src)="([^"]+)"', body.decode()):
                url = urlsplit(urljoin(path, link))
                if not url.scheme:
                    paths.add(url.path)
        for path in paths:
            headers, body = self.request(path, method="HEAD")
            self.assertEqual(body, b"")
            self.assertEqual(int(headers["Content-Length"]), (host.ROOT / path[1:]).stat().st_size)
            self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertEqual(paths, {"/" + name for name in (*host.PAGES.values(), *host.ASSETS)})

    def test_private_paths_and_unsupported_methods(self):
        for path in ("/.git/config", "/local_host.py", "/README.md", "/profiles/games.json",
                     "/data/", "/web/", "/web/private.js", "/labs/../index.html",
                     "/%2e%2e/index.html", "/labs%2findex.html", "/index.html:stream",
                     "/labs\\index.html", "/index.html.", "/index.html%00"):
            self.request(path, 404)
        self.request("/", 501, "POST")

    def test_authority_and_cross_origin(self):
        for headers in ({"Host": "example.org"}, {"Host": "127.0.0.1:0"},
                        {"Origin": "https://example.org"}, {"Origin": "null"},
                        {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}):
            self.request("/web/catalog.js", 403, **headers)
        self.request("/", **{"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate",
                             "Sec-Fetch-Dest": "document"})

    def test_reparse_points_on_directory_and_file(self):
        original = Path.lstat
        for component in ("labs", "labs.js"):
            def checked(path):
                if path.name == component:
                    return mock.Mock(st_mode=original(path).st_mode,
                                     st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return original(path)

            with mock.patch.object(Path, "lstat", checked):
                self.request("/labs/labs.js", 404)

    def test_symlink_on_directory_and_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            try:
                (root / "labs").symlink_to(host.ROOT / "labs", target_is_directory=True)
                (root / "index.html").symlink_to(host.ROOT / "index.html")
            except OSError as error:
                self.skipTest(str(error))
            with mock.patch.object(host, "ROOT", root):
                self.request("/labs/labs.js", 404)
                self.request("/", 404)


class CommandTests(unittest.TestCase):
    command = [sys.executable, "-B", str(host.ROOT / "local_host.py")]

    def test_only_implicit_port_falls_back(self):
        self.assertEqual(host.DEFAULT_PORT, 8765)
        with host.listen(0) as busy, mock.patch.object(host, "DEFAULT_PORT", busy.server_port):
            with host.listen(None) as fallback:
                self.assertEqual(fallback.server_name, "127.0.0.1")
                self.assertNotEqual(busy.server_port, fallback.server_port)
            result = subprocess.run([*self.command, "--port", str(busy.server_port)],
                                    capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot listen", result.stderr)
            self.assertFalse(result.stdout)

    def test_windows_exclusive_bind_denial(self):
        denied = PermissionError(13, "reserved port")
        denied.winerror = 10013
        fallback = object()
        with mock.patch.object(host, "LocalServer", side_effect=[denied, fallback, denied]) as listen:
            self.assertIs(host.listen(None), fallback)
            self.assertEqual(listen.call_args.args[0], (host.HOST, 0))
            with self.assertRaises(PermissionError):
                host.listen(8765)

    def test_incomplete_site_never_reports_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "local_host.py"
            copy.write_bytes(Path(host.__file__).read_bytes())
            (copy.parent / "lessons.py").write_bytes(Path(host.lessons.__file__).read_bytes())
            for name in set(host.ROUTES.values()) - {"labs/labs.js"}:
                asset = copy.parent / name
                asset.parent.mkdir(exist_ok=True)
                asset.write_bytes(b"placeholder")
            result = subprocess.run([sys.executable, "-B", str(copy), "--port", "0", "--json",
                                     "--idle-minutes", "0.001"], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"cannot read packaged page or asset: labs/labs.js", result.stderr)
            self.assertFalse(result.stdout)

    def test_ready_line_then_idle_exit_without_request_logs(self):
        with subprocess.Popen([*self.command, "--page", "motion", "--port", "0", "--json",
                               "--idle-minutes", "0.02"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as process:
            try:
                lines = queue.Queue()
                reader = threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True)
                reader.start()
                ready = json.loads(lines.get(timeout=5))
                reader.join(timeout=1)
                # A Windows venv can put a redirector between Popen and Python.
                self.assertIsInstance(ready["pid"], int)
                self.assertGreater(ready["pid"], 0)
                self.assertIsNone(process.poll())
                self.assertEqual(ready["url"], ready["pages"]["motion"])
                self.assertEqual(set(ready["pages"]), set(host.PAGES))
                self.assertEqual(ready["url"], f"http://127.0.0.1:{ready['port']}/playground/index.html")
                conn = HTTPConnection("127.0.0.1", ready["port"], timeout=5)
                try:
                    conn.request("GET", "/private?secret")
                    self.assertEqual(conn.getresponse().status, 404)
                finally:
                    conn.close()
                self.assertEqual(process.communicate(timeout=5), ("", ""))
                self.assertEqual(process.returncode, 0)
            finally:
                if process.poll() is None:
                    process.kill()

    def test_guided_request_does_not_forward_player_text(self):
        command = [*self.command, "--json", "--port", "0", "--idle-minutes", "0.001"]
        result = subprocess.run([*command, "--request", "-"], input="I want fog in my game\n",
                                text=True, capture_output=True, check=True, timeout=5)
        ready = json.loads(result.stdout)
        self.assertEqual(ready["lesson"]["id"], "fog")
        self.assertEqual(ready["url"], f"http://127.0.0.1:{ready['port']}/labs/fog.html")
        self.assertNotIn("I want fog in my game", result.stdout + result.stderr)
        for flag, value in (("--lesson", "../private"), ("--request", "fog of war"),
                            ("--request", "I want fog removed"), ("--request", "fog on the world map"),
                            ("--request", "x" * 501), ("--request", "")):
            result = subprocess.run([*command, flag, value], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)

    def test_browser_opt_in_uses_only_selected_loopback_url(self):
        import contextlib
        import io
        started = threading.Event()
        def opened(url):
            started.set()
            return True
        for extra in ([], ["--open"]):
            args = [*self.command, "--lesson", "light-03", "--port", "0", "--json",
                    "--idle-minutes", "0.004", *extra]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", args[2:]), contextlib.redirect_stdout(out), \
                    mock.patch.object(host.webbrowser, "open_new_tab", side_effect=opened) as browser:
                host.main()
                ready = json.loads(out.getvalue())
                self.assertEqual(ready["url"], f"http://127.0.0.1:{ready['port']}/labs/index.html?focus=1#light-03")
                if extra:
                    self.assertTrue(started.wait(2))
                    browser.assert_called_once_with(ready["url"])
                else:
                    browser.assert_not_called()

    def test_plain_url_and_invalid_options(self):
        result = subprocess.run([*self.command, "--port", "0", "--idle-minutes", "0.001"],
                                capture_output=True, text=True, check=True, timeout=5)
        self.assertRegex(result.stdout, r"^http://127\.0\.0\.1:\d+/index\.html\n$")
        for flag, value in (("--port", "-1"), ("--port", "65536"), ("--idle-minutes", "nan"),
                            ("--idle-minutes", "-1"), ("--page", "private")):
            result = subprocess.run([*self.command, flag, value], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 2)
