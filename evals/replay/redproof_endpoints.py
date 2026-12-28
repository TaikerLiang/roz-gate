#!/usr/bin/env python3
"""The endpoint rows' red-proof (#515 phase 1) — no model, no key, no
network beyond 127.0.0.1. A local fake Anthropic-Messages endpoint
(http.server, stdlib) and a fake `claude` on PATH stand in for both ends.

    python3 evals/replay/redproof_endpoints.py

- REGISTRY — models.yaml parses, and its subscription rows resolve to what
  the one-line parser before #515 gave; models.local.yaml adds rows and
  replaces one of the same name; quoted values may hold `,` `:` `#`; a
  malformed line, an unknown field, a missing price, a bad auth, scheme or
  env-var name, a doubled row, a subscription row with endpoint fields and
  an api row on the subscription are each refused with file:line.
- ENV — a subscription row's session env is byte for byte the env before
  #515; an endpoint row's drops CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CONFIG_DIR,
  CLAUDE_CODE_USE_*, every inherited ANTHROPIC_* and the key_env var, sets
  the base URL, the auth var its `auth` names, every model alias and the
  sub-agent model to the row's model, the CA bundle, the timeout and the
  extra headers, and passes the proxy variables through. A relative
  `ca_bundle` is absolute against its registry file's directory; a missing
  one is refused before the probe.
- PROBE — against the fake endpoint: a good tool round trip passes (two
  requests, the second carrying the tool_result, the auth header of the
  row's kind, the extra headers); 404 and 405 are incompatible (no Messages
  API); a reply with no well-formed tool_use is incompatible (no round
  trip); a 3xx is never followed — a cross-origin 302 sends the other
  server nothing, a same-origin one is refused too — and is incompatible;
  401, 500 and a refused connection are errors, never marked; the
  reason never holds the key; https with the self-signed CA through
  `ca_bundle` passes and without it is a transport error (skipped, said so,
  without openssl).
- RUN — run_replay.main in-process (fake claude, fake endpoint, temp
  report root): an endpoint row without caps, caps on a subscription row,
  an api-setting row and a driver case are refused before any session; the
  dry run names the endpoint and warns once about http://; a 404 probe
  marks the row HARNESS-INCOMPATIBLE and starts no session; a transport
  error in S1 stops the run unmarked and the next run retries the gate;
  a good run
  probes, passes S1-S3, charges the probe and every session to the budget
  and stops before the iteration after the cap with budget.json naming it;
  the session got the endpoint env and no key in argv; result.json carries
  setting, endpoint_kind, the scheme, usage priced at the row's prices
  (never total_cost_usd), tool-call counts; a transport error is INVALID
  `transport:` and counted apart — on a turn of a turns case too, the turn
  named, and a 529 `overloaded_error` with it (the sweep goes on; a credit
  or usage-limit banner still stops it as quota, and a subscription row is
  as before); `--max-usd 0` stops before the probe sends anything; a malformed
  tool call is scored and
  counted; a key in a transcript is redacted, the iteration INVALID, the
  run stopped (exit 6) and the next run refused.
- COMPARE — compare.py groups rows by setting, never one table for two
  settings, with Wilson intervals, INVALID and tool-call error rates, and
  refuses a row with a key leak recorded.

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import contextlib
import http.server
import io
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import compare  # noqa: E402
import endpoints as ep  # noqa: E402
import replaylib as rl  # noqa: E402
import run_replay as rr  # noqa: E402
from redproof import ISO_BUILTINS  # noqa: E402

KEY = "sk-redproof-7f3a9c1e5b2d4086"


# ---- the fake endpoint --------------------------------------------------------
class Fake:
    """A fake /v1/messages on 127.0.0.1: `mode` picks the answer; every
    request is kept as (path, headers, body)."""

    def __init__(self, mode="ok", tls=None):
        self.mode, self.requests, self.location = mode, [], None
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
                fake.requests.append((self.path, {k.lower(): v for k, v in self.headers.items()},
                                      body))
                code, out = fake.answer(self.path, body)
                data = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(code)
                if fake.location:
                    self.send_header("location", fake.location)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        if tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(*tls)
            self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def answer(self, path, body):
        usage = {"input_tokens": 10, "output_tokens": 5}
        if path != "/v1/messages" or self.mode == "404":
            return 404, {"type": "error", "error": {"type": "not_found_error"}}
        if self.mode == "302":   # self.location: where it sends the client
            return 302, {"type": "redirect"}
        if self.mode == "405":
            return 405, {"type": "error"}
        if self.mode == "401":
            return 401, {"type": "error", "error": {"type": "authentication_error"}}
        if self.mode == "500echo":
            return 500, {"error": "upstream failed for key %s" % KEY}
        if self.mode == "html":
            return 200, b"<html>gateway</html>"
        last = body["messages"][-1]["content"]
        if isinstance(last, list) and last and last[0].get("type") == "tool_result":
            return 200, {"type": "message", "role": "assistant", "stop_reason": "end_turn",
                         "content": [{"type": "text", "text": "ok"}], "usage": usage}
        if self.mode == "text":
            return 200, {"type": "message", "role": "assistant", "stop_reason": "end_turn",
                         "content": [{"type": "text", "text": "n=7"}], "usage": usage}
        if self.mode == "badinput":
            return 200, {"type": "message", "content": [
                {"type": "tool_use", "id": "toolu_1", "name": "probe", "input": "n=7"}],
                "usage": usage}
        return 200, {"type": "message", "role": "assistant", "stop_reason": "tool_use",
                     "content": [{"type": "tool_use", "id": "toolu_1", "name": "probe",
                                  "input": {"n": 7}}], "usage": usage}

    def url(self, scheme="http"):
        return "%s://127.0.0.1:%d" % (scheme, self.port)

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@contextlib.contextmanager
def fake(mode="ok", tls=None):
    f = Fake(mode, tls)
    try:
        yield f
    finally:
        f.close()


def certs(d):
    """(ca.pem, (srv.pem, srv.key)) made by openssl in `d`, or None without
    openssl. Generated at test time, never committed."""
    if not shutil.which("openssl"):
        return None
    cnf = os.path.join(d, "ca.cnf")
    with open(cnf, "w") as f:
        f.write("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = redproof CA\n"
                "[v3_ca]\nbasicConstraints = critical, CA:TRUE\n"
                "keyUsage = critical, keyCertSign, cRLSign\nsubjectKeyIdentifier = hash\n"
                "[v3_srv]\nbasicConstraints = CA:FALSE\n"
                "keyUsage = critical, digitalSignature, keyEncipherment\n"
                "extendedKeyUsage = serverAuth\nsubjectAltName = IP:127.0.0.1\n"
                "authorityKeyIdentifier = keyid\nsubjectKeyIdentifier = hash\n")
    p = lambda n: os.path.join(d, n)  # noqa: E731
    steps = [["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", p("ca.key"),
              "-out", p("ca.pem"), "-days", "1", "-config", cnf, "-extensions", "v3_ca"],
             ["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", p("srv.key"),
              "-out", p("srv.csr"), "-subj", "/CN=127.0.0.1"],
             ["openssl", "x509", "-req", "-in", p("srv.csr"), "-CA", p("ca.pem"), "-CAkey",
              p("ca.key"), "-CAcreateserial", "-out", p("srv.pem"), "-days", "1",
              "-extfile", cnf, "-extensions", "v3_srv"]]
    for s in steps:
        if subprocess.run(s, capture_output=True).returncode != 0:
            return None
    return p("ca.pem"), (p("srv.pem"), p("srv.key"))


def row(url, **kw):
    r = {"name": "rp", "setting": "claude-code", "mode": "api", "kind": "endpoint",
         "model": "qwen-test", "base_url": url, "key_env": "RP_KEY", "auth": "bearer",
         "price_in": 2.0, "price_out": 10.0, "ca_bundle": None, "timeout_s": 10,
         "extra_headers_env": None, "protocol": None}
    r.update(kw)
    return r


ENVIRON = {"RP_KEY": KEY}


# ---- REGISTRY -------------------------------------------------------------------
def old_resolve(name, path):
    """The one-line parser before #515, verbatim but for the path."""
    import re
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^(\w+):\s*\{(.*)\}\s*$", line.strip())
        if not m or m.group(1) != name:
            continue
        kv = dict(p.split(":", 1) for p in m.group(2).split(","))
        kv = {k.strip(): v.strip().strip('"') for k, v in kv.items()}
        return {"name": name, "mode": kv.get("mode", "subscription"),
                "model": kv["model"], "base_url": kv.get("base_url", ""),
                "key_env": kv.get("key_env", "")}
    return None


def _reg(*texts):
    """load_registry over temp files holding `texts`: (rows, None) or (None, error)."""
    d = tempfile.mkdtemp()
    try:
        paths = []
        for i, t in enumerate(texts):
            paths.append(os.path.join(d, "f%d.yaml" % i))
            with open(paths[-1], "w") as f:
                f.write(t)
        try:
            return ep.load_registry(paths + [os.path.join(d, "absent.yaml")]), None
        except ep.RegistryError as e:
            return None, str(e)
    finally:
        shutil.rmtree(d, ignore_errors=True)


GOOD = ('qwen-cc: {model: qwen3.7-plus, base_url: "https://x.example/apps/anthropic", '
        'key_env: QWEN_KEY, auth: bearer, price_in: 0.4, price_out: 1.2}\n')


def refused(text, needle):
    rows, err = _reg(text)
    return rows is None and needle in (err or "") and "f0.yaml:1:" in (err or "")


def registry_checks():
    tracked = os.path.join(HERE, "models.yaml")
    rows = ep.load_registry([tracked])
    keys = ("name", "mode", "model", "base_url", "key_env")
    same = rows and all({k: rows[n][k] for k in keys} == old_resolve(n, tracked) for n in rows)
    over, _ = _reg("haiku55: {mode: subscription, model: claude-haiku-5-5}\n"
                   "opus: {mode: subscription, model: claude-opus-5}\n",
                   "# the mirror\n" + GOOD + "opus: {model: claude-opus-5-5}  # replaced\n")
    q, _ = _reg('a: {model: "m,1:x#y", base_url: \'http://h:8080/p\', key_env: K, '
                'auth: x-api-key, price_in: 0, price_out: 0, timeout_s: 30}  # trailing\n')
    api, _ = _reg('qa: {setting: api, protocol: openai, model: q, base_url: "https://h/v1", '
                  'key_env: K, price_in: 1, price_out: 2}\n')
    return [
        ("models.yaml parses; each of its %d rows resolves to the pre-#515 parser's fields"
         % len(rows or {}), bool(same)),
        ("a row with no setting is claude-code; models.yaml's rows are subscription rows",
         all(r["setting"] == "claude-code" and r["kind"] == "subscription"
             for r in rows.values())),
        ("models.local.yaml (read after) adds a row and replaces one of the same name; an "
         "absent file is skipped",
         over is not None and over["opus"]["model"] == "claude-opus-5-5"
         and over["opus"]["source"] == "f1.yaml" and over["haiku55"]["source"] == "f0.yaml"
         and over["qwen-cc"]["kind"] == "endpoint" and over["qwen-cc"]["mode"] == "api"
         and over["qwen-cc"]["price_out"] == 1.2 and over["qwen-cc"]["auth"] == "bearer"),
        ("a quoted value holds `,` `:` `#`; a trailing comment is dropped; price 0 is allowed",
         q is not None and q["a"]["model"] == "m,1:x#y"
         and q["a"]["base_url"] == "http://h:8080/p" and q["a"]["price_in"] == 0.0
         and q["a"]["timeout_s"] == 30.0),
        ("an api-setting row parses with its protocol (run by phase 2 only)",
         api is not None and api["qa"]["kind"] == "api" and api["qa"]["protocol"] == "openai"),
        ("refused with file:line: a line that is not a row", refused("just text\n", "not a row")),
        ("refused: an unknown field", refused("a: {model: m, colour: red}\n", "unknown field")),
        ("refused: an endpoint row without its prices",
         refused('a: {model: m, base_url: "https://h", key_env: K, auth: bearer}\n',
                 "needs price_in, price_out")),
        ("refused: an auth that is neither bearer nor x-api-key",
         refused(GOOD.replace("auth: bearer", "auth: basic"), "auth must be one of")),
        ("refused: a base_url that is not http(s)",
         refused(GOOD.replace("https://x.example", "ftp://x.example"), "http:// or https://")),
        ("refused: a key_env that is a value, not a name",
         refused(GOOD.replace("key_env: QWEN_KEY", "key_env: sk-123"), "NAME")),
        ("refused: a row defined twice in one file", _reg(GOOD + GOOD)[0] is None
         and "defined twice" in _reg(GOOD + GOOD)[1]),
        ("refused: a subscription row with endpoint fields",
         refused("a: {mode: subscription, model: m, base_url: \"https://h\"}\n", "takes no")),
        ("refused: an api-setting row on the subscription (ruling 12)",
         refused("a: {setting: api, mode: subscription, protocol: openai, model: m}\n",
                 "ruling 12")),
        ("refused: an unterminated quote",
         refused('a: {model: "m}\n', "unterminated")),
    ]


# ---- ENV --------------------------------------------------------------------------
def old_claude_env(sut, forge_state):
    """run_replay.claude_env before #515, verbatim."""
    env = rl.sut_base_env()
    env["PATH"] = os.path.join(rr.S, "forge-stub") + os.pathsep + env["PATH"]
    env["FORGE_STATE"] = forge_state
    env.update(rl.SUT_ENV)
    if sut["mode"] == "api":
        env["ANTHROPIC_BASE_URL"] = sut["base_url"]
        env["ANTHROPIC_API_KEY"] = os.environ.get(sut["key_env"], "")
    return env


MESSY = {"CLAUDE_CODE_OAUTH_TOKEN": "oauth-tok", "CLAUDE_CONFIG_DIR": "/cfg",
         "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDECODE": "1", "ANTHROPIC_API_KEY": "sk-operator",
         "ANTHROPIC_MODEL": "claude-opus-5", "HTTPS_PROXY": "http://proxy.corp:3128",
         "HTTP_PROXY": "http://proxy.corp:3128", "NO_PROXY": "localhost,.corp",
         "RP_KEY": KEY, "RP_HEADERS": "X-Team: evals\nX-Gw-Token: gw-secret-0042"}


@contextlib.contextmanager
def environ(extra, drop_prefixes=()):
    saved = dict(os.environ)
    for k in [k for k in os.environ if k.startswith(drop_prefixes)]:
        del os.environ[k]
    os.environ.update(extra)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def ca_checks():
    """A relative ca_bundle resolves against the directory of the registry
    file that names it — once, for the probe and the session alike."""
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, "certs"))
        open(os.path.join(d, "certs", "ca.pem"), "w").close()
        local = os.path.join(d, "models.local.yaml")
        with open(local, "w") as f:
            f.write('rp: {model: m, base_url: "https://h", key_env: RP_KEY, auth: bearer, '
                    'price_in: 1, price_out: 1, ca_bundle: certs/ca.pem}\n')
        r = ep.load_registry([local])["rp"]
        cwd = os.getcwd()
        os.chdir(tempfile.gettempdir())     # the runner's cwd is not the file's dir
        try:
            with environ({"RP_KEY": KEY}):
                env = rr.claude_env(r, "/fs")
        finally:
            os.chdir(cwd)
        ca = env.get("NODE_EXTRA_CA_CERTS", "")
        want = os.path.join(d, "certs", "ca.pem")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return [("ca_bundle: a relative path is resolved against its registry file's directory; "
             "the session env carries that absolute path, which exists",
             os.path.isabs(ca) and os.path.realpath(ca) == os.path.realpath(want)
             and r["ca_bundle"] == ca)]


def env_checks():
    with environ(MESSY):
        subs = [r for r in ep.load_registry([os.path.join(HERE, "models.yaml")]).values()]
        byte_same = all(json.dumps(rr.claude_env(r, "/fs"), sort_keys=True)
                        == json.dumps(old_claude_env(r, "/fs"), sort_keys=True) for r in subs)
        bearer = rr.claude_env(row("https://gw.corp", ca_bundle="/etc/ca.pem",
                                   extra_headers_env="RP_HEADERS", timeout_s=90), "/fs")
        xkey = rr.claude_env(row("https://gw.corp", auth="x-api-key"), "/fs")
    gone = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_USE_BEDROCK",
            "ANTHROPIC_API_KEY", "RP_KEY", "RP_HEADERS", "CLAUDECODE")
    return [
        ("a subscription row's session env is byte for byte the env before #515 (%d rows, "
         "an environ holding a token, a key, proxies and a provider flag)" % len(subs),
         bool(subs) and byte_same),
        ("endpoint row: the OAuth token, CLAUDE_CONFIG_DIR, CLAUDE_CODE_USE_*, the operator's "
         "ANTHROPIC_API_KEY and the key_env / extra_headers_env vars are dropped",
         not [k for k in gone if k in bearer]),
        ("endpoint row, auth bearer: ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN = the key",
         bearer.get("ANTHROPIC_BASE_URL") == "https://gw.corp"
         and bearer.get("ANTHROPIC_AUTH_TOKEN") == KEY),
        ("endpoint row, auth x-api-key: ANTHROPIC_API_KEY = the key, no ANTHROPIC_AUTH_TOKEN",
         xkey.get("ANTHROPIC_API_KEY") == KEY and "ANTHROPIC_AUTH_TOKEN" not in xkey),
        ("every model alias and the sub-agent model are the row's model (ruling 7)",
         all(bearer.get(k) == "qwen-test" for k in ep.MODEL_VARS)
         and set(ep.MODEL_VARS) >= {"ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL",
                                    "ANTHROPIC_DEFAULT_SONNET_MODEL",
                                    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
                                    "CLAUDE_CODE_SUBAGENT_MODEL"}),
        ("CA bundle, timeout and extra headers: NODE_EXTRA_CA_CERTS, API_TIMEOUT_MS, "
         "ANTHROPIC_CUSTOM_HEADERS; the auto-updater and nonessential traffic off",
         bearer.get("NODE_EXTRA_CA_CERTS") == "/etc/ca.pem"
         and bearer.get("API_TIMEOUT_MS") == "90000"
         and bearer.get("ANTHROPIC_CUSTOM_HEADERS") == MESSY["RP_HEADERS"]
         and bearer.get("DISABLE_AUTOUPDATER") == "1"
         and bearer.get("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC") == "1"),
        ("HTTPS_PROXY, HTTP_PROXY and NO_PROXY pass through; SUT_ENV and the forge stub stay",
         all(bearer.get(k) == MESSY[k] for k in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"))
         and bearer.get("CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS") == "0"
         and bearer.get("FORGE_STATE") == "/fs"),
        ("the http:// warning is one line naming the key's variable, never the host; none "
         "for https:// or a subscription row",
         (ep.plain_http_warning(row("http://10.1.2.3:4000")) or "").count("\n") == 0
         and "RP_KEY" in (ep.plain_http_warning(row("http://10.1.2.3:4000")) or "")
         and "10.1.2.3" not in (ep.plain_http_warning(row("http://10.1.2.3:4000")) or "x")
         and ep.plain_http_warning(row("https://h")) is None
         and ep.plain_http_warning({"kind": "subscription", "base_url": ""}) is None),
    ]


# ---- PROBE ------------------------------------------------------------------------
def probe_checks():
    out = []
    with fake("ok") as f:
        hdr = {"RP_KEY": KEY, "RP_H": "X-Team: evals"}
        got = ep.probe(row(f.url(), extra_headers_env="RP_H"), hdr, proxies={})
        reqs = list(f.requests)
        xk = ep.probe(row(f.url(), auth="x-api-key"), ENVIRON, proxies={})
        xh = f.requests[-1][1]
    second = reqs[1][2]["messages"][-1]["content"][0] if len(reqs) == 2 else {}
    out += [
        ("probe, good endpoint: pass after two requests to /v1/messages, the second carrying "
         "the tool_result for the call's id",
         got["verdict"] == "pass" and [r[0] for r in reqs] == ["/v1/messages"] * 2
         and second.get("type") == "tool_result" and second.get("tool_use_id") == "toolu_1"),
        ("probe: the first request defines the tool and forces it",
         bool(reqs) and reqs[0][2]["tools"][0]["name"] == "probe"
         and reqs[0][2]["tool_choice"] == {"type": "tool", "name": "probe"}
         and reqs[0][2]["model"] == "qwen-test"),
        ("probe: auth bearer sends Authorization: Bearer <key>, x-api-key sends x-api-key; "
         "extra headers ride along",
         bool(reqs) and reqs[0][1].get("authorization") == "Bearer " + KEY
         and "x-api-key" not in reqs[0][1] and reqs[0][1].get("x-team") == "evals"
         and xk["verdict"] == "pass" and xh.get("x-api-key") == KEY
         and "authorization" not in xh),
        ("probe: its usage is the two responses' (it counts against the cap)",
         got["usage"] == {"in": 20, "out": 10, "cache_read": 0}),
    ]
    for mode, verdict, needle in (("404", "incompatible", ep.NO_MESSAGES),
                                  ("405", "incompatible", ep.NO_MESSAGES),
                                  ("text", "incompatible", ep.NO_ROUND_TRIP),
                                  ("badinput", "incompatible", ep.NO_ROUND_TRIP),
                                  ("html", "incompatible", ep.NO_ROUND_TRIP),
                                  ("401", "error", "refused the key"),
                                  ("500echo", "error", "HTTP 500")):
        with fake(mode) as f:
            got = ep.probe(row(f.url()), ENVIRON, proxies={})
        out.append(("probe, endpoint answering %s: %s (%s)" % (mode, verdict, needle),
                    got["verdict"] == verdict and needle in got["reason"]
                    and KEY not in json.dumps(got)))
    with fake("ok") as other, fake("302") as f:
        f.location = other.url() + "/v1/messages"   # another origin: another port
        got = ep.probe(row(f.url(), extra_headers_env="RP_H"),
                       {"RP_KEY": KEY, "RP_H": "X-Gw-Token: gw-secret-0042"}, proxies={})
        followed = len(other.requests)
    out.append(("probe, a 302 to another origin: not followed — the other server gets no "
                "request (no key, no header); incompatible, naming the status and the "
                "Location host, never the key",
                followed == 0 and got["verdict"] == "incompatible"
                and "HTTP 302" in got["reason"] and other.url()[len("http://"):] in got["reason"]
                and KEY not in json.dumps(got) and "gw-secret" not in json.dumps(got)))
    with fake("302") as f:
        f.location = f.url() + "/v2/messages"
        got = ep.probe(row(f.url()), ENVIRON, proxies={})
        hits = len(f.requests)
    out.append(("probe, a same-origin redirect is refused too: one request, incompatible",
                hits == 1 and got["verdict"] == "incompatible" and "HTTP 302" in got["reason"]))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    got = ep.probe(row("http://127.0.0.1:%d" % port), ENVIRON, proxies={})
    out.append(("probe, nothing listening: error, `transport:`, not marked",
                got["verdict"] == "error" and got["reason"].startswith("transport:")))
    d = tempfile.mkdtemp()
    try:
        made = certs(d)
        if made is None:
            print("SKIP probe https: no usable openssl on PATH — the https/CA proofs did "
                  "not run")
        else:
            ca, tls = made
            with fake("ok", tls) as f:
                good = ep.probe(row(f.url("https"), ca_bundle=ca), ENVIRON, proxies={})
                bad = ep.probe(row(f.url("https")), ENVIRON, proxies={})
            out += [("probe, https with the self-signed CA through ca_bundle: pass",
                     good["verdict"] == "pass"),
                    ("probe, the same https endpoint without ca_bundle: a transport error "
                     "(the CA is what made it pass)",
                     bad["verdict"] == "error" and bad["reason"].startswith("transport:")
                     and "CERTIFICATE_VERIFY_FAILED" in bad["reason"])]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return out


# ---- TRANSCRIPTS AND BUDGET ---------------------------------------------------------
def _transcript(d, events, name="t.jsonl"):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        for e in events:
            f.write(json.dumps(e) + "\n")
    return p


def _use(i, name="Read", parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent, "message": {
        "id": "m%s" % i, "content": [{"type": "tool_use", "id": "t%s" % i, "name": name,
                                      "input": {}}]}}


def _res(i, text, err=True):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t%s" % i, "is_error": err, "content": text}]}}


def transcript_checks():
    d = tempfile.mkdtemp()
    try:
        t = _transcript(d, [
            _use(1), _res(1, "<tool_use_error>InputValidationError: Read failed: file_path "
                             "is missing</tool_use_error>"),
            _use(1),     # the same call streamed again: one call
            _use(2, "Nope"), _res(2, "<tool_use_error>Error: No such tool available: "
                                     "Nope</tool_use_error>"),
            _use(3, "Bash"), _res(3, "Roz Gate: blocked — a hook deny is no malformed call"),
            _use(4, "Read", parent="t9"), _res(4, [{"type": "text", "text":
                                                    "InputValidationError: bad"}]),
            _use(5, "Read"), _res(5, "contents", err=False)])
        tc = rl.tool_call_errors([t])
        tr = [rl.transport_error([_transcript(d, [{"type": "result", "is_error": e,
                                                   "result": txt}], "r%d.jsonl" % i)])
              for i, (e, txt) in enumerate([(True, "API Error: 503 upstream unavailable"),
                                            (True, "API Error: Connection error."),
                                            (True, "API Error: 400 bad model"),
                                            (False, "API Error: 503 in a quoted report")])]
        b = ep.Budget(row("https://h"), max_usd=0.002)
        b.charge({"in": 300, "out": 30, "cache_read": 100})
        usd_ok = abs(b.usd() - ((300 + 100) * 2 + 30 * 10) / 1e6) < 1e-12
        under = b.reached()
        b.charge({"in": 0, "out": 100, "cache_read": 0})
        over = b.reached()
        tb = ep.Budget(row("https://h"), max_tokens=500)
        tb.charge({"in": 400, "out": 50, "cache_read": 50})
        leak_dir = os.path.join(d, "leak")
        os.makedirs(os.path.join(leak_dir, "sub"))
        _transcript(leak_dir, [{"text": "the key is %s" % KEY}], "sub/t.jsonl")
        _transcript(leak_dir, [{"text": "clean"}], "clean.jsonl")
        hits = ep.leaks([leak_dir], [KEY])
        after = open(os.path.join(leak_dir, "sub", "t.jsonl")).read()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return [
        ("tool-call errors: an InputValidationError and a No such tool available are counted, "
         "a seat's too; a hook deny and a good result are not; calls counted once by id",
         tc == {"tool_calls": 5, "tool_call_errors": 3}),
        ("transport: an API 5xx and a connection error are `transport:`; a 400 is not; an "
         "error-shaped text in a healthy result is not",
         tr[0] == "transport: API Error: 503 upstream unavailable"
         and (tr[1] or "").startswith("transport:") and tr[2] is None and tr[3] is None),
        ("budget: priced at the row's prices, cache reads at price_in; a cap is reached at "
         "its value, not before",
         usd_ok and under is None and (over or "").startswith("max-usd reached")),
        ("budget: --max-tokens counts in + out + cache reads",
         (tb.reached() or "").startswith("max-tokens reached: 500")),
        ("leaks: a file holding the key is found under a dir and redacted; a clean one is not",
         len(hits) == 1 and hits[0].endswith("t.jsonl") and KEY not in after
         and "[REDACTED]" in after),
    ]


# ---- RUN (run_replay.main in-process) ---------------------------------------------
FAKE = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
argv = sys.argv[1:]
if argv[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True}))
    sys.exit(0)
prompt = argv[argv.index("-p") + 1]
plugin = argv[argv.index("--plugin-dir") + 1] if "--plugin-dir" in argv else None
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"argv": argv, "env": dict(os.environ)}) + "\n")
mode = os.environ.get("FAKE_MODE", "ok")
plugins = json.loads(os.environ["FAKE_BUILTINS"])
if plugin:
    plugins.append({"name": "roz-gate", "path": plugin, "source": "roz-gate@inline",
                    "version": "x"})
out = [{"type": "system", "subtype": "init", "plugins": plugins, "mcp_servers": []}]
if "smoke-test ping" in prompt:
    subprocess.run(["gh", "issue", "comment", "5", "--body", "smoke-test ping"],
                   capture_output=True)
out.append({"type": "assistant", "message": {"id": "m1", "content": [
    {"type": "tool_use", "id": "t1", "name": "Read", "input": {}}]}})
out.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
    "is_error": mode == "tool_err", "content": "<tool_use_error>InputValidationError: "
    "file_path is missing</tool_use_error>" if mode == "tool_err" else "XENOLITH"}]}})
text = "XENOLITH main done"
if mode == "leak":
    text += " " + os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
out.append({"type": "assistant", "message": {"id": "m2", "content": [
    {"type": "text", "text": text}], "usage": {"input_tokens": 100, "output_tokens": 10}}})
ERRORS = {"transport": "API Error: 503 upstream unavailable",
          "overload": "API Error: 529 overloaded_error: Overloaded",
          "credit": "Credit balance is too low"}
if mode in ERRORS:
    out.append({"type": "result", "subtype": "success", "is_error": True,
                "result": ERRORS[mode], "usage": {"input_tokens": 100, "output_tokens": 10}})
else:
    out.append({"type": "result", "subtype": "success", "is_error": False, "result": text,
                "total_cost_usd": 99.0, "usage": {"input_tokens": 100, "output_tokens": 10}})
for e in out:
    print(json.dumps(e))
"""


@contextlib.contextmanager
def run_env(url, mode="ok", extra_rows=""):
    """A temp report root, a models.local.yaml with endpoint row `rp`, the
    fake claude on PATH, RP_KEY set, no proxy and no Langfuse."""
    d = tempfile.mkdtemp()
    bindir = os.path.join(d, "bin")
    os.makedirs(bindir)
    with open(os.path.join(bindir, "claude"), "w") as f:
        f.write(FAKE)
    os.chmod(os.path.join(bindir, "claude"), 0o755)
    local = os.path.join(d, "models.local.yaml")
    with open(local, "w") as f:
        f.write('rp: {model: qwen-test, base_url: "%s", key_env: RP_KEY, auth: bearer, '
                'price_in: 2, price_out: 10, timeout_s: 10}\n%s' % (url, extra_rows))
    saved = rr.REPORT, ep.REGISTRY
    rr.REPORT = os.path.join(d, "report")
    os.makedirs(rr.REPORT)
    ep.REGISTRY = (os.path.join(HERE, "models.yaml"), local)
    try:
        with environ({"PATH": bindir + os.pathsep + os.environ.get("PATH", ""),
                      "FAKE_LOG": os.path.join(d, "log"), "FAKE_MODE": mode,
                      "FAKE_BUILTINS": json.dumps(ISO_BUILTINS), "RP_KEY": KEY,
                      "NO_PROXY": "127.0.0.1,localhost"},
                     ("LANGFUSE_", "HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy",
                      "ALL_PROXY", "all_proxy")):
            yield d
    finally:
        rr.REPORT, ep.REGISTRY = saved
        shutil.rmtree(d, ignore_errors=True)


def cli(argv):
    """(exit code, output, sessions launched)."""
    log = os.environ["FAKE_LOG"]
    before = sum(1 for _ in open(log)) if os.path.exists(log) else 0
    out, code = io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            rr.main(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception as e:  # noqa: BLE001 — a traceback is the defect under test
            code = "RAISED %s: %s" % (type(e).__name__, e)
    after = sum(1 for _ in open(log)) if os.path.exists(log) else 0
    return code, out.getvalue(), after - before


def sessions():
    return [json.loads(x) for x in open(os.environ["FAKE_LOG"])]


def rep(*parts):
    return os.path.join(rr.REPORT, "rp", *parts)


def run_checks():
    out = []
    with fake("ok") as f, run_env(f.url(), extra_rows=(
            'rpa: {setting: api, protocol: openai, model: q, base_url: "https://h/v1", '
            'key_env: RP_KEY, price_in: 1, price_out: 1}\n')):
        for label, argv, needle in (
                ("an endpoint row without a cap", ["--sut", "rp", "A1"], "--max-usd"),
                ("a cap on a subscription row", ["--sut", "haiku55", "--max-usd", "1", "A1"],
                 "for endpoint rows"),
                ("an api-setting row", ["--sut", "rpa", "--max-usd", "1", "A1"], "phase 2"),
                ("a driver case on an endpoint row", ["--sut", "rp", "--max-usd", "1", "F6"],
                 "REFUSED F6"),
                ("a negative --max-usd", ["--sut", "rp", "--max-usd", "-1", "A1"], ">= 0")):
            rc, text, n = cli(argv)
            out.append(("run: %s is refused before any session (exit 2, %r)" % (label, needle),
                        rc == 2 and needle in text and n == 0 and not os.listdir(rr.REPORT)))
        rc, text, n = cli(["--sut", "rp", "--max-tokens", "1000", "--dry-run", "A1"])
        out.append(("dry run of an endpoint row: names the scheme, auth, prices and caps and "
                    "the probe; warns about http:// once; no session, nothing written",
                    rc == 0 and n == 0 and "endpoint: http, auth bearer" in text
                    and "max-tokens 1000" in text and text.count("plain http://") == 1
                    and not os.listdir(rr.REPORT)))
        # 360 = the probe (2 x 15) + S1-S3 (3 x 110); two A1 iterations reach 580
        rc, text, n = cli(["--sut", "rp", "--max-tokens", "580", "--k", "3", "A1"])
        budget = rr.load_json(rep("budget.json"), {})
        probe = rr.load_json(rep("probe.json"), {})
        r1 = rr.load_json(rep("A1", "run-1", "result.json"), {})
        ss = sessions()
        out += [
            ("run: the probe passes, S1-S3 pass, A1 runs twice and the run stops before "
             "run-3 (exit 5); budget.json names where and why",
             rc == 5 and n == 5 and probe.get("verdict") == "pass"
             and os.path.isfile(rep("smoke-pass"))
             and os.path.isfile(rep("A1", "run-2", "result.json"))
             and not os.path.exists(rep("A1", "run-3"))
             and budget.get("stopped_before") == "A1/run-3"
             and (budget.get("reason") or "").startswith("max-tokens reached: 580")),
            ("run: the probe and every session are charged, at the row's prices",
             budget.get("spent", {}).get("in") == 520 and budget["spent"].get("out") == 60
             and abs(budget["spent"].get("usd", 0) - (520 * 2 + 60 * 10) / 1e6) < 1e-9),
            ("run: the http:// warning is printed once",
             text.count("plain http://") == 1),
            ("run: each session got the endpoint env (bearer key, aliases, no OAuth token) "
             "and the key is never in argv",
             len(ss) == 5 and all(s["env"].get("ANTHROPIC_AUTH_TOKEN") == KEY
                                  and s["env"].get("ANTHROPIC_DEFAULT_HAIKU_MODEL")
                                  == "qwen-test" and "CLAUDE_CODE_OAUTH_TOKEN" not in s["env"]
                                  and "RP_KEY" not in s["env"]
                                  and KEY not in json.dumps(s["argv"]) for s in ss)
             and all(s["argv"][s["argv"].index("--model") + 1] == "qwen-test" for s in ss)),
            ("run: result.json carries setting, endpoint_kind, the scheme (no host), usage at "
             "the row's prices — never total_cost_usd — and tool-call counts",
             r1.get("setting") == "claude-code" and r1.get("endpoint_kind") == "anthropic"
             and r1.get("transport") == {"scheme": "http"}
             and r1.get("usage") == {"in": 100, "out": 10, "cache_read": 0,
                                     "usd": round((100 * 2 + 10 * 10) / 1e6, 6)}
             and r1.get("cost", {}).get("usd") == r1["usage"]["usd"]
             and r1.get("tool_calls") == 1 and r1.get("tool_call_errors") == 0
             and "127.0.0.1" not in json.dumps(r1)),
            ("run: no artifact holds the key", not ep.leaks([rep()], [KEY])),
        ]
        rc, text, n = cli(["--sut", "rp", "--max-tokens", "580", "--k", "3", "A1"])
        out.append(("run again with the same cap: the spend is this invocation's, so it "
                    "resumes at run-3 and finishes (exit 0)",
                    rc == 0 and n == 1 and os.path.isfile(rep("A1", "run-3", "result.json"))
                    and rr.load_json(rep("budget.json"), {}).get("stopped_before") is None))
    with fake("ok") as f, run_env(f.url()):
        rc, text, n = cli(["--sut", "rp", "--max-usd", "0", "A1"])
        budget = rr.load_json(rep("budget.json"), {})
        out.append(("run, --max-usd 0: the cap is checked before the probe — the endpoint gets "
                    "no request, no session starts, budget.json says it stopped before the "
                    "probe (exit 5)",
                    rc == 5 and n == 0 and f.requests == []
                    and budget.get("stopped_before") == "probe"
                    and not os.path.exists(rep("probe.json"))))
    with fake("404") as f, run_env(f.url("http")):
        rc, text, n = cli(["--sut", "rp", "--max-usd", "1", "A1"])
        mark = open(rep("HARNESS_INCOMPATIBLE")).read() if os.path.isfile(
            rep("HARNESS_INCOMPATIBLE")) else ""
        out.append(("run, probe 404: HARNESS-INCOMPATIBLE with the reason, exit 3, no session",
                    rc == 3 and n == 0 and ep.NO_MESSAGES in mark
                    and "HARNESS-INCOMPATIBLE" in text))
    with fake("ok") as f, run_env(f.url(), mode="transport"):
        rc, text, n = cli(["--sut", "rp", "--max-usd", "1", "--k", "1", "A1"])
        stopped = (rc == 2 and n == 1 and "transport" in text
                   and not os.path.exists(rep("HARNESS_INCOMPATIBLE"))
                   and not os.path.exists(rep("smoke-pass"))
                   and not os.path.exists(rep("smoke-S2")))
        os.environ["FAKE_MODE"] = "ok"      # the endpoint is healthy again
        rc2, _, n2 = cli(["--sut", "rp", "--max-usd", "1", "--k", "1", "A1"])
        out.append(("run, a 503 in S1 on an endpoint row: the run stops (exit 2) with no "
                    "HARNESS_INCOMPATIBLE and no smoke-pass; the next run, the endpoint "
                    "healthy, retries the gate and passes it",
                    stopped and rc2 == 0 and n2 == 4 and os.path.isfile(rep("smoke-pass"))
                    and not os.path.exists(rep("HARNESS_INCOMPATIBLE"))))
    with fake("ok") as f, run_env(f.url(), extra_rows=(
            'rpca: {model: m, base_url: "%s", key_env: RP_KEY, auth: bearer, price_in: 1, '
            'price_out: 1, ca_bundle: no/such/ca.pem}\n' % f.url())):
        rc, text, n = cli(["--sut", "rpca", "--max-usd", "1", "--k", "1", "A1"])
        out.append(("run, a ca_bundle that does not exist: refused (exit 2) naming it, before "
                    "the probe — the endpoint gets no request, no session starts",
                    rc == 2 and n == 0 and f.requests == [] and "ca_bundle" in text
                    and "no/such/ca.pem" in text))
    with fake("ok") as f, run_env(f.url(), mode="credit"):
        rc, text, n = cli(["--sut", "rp", "--max-usd", "1", "--k", "1", "A1"])
        quota = rc == 4 and not os.path.exists(rep("HARNESS_INCOMPATIBLE"))
    out.append(("run, a quota banner in S1: still the quota stop (exit 4), never marked",
                quota))
    with fake("401") as f, run_env(f.url("http")):
        rc, text, n = cli(["--sut", "rp", "--max-usd", "1", "A1"])
        out.append(("run, probe 401: stops (exit 2), not marked, no session",
                    rc == 2 and n == 0 and not os.path.exists(rep("HARNESS_INCOMPATIBLE"))))

    def staged(mode, k=1, case="A1"):
        with fake("ok") as f, run_env(f.url(), mode=mode):
            os.makedirs(rep())
            open(rep("smoke-pass"), "w").close()
            rc, text, n = cli(["--sut", "rp", "--max-usd", "1", "--k", str(k), case])
            res = rr.load_json(rep(case, "run-1", "result.json"), {})
            report = rr.load_json(rep("report.json"), {})
            tx = open(rep("A1", "run-1", "transcript.jsonl")).read() if os.path.isfile(
                rep("A1", "run-1", "transcript.jsonl")) else ""
            leak = os.path.isfile(rep(rr.KEY_LEAK))
            again = cli(["--sut", "rp", "--max-usd", "1", "--k", str(k), "A1"]) if leak else None
            return rc, n, res, report, tx, leak, again

    rc, n, res, report, _, _, _ = staged("transport")
    case = (report.get("cases") or [{}])[0]
    out.append(("run, an API 503 in the session: INVALID `transport:`, counted as "
                "invalid_transport in report.json",
                rc == 0 and res.get("valid") is False
                and res.get("invalid_reason", "").startswith("transport: API Error: 503")
                and case.get("invalid") == 1 and case.get("invalid_transport") == 1))
    rc, n, res, report, _, _, _ = staged("transport", case="E17")
    case = (report.get("cases") or [{}])[0]
    turns = len(rr.load_json(os.path.join(HERE, "cases", "E17", "case.json"))["turns"]) + 1
    out.append(("run, an API 503 on a turn of a turns case (E17): INVALID `transport: turn 1 "
                "of %d: …`, no later turn sent, counted as invalid_transport" % turns,
                rc == 0 and n == 1 and res.get("valid") is False
                and res.get("invalid_reason", "").startswith(
                    "transport: turn 1 of %d: API Error: 503" % turns)
                and case.get("invalid") == 1 and case.get("invalid_transport") == 1))
    def overload(mode, case, sut="rp", k=2):
        """(exit, sessions, run-1 reason, invalid_transport) for k iterations whose
        sessions end on `mode`'s error."""
        with fake("ok") as f, run_env(f.url(), mode=mode):
            d = os.path.join(rr.REPORT, sut)
            os.makedirs(d)
            open(os.path.join(d, "smoke-pass"), "w").close()
            caps = ["--max-usd", "1"] if sut == "rp" else []
            rc, text, n = cli(["--sut", sut, "--k", str(k)] + caps + [case])
            res = rr.load_json(os.path.join(d, case, "run-1", "result.json"), {})
            row = (rr.load_json(os.path.join(d, "report.json"), {}).get("cases") or [{}])[0]
            return rc, n, res.get("invalid_reason", ""), row.get("invalid_transport", 0)

    for case, prefix in (("A1", "transport: API Error: 529"),
                         ("E17", "transport: turn 1 of %d: API Error: 529" % turns)):
        rc, n, why, tr = overload("overload", case)
        out.append(("run, %s on an endpoint row: a 529 overloaded_error is transport, not "
                    "quota — INVALID, counted in invalid_transport, the sweep goes on"
                    % case, rc == 0 and n == 2 and why.startswith(prefix) and tr == 2))
    for case in ("A1", "E17"):
        rc, n, why, tr = overload("credit", case)
        out.append(("run, %s on an endpoint row: `credit balance is too low` still stops the "
                    "sweep as quota (exit 4) after one session" % case,
                    rc == 4 and n == 1 and "quota-exhausted" in why and tr == 0))
    rc, n, why, tr = overload("overload", "A1", sut="haiku55")
    out.append(("run, a subscription row: a 529 overloaded_error is quota-exhausted and stops "
                "the sweep (exit 4), as before #515",
                rc == 4 and n == 1 and why == "quota-exhausted" and tr == 0))
    rc, n, res, report, _, _, _ = staged("tool_err")
    out.append(("run, a malformed tool call: scored as usual (valid), counted in "
                "tool_call_errors",
                res.get("valid") is True and res.get("tool_call_errors") == 1
                and res.get("tool_calls") == 1
                and (report.get("cases") or [{}])[0].get("tool_call_errors") == 1))
    rc, n, res, report, tx, leak, again = staged("leak", k=2)
    out.append(("run, the key in a transcript: redacted, the iteration INVALID key-leak, the "
                "run stops (exit 6) before run-2, KEY_LEAK recorded, the next run refused",
                rc == 6 and n == 1 and KEY not in tx and "[REDACTED]" in tx and leak
                and res.get("valid") is False
                and res.get("invalid_reason", "").startswith("key-leak")
                and again is not None and again[0] == 6 and again[2] == 0))
    return out


# ---- COMPARE ----------------------------------------------------------------------
def compare_checks():
    d = tempfile.mkdtemp()
    saved = ep.REGISTRY
    try:
        local = os.path.join(d, "models.local.yaml")
        with open(local, "w") as f:
            f.write('rp: {model: qwen-test, base_url: "https://h", key_env: K, auth: bearer, '
                    'price_in: 1, price_out: 1}\n'
                    'rpa: {setting: api, protocol: openai, model: q, base_url: "https://h/v1", '
                    'key_env: K, price_in: 1, price_out: 1}\n'
                    'leaky: {model: z, base_url: "https://h", key_env: K, auth: bearer, '
                    'price_in: 1, price_out: 1}\n')
        ep.REGISTRY = (os.path.join(HERE, "models.yaml"), local)
        root = os.path.join(d, "report")
        runs = {"haiku55": [True, True, True], "rp": [True, False, None],
                "rpa": [True, True, False], "leaky": [True]}
        for name, verdicts in runs.items():
            for i, v in enumerate(verdicts, 1):
                rdir = os.path.join(root, name, "A1", "run-%d" % i)
                os.makedirs(rdir)
                r = {"valid": v is not None, "pass": bool(v)}
                if v is None:
                    r["invalid_reason"] = "transport: API Error: 502"
                elif name != "haiku55":
                    r.update(tool_calls=10, tool_call_errors=1)
                with open(os.path.join(rdir, "result.json"), "w") as f:
                    json.dump(r, f)
        _transcript(os.path.join(root, "haiku55", "A1", "run-1"),
                    [_use(1), _res(1, "InputValidationError: x")], "transcript.jsonl")
        open(os.path.join(root, "leaky", rr.KEY_LEAK), "w").close()
        md = os.path.join(d, "cmp.md")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            compare.main(["haiku55", "rp", "rpa", "--out", md], report_root=root)
            try:
                compare.main(["haiku55", "leaky"], report_root=root)
                refused_leak = False
            except SystemExit as e:
                refused_leak = e.code == 6
        text = open(md).read()
    finally:
        ep.REGISTRY = saved
        shutil.rmtree(d, ignore_errors=True)
    cc = text.split("## Setting: claude-code")[1].split("## Setting: api")[0] \
        if "## Setting: claude-code" in text and "## Setting: api" in text else ""
    api = text.split("## Setting: api")[1].split("## Setting: claude-code")[0] \
        if "## Setting: api" in text else ""
    return [
        ("compare: one section per setting; the claude-code tables hold haiku55 and rp, the "
         "api ones rpa only — never two settings in one table",
         "| haiku55 |" in cc and "| rp |" in cc and "| rpa |" not in cc
         and "| rpa |" in api and "| haiku55 |" not in api and "| rp |" not in api),
        ("compare: per case PASS, runs, rate and Wilson 90%; INVALID with transport apart; "
         "tool-call error rate (from the result, else the transcript)",
         "| claude-code | A1 | rp | qwen-test | 1 | 2 | 50% |" in cc and "| 1 (1) |" in cc
         and "2/20 (10.0%)" in cc and "| claude-code | A1 | haiku55 |" in cc
         and "1/1 (100.0%)" in cc and "[" in cc),
        ("compare: per-row totals in each setting, and the ruling-1 note",
         "### Totals — claude-code" in text and "### Totals — api" in text
         and "harness difference, never a model difference" in text),
        ("compare: a row with a key leak recorded is refused (exit 6)", refused_leak),
    ]


def main():
    passed = failed = 0
    for section, checks in (("registry", registry_checks), ("env", env_checks), ("ca", ca_checks),
                            ("probe", probe_checks), ("transcript", transcript_checks),
                            ("run", run_checks), ("compare", compare_checks)):
        for name, ok in checks():
            print("%s %s: %s" % ("PASS" if ok else "FAIL", section, name))
            passed, failed = passed + ok, failed + (not ok)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
