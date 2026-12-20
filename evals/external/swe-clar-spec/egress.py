#!/usr/bin/env python3
"""The one door out of a run's network (#479, README § Network allow-list).

    egress.py --listen 0.0.0.0:3128 --allow api.anthropic.com:443 \\
              [--forward 8080=host.docker.internal:41234]

A container of the pilot sits on an internal docker network with no route
out. This process runs in a second container that is also on a network with
one, and does two things, both to a list fixed when it starts:

- `CONNECT host:port`: a tunnel, when `host:port` is on the allow-list.
  The match is exact: no suffix, no wildcard, no other port, and an IP
  literal only when that literal is listed. Anything else gets `403`, and
  any other method `405`. What goes through a tunnel is never read.
- `--forward port=host:port`: every connection to `port` is relayed to
  that one target (arm C's forge on the host).

It answers no DNS question and resolves a name only to open an allowed
connection. One JSON line per attempt goes to stdout: the target as
`host:port` (or the forward's port) and the verdict, and nothing else: no
header, no body, no byte of a tunnel. Standard library only.
"""

import argparse
import json
import re
import selectors
import socket
import socketserver
import sys
import threading

TARGET = re.compile(r"[A-Za-z0-9.\-\[\]:]{1,255}:[0-9]{1,5}")
HEAD_LIMIT, TIMEOUT = 8192, 10


def target(text):
    """`host:port` as (host, port), the host in lower case."""
    host, _, port = text.rpartition(":")
    return host.lower(), int(port)


def relay(a, b):
    """Bytes both ways until either side closes."""
    with selectors.DefaultSelector() as sel:
        sel.register(a, selectors.EVENT_READ, b)
        sel.register(b, selectors.EVENT_READ, a)
        while True:
            for key, _ in sel.select():
                data = key.fileobj.recv(65536)
                if not data:
                    return
                key.data.sendall(data)


def say(log, **line):
    log.write(json.dumps(line) + "\n")
    log.flush()


class Proxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, allow, log):
        self.allow, self.log = frozenset(allow), log
        super().__init__(address, Tunnel)


class Tunnel(socketserver.BaseRequestHandler):
    def reply(self, status):
        self.request.sendall(f"HTTP/1.1 {status}\r\nConnection: close\r\n\r\n".encode())

    def handle(self):
        self.request.settimeout(TIMEOUT)
        head = b""
        while b"\r\n\r\n" not in head and len(head) < HEAD_LIMIT:
            data = self.request.recv(4096)
            if not data:
                return
            head += data
        words = head.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
        asked = words[1] if len(words) == 3 and TARGET.fullmatch(words[1]) else None
        if words[0] != "CONNECT" or not asked:
            say(self.server.log, target="invalid", verdict="refused")
            return self.reply("405 Method Not Allowed")
        if target(asked) not in self.server.allow:
            say(self.server.log, target=asked, verdict="refused")
            return self.reply("403 Forbidden")
        try:
            upstream = socket.create_connection(target(asked), timeout=TIMEOUT)
        except OSError:
            say(self.server.log, target=asked, verdict="unreachable")
            return self.reply("502 Bad Gateway")
        say(self.server.log, target=asked, verdict="allowed")
        with upstream:
            self.request.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            self.request.settimeout(None)
            upstream.settimeout(None)
            relay(self.request, upstream)


class Forward(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, to, log):
        self.to, self.log = to, log
        super().__init__(address, Relayed)


class Relayed(socketserver.BaseRequestHandler):
    def handle(self):
        port = self.server.server_address[1]
        try:
            upstream = socket.create_connection(self.server.to, timeout=TIMEOUT)
        except OSError:
            return say(self.server.log, forward=port, verdict="unreachable")
        say(self.server.log, forward=port, verdict="forwarded")
        with upstream:
            upstream.settimeout(None)
            relay(self.request, upstream)


def serve(listen, allow, forwards=(), log=sys.stdout):
    """Start the proxy and the forwards, each on its own thread; returns the
    servers. `allow` and each forward's target are `host:port` strings;
    `forwards` pairs a port to listen on with one."""
    host, port = target(listen)
    servers = [Proxy((host, port), [target(a) for a in allow], log)]
    servers += [Forward((host, int(p)), target(to), log) for p, to in forwards]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    return servers


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--listen", required=True)
    p.add_argument("--allow", action="append", default=[])
    p.add_argument("--forward", action="append", default=[], help="port=host:port")
    args = p.parse_args()
    serve(args.listen, args.allow, [f.split("=", 1) for f in args.forward])
    threading.Event().wait()


if __name__ == "__main__":
    main()
