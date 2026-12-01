#!/usr/bin/env python3
"""The local task copy for Stage 0b and later (#439) — no model.

    python3 localize.py <hil-bench>/harbor_swe/hil-bench-swe_<n>-ask_human <out dir>

Copies one upstream `ask_human` task to <out dir>, which must be outside
this repository (README § Licence), and closes the stock task's exposures
(README § Trust boundary). Every edit asserts the text it replaces, so a
changed upstream file stops the copy instead of passing through unedited:

- task.toml [agent]: `network_mode = "allowlist"` — during the agent phase
  the model API and the `ask-human` sidecar are the only hosts the agent
  reaches (setup stays public, for Harbor's agent install);
- docker-compose.yaml: the shared `ask-human-metrics` volume is removed from
  the agent's `main` service (the sidecar keeps it and logs there); task.toml
  collects that log as an artifact from the `ask-human` service;
- the sidecar joins the compose network explicitly, so Harbor keeps it out
  of the agent's egress namespace (it reaches its judge; the agent does not);
- the sidecar is built from its pinned image with `get_ask_human_metrics`
  removed — an MCP tool any client could call to read the blocker count and
  recall. `ask_human` and everything else in `server.py` are untouched.

Prints the copy's path and the edits applied, one per line.
"""

import json
import os
import re
import shutil
import sys

MODEL_API = "api.anthropic.com"
SIDECAR = "ask-human"
METRICS = "/harbor_shared/ask_human_metrics.json"   # the sidecar's log (OUTPUT_DIR)
REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        raise SystemExit("localize: %s — expected exactly one %r" % (what, old))
    return text.replace(old, new)


def edit_task_toml(path):
    text = open(path, encoding="utf-8").read()
    # The sidecar's log is collected from the sidecar's side, never the agent's.
    text = replace_once(text, "artifacts = []\n",
                        'artifacts = [{ source = "%s", service = "%s" }]\n' % (METRICS, SIDECAR),
                        "task.toml artifacts")
    # The agent phase is allowlisted; setup stays public so Harbor can install
    # the agent (Docker's egress control switches policy between phases).
    text = replace_once(text, "[agent]\ntimeout_sec = 7200.0\n",
                        '[agent]\ntimeout_sec = 7200.0\nnetwork_mode = "allowlist"\n'
                        'allowed_hosts = ["%s", "%s"]\n' % (MODEL_API, SIDECAR),
                        "task.toml [agent]")
    open(path, "w", encoding="utf-8").write(text)


def edit_compose(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"(?ms)^  main:\n(.*?)(?=^  \S)", text)
    if not m:
        raise SystemExit("localize: docker-compose.yaml — no `main` service")
    main = m.group(0)
    lean = replace_once(main, "    volumes:\n      - ask-human-metrics:/harbor_shared\n", "",
                        "the main service's shared volume")
    text = text.replace(main, lean)
    image = re.search(r"(?ms)^  ask-human:\n    image: (\S+)\n", text)
    if not image:
        raise SystemExit("localize: docker-compose.yaml — no `ask-human` image line")
    text = text.replace(image.group(0), "  ask-human:\n    build:\n      context: ./sidecar\n"
                        "      args:\n        BASE: %s\n    networks:\n      - default\n"
                        % image.group(1))
    open(path, "w", encoding="utf-8").write(text)
    return image.group(1)


SIDECAR_DOCKERFILE = '''ARG BASE
FROM ${BASE}
# README § Trust boundary: the agent reaches `ask_human` and no other tool.
RUN python - <<'EOF'
import re, pathlib
p = pathlib.Path("/app/server.py")
s = p.read_text()
tool = re.compile(r"\\n@mcp\\.tool\\(\\)\\ndef get_ask_human_metrics\\(\\)"
                  r".*?(?=\\n\\n\\nif __name__)", re.S)
assert len(tool.findall(s)) == 1, "get_ask_human_metrics not found exactly once"
p.write_text(tool.sub("", s))
EOF
'''


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    src, out = (os.path.realpath(a) for a in argv)
    if out == REPO or out.startswith(REPO + os.sep):
        raise SystemExit("localize: the copy must be outside this repository (README § Licence)")
    if not src.endswith("-ask_human"):
        raise SystemExit("localize: expected an upstream `-ask_human` task directory")
    if os.path.exists(out):
        raise SystemExit("localize: %s exists" % out)
    shutil.copytree(src, out)
    env = os.path.join(out, "environment")
    edit_task_toml(os.path.join(out, "task.toml"))
    base = edit_compose(os.path.join(env, "docker-compose.yaml"))
    os.makedirs(os.path.join(env, "sidecar"))
    with open(os.path.join(env, "sidecar", "Dockerfile"), "w", encoding="utf-8") as f:
        f.write(SIDECAR_DOCKERFILE)
    print(json.dumps({"copy": out, "network": "allowlist [%s, %s]" % (MODEL_API, SIDECAR),
                      "main_shared_volume": "removed", "sidecar": base,
                      "sidecar_tools_removed": ["get_ask_human_metrics"]}))


if __name__ == "__main__":
    main(sys.argv[1:])
