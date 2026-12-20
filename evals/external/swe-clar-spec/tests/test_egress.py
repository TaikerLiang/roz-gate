#!/usr/bin/env python3
"""The allow-list proxy against loopback stand-ins (#479).

    python3 tests/test_egress.py

No model, no container, and no network beyond 127.0.0.1: the "outside" is an
echo server this test starts.
"""

import io
import json
import os
import socket
import socketserver
import sys
import threading
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import egress  # noqa: E402


class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        while data := self.request.recv(4096):
            self.request.sendall(b"echo:" + data)


def closed_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Case(unittest.TestCase):
    def setUp(self):
        self.echo = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Echo)
        self.echo.daemon_threads = True
        threading.Thread(target=self.echo.serve_forever, daemon=True).start()
        self.port = self.echo.server_address[1]
        self.log = io.StringIO()
        self.servers = [self.echo]

    def tearDown(self):
        for s in self.servers:
            s.shutdown()
            s.server_close()

    def serve(self, allow, forwards=()):
        made = egress.serve("127.0.0.1:0", allow, forwards, self.log)
        self.servers += made
        return made[0].server_address[1]

    def ask(self, proxy, request, then=b""):
        """The proxy's status line for `request`, and what came back for
        `then` when a tunnel opened."""
        with socket.create_connection(("127.0.0.1", proxy), timeout=5) as s:
            s.sendall(request)
            head = b""
            while b"\r\n\r\n" not in head:
                data = s.recv(4096)
                if not data:
                    break
                head += data
            status = head.split(b"\r\n", 1)[0].decode()
            back = b""
            if then and " 200 " in status:
                s.sendall(then)
                back = s.recv(4096)
        return status, back

    def connect(self, proxy, where, then=b"", extra=""):
        return self.ask(proxy, f"CONNECT {where} HTTP/1.1\r\n{extra}\r\n".encode(), then)

    def lines(self):
        return [json.loads(x) for x in self.log.getvalue().splitlines()]


class TestAllowList(Case):
    def test_a_listed_host_and_port_gets_a_tunnel(self):
        proxy = self.serve([f"localhost:{self.port}"])
        status, back = self.connect(proxy, f"localhost:{self.port}", b"ping")
        self.assertEqual((status, back), ("HTTP/1.1 200 Connection established", b"echo:ping"))
        self.assertEqual(self.lines(), [{"target": f"localhost:{self.port}", "verdict": "allowed"}])

    def test_a_host_that_is_not_listed_is_refused(self):
        proxy = self.serve([f"localhost:{self.port}"])
        status, _ = self.connect(proxy, f"example.com:{self.port}")
        self.assertEqual(status, "HTTP/1.1 403 Forbidden")
        self.assertEqual(
            self.lines(), [{"target": f"example.com:{self.port}", "verdict": "refused"}]
        )

    def test_the_match_is_exact(self):
        proxy = self.serve([f"localhost:{self.port}"])
        for other in ("sub.localhost", "xlocalhost", "localhost.", "localhost.example.com"):
            with self.subTest(other):
                status, _ = self.connect(proxy, f"{other}:{self.port}", b"ping")
                self.assertEqual(status, "HTTP/1.1 403 Forbidden")

    def test_another_port_of_a_listed_host_is_refused(self):
        proxy = self.serve([f"localhost:{self.port}"])
        self.assertEqual(self.connect(proxy, "localhost:443")[0], "HTTP/1.1 403 Forbidden")

    def test_a_host_name_matches_in_any_case(self):
        proxy = self.serve([f"LocalHost:{self.port}"])
        self.assertIn(" 200 ", self.connect(proxy, f"LOCALHOST:{self.port}")[0])

    def test_an_ip_literal_is_refused_unless_it_is_listed(self):
        proxy = self.serve([f"localhost:{self.port}"])
        self.assertEqual(self.connect(proxy, f"127.0.0.1:{self.port}")[0], "HTTP/1.1 403 Forbidden")
        listed = self.serve([f"127.0.0.1:{self.port}"])
        self.assertIn(" 200 ", self.connect(listed, f"127.0.0.1:{self.port}")[0])

    def test_any_other_method_is_refused(self):
        proxy = self.serve([f"localhost:{self.port}"])
        for request in (
            f"GET http://localhost:{self.port}/ HTTP/1.1\r\n\r\n",
            f"POST http://localhost:{self.port}/v1/messages HTTP/1.1\r\n\r\n",
            "CONNECT not a target HTTP/1.1\r\n\r\n",
            f"GET localhost:{self.port} HTTP/1.1\r\n\r\n",
        ):
            with self.subTest(request):
                status, _ = self.ask(proxy, request.encode())
                self.assertEqual(status, "HTTP/1.1 405 Method Not Allowed")
        self.assertEqual(self.lines(), [{"target": "invalid", "verdict": "refused"}] * 4)

    def test_a_listed_target_that_cannot_be_reached_is_said_so(self):
        port = closed_port()
        proxy = self.serve([f"localhost:{port}"])
        self.assertEqual(self.connect(proxy, f"localhost:{port}")[0], "HTTP/1.1 502 Bad Gateway")
        self.assertEqual(self.lines(), [{"target": f"localhost:{port}", "verdict": "unreachable"}])


class TestLog(Case):
    def test_the_log_holds_the_target_and_the_verdict_and_nothing_else(self):
        proxy = self.serve([f"localhost:{self.port}"])
        header = "Proxy-Authorization: Basic HEADER-SECRET\r\nX-Api-Key: HEADER-SECRET\r\n"
        self.connect(proxy, f"localhost:{self.port}", b"BODY-SECRET", extra=header)
        self.connect(proxy, f"example.com:{self.port}", extra=header)
        self.assertEqual([sorted(x) for x in self.lines()], [["target", "verdict"]] * 2)
        self.assertNotIn("SECRET", self.log.getvalue())

    def test_what_is_not_a_target_is_not_logged_as_one(self):
        proxy = self.serve([])
        self.ask(proxy, b"GET /?key=QUERY-SECRET HTTP/1.1\r\n\r\n")
        self.assertNotIn("SECRET", self.log.getvalue())


class TestForward(Case):
    def test_a_forward_reaches_its_one_target(self):
        listen = closed_port()
        self.serve([], [(str(listen), f"127.0.0.1:{self.port}")])
        with socket.create_connection(("127.0.0.1", listen), timeout=5) as s:
            s.sendall(b"ping")
            self.assertEqual(s.recv(4096), b"echo:ping")
        self.assertEqual(self.lines(), [{"forward": listen, "verdict": "forwarded"}])

    def test_without_a_forward_nothing_listens_but_the_proxy(self):
        proxy = self.serve([])
        self.assertEqual([s.server_address[1] for s in self.servers[1:]], [proxy])

    def test_a_forward_is_no_way_round_the_allow_list(self):
        listen = closed_port()
        proxy = self.serve([], [(str(listen), f"127.0.0.1:{self.port}")])
        self.assertEqual(self.connect(proxy, f"127.0.0.1:{self.port}")[0], "HTTP/1.1 403 Forbidden")


class TestSource(unittest.TestCase):
    def test_it_imports_the_standard_library_only_and_answers_no_dns(self):
        import ast

        tree = ast.parse((CODE / "egress.py").read_text())
        names = {
            a.name.split(".")[0]
            for n in ast.walk(tree)
            if isinstance(n, (ast.Import, ast.ImportFrom))
            for a in (n.names if isinstance(n, ast.Import) else [ast.alias(n.module)])
        }
        self.assertLessEqual(names, set(sys.stdlib_module_names))
        # every listener is a TCP one: nothing here could answer a DNS question
        self.assertNotIn("SOCK_DGRAM", (CODE / "egress.py").read_text())
        self.assertNotIn("UDPServer", (CODE / "egress.py").read_text())


if __name__ == "__main__":
    unittest.main()
