"""Endpoint rows for the replay tier (#515 phase 1): the registry, the SUT
session's environment, the smoke gate's `/v1/messages` probe, the budget
caps and the key-leak check. Model-free; stdlib only.

Registry. `models.yaml` is the tracked registry; `models.local.yaml` beside
it (gitignored) is read after it, and a row there replaces the tracked row
of the same name — a private mirror adds its rows without editing a tracked
file (ruling 4). One row per line, a flow mapping:

    name: {key: value, key: "value", ...}   # a comment

Values are bare (up to the next `,` or `}`), "double-quoted" or
'single-quoted'. A line that is not blank, a comment or a row is an error
naming the file and line, and so is an unknown field or a bad value.

Row kinds:
- subscription (`mode: subscription`, the default with no `base_url`):
  `claude -p` on the operator's OAuth token, exactly as before #515.
- endpoint (`setting: claude-code`, `mode: api`, the default with a
  `base_url`): `claude -p` against an Anthropic-Messages endpoint. Needs
  `base_url`, `key_env`, `auth` (bearer | x-api-key), `price_in`,
  `price_out` (USD per million tokens, 0 allowed); optional `ca_bundle`
  (`~` expanded; a relative path is taken from the directory of the
  registry file that names it), `timeout_s`, `extra_headers_env`.
- api (`setting: api`): parsed and checked here, run by phase 2's harness
  only — the runner refuses one.

The registry holds env-var NAMES, never values. Key values are read from
the runner's environment only, never from a file.
"""

import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = (os.path.join(HERE, "models.yaml"), os.path.join(HERE, "models.local.yaml"))

SETTINGS = ("claude-code", "api")
MODES = ("subscription", "api")
AUTHS = ("bearer", "x-api-key")
PROTOCOLS = ("openai", "anthropic")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ROW_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
FIELDS = ("setting", "mode", "model", "base_url", "key_env", "auth", "price_in", "price_out",
          "ca_bundle", "timeout_s", "extra_headers_env", "protocol")
ENDPOINT_REQUIRED = ("model", "base_url", "key_env", "auth", "price_in", "price_out")
ENDPOINT_OPTIONAL = ("setting", "mode", "ca_bundle", "timeout_s", "extra_headers_env")
API_REQUIRED = ("setting", "protocol", "model", "base_url", "key_env", "price_in", "price_out")
API_OPTIONAL = ("mode", "auth", "ca_bundle", "timeout_s", "extra_headers_env")


class RegistryError(ValueError):
    pass


# ---- the parser ---------------------------------------------------------------
def _flow_row(line):
    """(name, {key: str}) for a row line, None for a blank or comment line;
    RegistryError for anything else."""
    s = line.strip()
    if not s or s.startswith("#"):
        return None
    m = ROW_NAME.match(s)
    if not m:
        raise RegistryError("not a row (`name: {key: value, ...}`)")
    name, i = m.group(0), m.end()

    def skip(j):
        while j < len(s) and s[j] in " \t":
            j += 1
        return j

    def expect(j, ch):
        j = skip(j)
        if j >= len(s) or s[j] != ch:
            raise RegistryError("expected %r at column %d" % (ch, j + 1))
        return j + 1

    if not s[i:].lstrip(" \t").startswith(":"):
        raise RegistryError("not a row (`name: {key: value, ...}`)")
    i = expect(expect(i, ":"), "{")
    kv = {}
    while True:
        i = skip(i)
        if i < len(s) and s[i] == "}":
            i += 1
            break
        k = re.match(r"[A-Za-z_][A-Za-z0-9_]*", s[i:])
        if not k:
            raise RegistryError("expected a key at column %d" % (i + 1))
        key = k.group(0)
        i = expect(i + len(key), ":")
        i = skip(i)
        if i < len(s) and s[i] in "\"'":
            q, i, out = s[i], i + 1, []
            while True:
                if i >= len(s):
                    raise RegistryError("unterminated %s-quoted value for %s" % (q, key))
                c = s[i]
                if q == '"' and c == "\\" and i + 1 < len(s):
                    out.append(s[i + 1])
                    i += 2
                elif c == q and q == "'" and s[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                elif c == q:
                    i += 1
                    break
                else:
                    out.append(c)
                    i += 1
            value = "".join(out)
        else:
            j = i
            while j < len(s) and s[j] not in ",}":
                j += 1
            value = s[i:j].strip()
            i = j
        if key in kv:
            raise RegistryError("field %s given twice" % key)
        kv[key] = value
        i = skip(i)
        if i < len(s) and s[i] == ",":
            i += 1
            continue
        if i < len(s) and s[i] == "}":
            i += 1
            break
        raise RegistryError("expected ',' or '}' at column %d" % (i + 1))
    rest = s[i:].strip()
    if rest and not rest.startswith("#"):
        raise RegistryError("text after the row: %r" % rest[:40])
    return name, kv


def _number(key, text, positive=False):
    try:
        v = float(text)
    except ValueError:
        raise RegistryError("%s must be a number, got %r" % (key, text))
    if v != v or v < 0 or (positive and v == 0):
        raise RegistryError("%s must be %s, got %r" % (key, "> 0" if positive else ">= 0", text))
    return v


def _enum(key, text, allowed):
    if text not in allowed:
        raise RegistryError("%s must be one of %s, got %r" % (key, " | ".join(allowed), text))
    return text


def check_row(name, kv):
    """The row as the runner uses it, or RegistryError naming the field."""
    unknown = sorted(set(kv) - set(FIELDS))
    if unknown:
        raise RegistryError("unknown field(s): %s" % ", ".join(unknown))
    setting = _enum("setting", kv.get("setting", "claude-code"), SETTINGS)
    default_mode = "api" if ("base_url" in kv or "key_env" in kv or setting == "api") \
        else "subscription"
    mode = _enum("mode", kv.get("mode", default_mode), MODES)
    if setting == "api":
        kind, required, optional = "api", API_REQUIRED, API_OPTIONAL
        if mode == "subscription":
            raise RegistryError("an api-setting row has no subscription mode (ruling 12: the "
                                "OAuth token works only through Claude Code)")
    elif mode == "subscription":
        kind, required, optional = "subscription", ("model",), ("setting", "mode")
    else:
        kind, required, optional = "endpoint", ENDPOINT_REQUIRED, ENDPOINT_OPTIONAL
    missing = [k for k in required if not kv.get(k)]
    if missing:
        raise RegistryError("a %s row needs %s" % (kind, ", ".join(missing)))
    extra = sorted(set(kv) - set(required) - set(optional))
    if extra:
        raise RegistryError("a %s row takes no %s" % (kind, ", ".join(extra)))
    row = {"name": name, "setting": setting, "mode": mode, "kind": kind,
           "model": kv["model"], "base_url": kv.get("base_url", ""),
           "key_env": kv.get("key_env", "")}
    if kind == "subscription":
        return row
    url = urllib.parse.urlsplit(row["base_url"])
    if url.scheme not in ("http", "https") or not url.netloc:
        raise RegistryError("base_url must be an http:// or https:// URL, got %r"
                            % row["base_url"])
    for key in ("key_env", "extra_headers_env"):
        if key in kv and not ENV_NAME.match(kv[key]):
            raise RegistryError("%s must be an environment variable NAME, got %r"
                                % (key, kv[key]))
    row["auth"] = _enum("auth", kv["auth"], AUTHS) if "auth" in kv else None
    row["protocol"] = _enum("protocol", kv["protocol"], PROTOCOLS) if "protocol" in kv else None
    row["price_in"] = _number("price_in", kv["price_in"])
    row["price_out"] = _number("price_out", kv["price_out"])
    row["ca_bundle"] = os.path.expanduser(kv["ca_bundle"]) if kv.get("ca_bundle") else None
    row["timeout_s"] = _number("timeout_s", kv["timeout_s"], True) if "timeout_s" in kv else None
    row["extra_headers_env"] = kv.get("extra_headers_env") or None
    return row


def load_registry(paths=REGISTRY):
    """{name: row} over the files in order, an absent file skipped; a row in
    a later file replaces the earlier one of the same name. RegistryError
    names the file and line of the first defect."""
    rows = {}
    for path in paths:
        if not os.path.isfile(path):
            continue
        seen = set()
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                try:
                    parsed = _flow_row(line)
                    if parsed is None:
                        continue
                    name, kv = parsed
                    if name in seen:
                        raise RegistryError("row %s defined twice in this file" % name)
                    seen.add(name)
                    row = dict(check_row(name, kv), source=os.path.basename(path))
                    if row.get("ca_bundle") and not os.path.isabs(row["ca_bundle"]):
                        # once, for the probe and the session alike: a session
                        # runs in its sandbox, never the runner's cwd (codex, #519)
                        row["ca_bundle"] = os.path.join(
                            os.path.dirname(os.path.abspath(path)), row["ca_bundle"])
                    rows[name] = row
                except RegistryError as e:
                    raise RegistryError("%s:%d: %s" % (path, n, e))
    return rows


# ---- the SUT session's environment ---------------------------------------------
AUTH_VAR = {"bearer": "ANTHROPIC_AUTH_TOKEN", "x-api-key": "ANTHROPIC_API_KEY"}
# Every alias the runtime resolves, and the sub-agent default, set to the
# row's model (ruling 7) — code.claude.com/docs/en/env-vars and /model-config.
MODEL_VARS = ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
              "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_FABLE_MODEL",
              "CLAUDE_CODE_SUBAGENT_MODEL")
ENDPOINT_FIXED = {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}


def endpoint_env(env, row, environ):
    """Turn a SUT session's `env` into an endpoint row's, in place. Dropped
    first: every inherited ANTHROPIC_* (no other key reaches the endpoint),
    CLAUDE_CODE_OAUTH_TOKEN and CLAUDE_CONFIG_DIR (no subscription login to
    fall back on), CLAUDE_CODE_USE_* (a cloud-provider flag outranks the
    token — code.claude.com/docs/en/authentication), and the row's own
    key_env / extra_headers_env (the value rides in ANTHROPIC_* only).
    HTTPS_PROXY / HTTP_PROXY / NO_PROXY pass through as inherited."""
    own = {row["key_env"], row.get("extra_headers_env")}
    for k in [k for k in env if k.startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_")) or k in own
              or k in ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR")]:
        del env[k]
    env["ANTHROPIC_BASE_URL"] = row["base_url"]
    env[AUTH_VAR[row["auth"]]] = environ.get(row["key_env"], "")
    for k in MODEL_VARS:
        env[k] = row["model"]
    if row.get("ca_bundle"):
        env["NODE_EXTRA_CA_CERTS"] = row["ca_bundle"]
    if row.get("timeout_s"):
        env["API_TIMEOUT_MS"] = str(int(row["timeout_s"] * 1000))
    if row.get("extra_headers_env"):
        env["ANTHROPIC_CUSTOM_HEADERS"] = environ.get(row["extra_headers_env"], "")
    env.update(ENDPOINT_FIXED)
    return env


def plain_http_warning(row):
    """The one-line warning when the key goes over plain http:// (ruling 5),
    or None. The scheme only, never the host."""
    if row.get("kind") != "subscription" and row["base_url"].lower().startswith("http://"):
        return ("warning: SUT '%s' sends $%s over plain http:// — the key is readable on "
                "the network path" % (row["name"], row["key_env"]))
    return None


def transport_record(row):
    """result.json's `transport`: the scheme, never the host."""
    return {"scheme": urllib.parse.urlsplit(row["base_url"]).scheme}


def secrets(row, environ):
    """The values the run's artifacts must never hold: the key and every
    extra header's value."""
    out = [environ.get(row["key_env"], "")]
    for line in (environ.get(row.get("extra_headers_env") or "", "") or "").splitlines():
        out.append(line.partition(":")[2].strip())
    return [s for s in out if s]


# ---- the smoke gate's probe ------------------------------------------------------
PROBE_TOOL = {"name": "probe", "description": "Report the number you were asked for.",
              "input_schema": {"type": "object", "properties": {"n": {"type": "integer"}},
                               "required": ["n"]}}
NO_MESSAGES = "endpoint has no Anthropic Messages API"
NO_ROUND_TRIP = "tool calls do not round-trip"


def _headers(row, environ):
    key = environ.get(row["key_env"], "")
    h = {"content-type": "application/json", "anthropic-version": "2023-06-01"}
    if row["auth"] == "bearer":
        h["authorization"] = "Bearer " + key
    else:
        h["x-api-key"] = key
    for line in (environ.get(row.get("extra_headers_env") or "", "") or "").splitlines():
        name, _, value = line.partition(":")
        if name.strip() and value.strip():
            h[name.strip().lower()] = value.strip()
    return h


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Every 3xx is answered as the error it is, never followed: urllib's
    default handler would resend the key and every credential header to
    the Location, another origin included (codex, PR #519)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _post(row, body, environ, proxies):
    """(status, parsed JSON or None, text, Location) of one POST to
    /v1/messages; a redirect is returned, never followed."""
    url = row["base_url"].rstrip("/") + "/v1/messages"
    handlers = [urllib.request.ProxyHandler(proxies), _NoRedirect()]
    if url.startswith("https://"):
        ctx = ssl.create_default_context()
        if row.get("ca_bundle"):
            ctx.load_verify_locations(row["ca_bundle"])   # added to the roots, as Node does
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers=_headers(row, environ), method="POST")
    try:
        with urllib.request.build_opener(*handlers).open(
                req, timeout=row.get("timeout_s") or 60) as resp:
            status, text = resp.status, resp.read().decode("utf-8", "replace")
            location = None
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode("utf-8", "replace")
        location = e.headers.get("location") if e.headers else None
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    return status, data, text, location


def _usage(data):
    u = (data or {}).get("usage") if isinstance(data, dict) else None
    u = u if isinstance(u, dict) else {}
    num = [u.get(k) if isinstance(u.get(k), int) else 0
           for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens",
                     "cache_read_input_tokens")]
    return {"in": num[0] + num[1], "out": num[2], "cache_read": num[3]}


def _tool_use(data):
    """The probe's tool_use block, or None when the response holds none
    well-formed: an id, the tool's name, an object input."""
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        return None
    for b in data["content"]:
        if isinstance(b, dict) and b.get("type") == "tool_use":
            ok = (isinstance(b.get("id"), str) and b["id"] and b.get("name") == "probe"
                  and isinstance(b.get("input"), dict))
            return b if ok else None
    return None


def probe(row, environ=None, proxies=None):
    """One minimal tool round trip against the row's endpoint, model-free
    in the sense that it starts no session: a forced call of a one-field
    tool, then its tool_result. {"verdict": "pass" | "incompatible" |
    "error", "reason", "status", "usage"}. `incompatible` (the row is
    marked HARNESS-INCOMPATIBLE) is a 404/405 — no Messages API — a 3xx
    (never followed: the key would go with it), or a tool call that does
    not round-trip; `error` (a transport failure, a
    refused key, any other status) stops the run unmarked. The reason never
    holds the key. `proxies` None: the environment's, as urllib reads them."""
    environ = os.environ if environ is None else environ
    usage = {"in": 0, "out": 0, "cache_read": 0}
    body = {"model": row["model"], "max_tokens": 64, "tools": [PROBE_TOOL],
            "tool_choice": {"type": "tool", "name": "probe"},
            "messages": [{"role": "user", "content": "Call the probe tool with n=7."}]}

    def done(verdict, reason, status):
        for s in secrets(row, environ):
            reason = reason.replace(s, "[redacted]")
        return {"verdict": verdict, "reason": reason, "status": status, "usage": usage}

    for step in (1, 2):
        try:
            status, data, text, location = _post(row, body, environ, proxies)
        except (urllib.error.URLError, OSError, ValueError) as e:
            return done("error", "transport: %s" % getattr(e, "reason", e), None)
        for k, v in _usage(data).items():
            usage[k] += v
        if 300 <= status < 400:
            host = urllib.parse.urlsplit(location or "").netloc or "no Location"
            return done("incompatible", "the endpoint redirected (HTTP %d to %s); redirects "
                        "are never followed, so no credential leaves for another host"
                        % (status, host), status)
        if status in (404, 405):
            return done("incompatible", "%s (HTTP %d at /v1/messages)" % (NO_MESSAGES, status),
                        status)
        if status in (401, 403):
            return done("error", "the endpoint refused the key (HTTP %d)" % status, status)
        if status != 200:
            return done("error", "HTTP %d: %s" % (status, text[:200]), status)
        if not isinstance(data, dict) or not isinstance(data.get("content"), list):
            return done("incompatible", "%s: the response is not a Messages body: %s"
                        % (NO_ROUND_TRIP, text[:120]), status)
        if step == 2:
            return done("pass", "a tool call and its result round-trip", status)
        call = _tool_use(data)
        if call is None:
            return done("incompatible", "%s: no well-formed tool_use in %s"
                        % (NO_ROUND_TRIP, json.dumps(data.get("content"))[:160]), status)
        body = dict(body, tool_choice={"type": "auto"}, messages=body["messages"] + [
            {"role": "assistant", "content": data["content"]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call["id"],
                                          "content": "recorded"}]}])


# ---- budget caps (ruling 6) -------------------------------------------------------
class Budget:
    """This invocation's spend against its caps, summed from the
    transcripts' usage and priced at the row's prices — never Claude Code's
    total_cost_usd, which is priced as Claude. Input and cache reads are
    both priced at price_in (the row states two prices; a cap reached early
    is the safe side). A cap is checked before each session, never raised,
    and a session is never retried."""

    def __init__(self, row, max_usd=None, max_tokens=None):
        self.row, self.max_usd, self.max_tokens = row, max_usd, max_tokens
        self.spent = {"in": 0, "out": 0, "cache_read": 0}

    def usd(self, t=None):
        t = t or self.spent
        return ((t["in"] + t["cache_read"]) * self.row["price_in"]
                + t["out"] * self.row["price_out"]) / 1e6

    def tokens(self):
        return self.spent["in"] + self.spent["out"] + self.spent["cache_read"]

    def charge(self, t):
        for k in self.spent:
            self.spent[k] += t.get(k, 0) or 0

    def reached(self):
        """Which cap is reached, or None."""
        if self.max_usd is not None and self.usd() >= self.max_usd:
            return "max-usd reached: $%.4f spent of $%.4f" % (self.usd(), self.max_usd)
        if self.max_tokens is not None and self.tokens() >= self.max_tokens:
            return "max-tokens reached: %d spent of %d" % (self.tokens(), self.max_tokens)
        return None

    def record(self, report, stopped_before=None, reason=None):
        """report/<sut>/budget.json: the caps, the spend, and where the run
        stopped (None: it did not)."""
        with open(os.path.join(report, "budget.json"), "w", encoding="utf-8") as f:
            json.dump({"max_usd": self.max_usd, "max_tokens": self.max_tokens,
                       "prices_usd_per_mtok": [self.row["price_in"], self.row["price_out"]],
                       "spent": dict(self.spent, usd=round(self.usd(), 6)),
                       "stopped_before": stopped_before, "reason": reason}, f, indent=1)


# ---- the key-leak check -------------------------------------------------------------
def leaks(paths, values):
    """Every file under `paths` (files or dirs) whose bytes hold one of
    `values`, each redacted in place. Fail closed: a file that cannot be
    read is reported too."""
    needles = [v.encode("utf-8") for v in values if v]
    hits = []
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        for dirpath, _, names in os.walk(p) if os.path.isdir(p) else ():
            files += [os.path.join(dirpath, n) for n in sorted(names)]
    for path in files:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            hits.append(path)
            continue
        if any(n in data for n in needles):
            for n in needles:
                data = data.replace(n, b"[REDACTED]")
            with open(path, "wb") as f:
                f.write(data)
            hits.append(path)
    return hits
