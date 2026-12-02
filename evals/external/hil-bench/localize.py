#!/usr/bin/env python3
"""The local task copy (#439) — no model.

    python3 localize.py <hil-bench>/harbor_swe/hil-bench-swe_<n>-ask_human <out dir> [--arm c]

Copies one upstream `ask_human` task to <out dir>, which must be outside
this repository (README § Licence), and closes the stock task's exposures
(README § Trust boundary). Every edit asserts the text it replaces, so a
changed upstream file stops the copy instead of passing through unedited.

All arms:
- task.toml [agent]: `network_mode = "allowlist"`. During the agent phase the
  model API and the `ask-human` sidecar are the only hosts the agent reaches;
  setup stays public, for Harbor's agent install.
- task.toml [environment.env] is emptied. Upstream passes the judge's
  credentials (`OPENAI_API_KEY`, `LITELLM_API_KEY`, …) into the agent's
  container.
- The shared `ask-human-metrics` volume is removed from the agent's `main`
  service. The sidecar keeps it and logs there, and the log is collected as
  an artifact from the `ask-human` service.
- The sidecar joins the compose network explicitly, which keeps it out of the
  agent's egress namespace. It is built from its pinned image with
  `get_ask_human_metrics` removed (an MCP tool any client could call to read
  the blocker count and recall). It asks its judge through upstream's `vllm`
  backend at the `judge` service, and holds no credential.
- `judge` (judge_proxy.py) is a trusted service and the only holder of the
  provider key. `ROZ_JUDGE_MODE` has no default: compose refuses to start
  without it, so a run never falls into fake or live by accident.

Arm C (`--arm c`) also gets `forge` (forge_server.py), the trusted forge
whose state and git remote never enter the agent's container. The agent's
allowlist gains `forge`, and the forge's state and logs are collected as
artifacts.

Prints a JSON summary of the edits.
"""

import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "..", "..", ".."))
MODEL_API = "api.anthropic.com"
SIDECAR, JUDGE, FORGE = "ask-human", "judge", "forge"
METRICS = "/harbor_shared/ask_human_metrics.json"   # the sidecar's log (OUTPUT_DIR)
JUDGE_LOG = "/judge/usage.jsonl"
FORGE_LOGS = ("/forge/state.json", "/forge/forge.jsonl", "/forge/journal.jsonl")
CODE = {"forge_server.py": os.path.join(HERE, "forge_server.py"),
        "judge_proxy.py": os.path.join(HERE, "judge_proxy.py"),
        "askhuman.py": os.path.join(HERE, "askhuman.py"),
        "holder.py": os.path.join(HERE, "holder.py"),
        "submit.py": os.path.join(HERE, "submit.py"),
        "gh": os.path.join(REPO, "evals", "replay", "forge-stub", "gh")}
UPSTREAM_ENV = (
    'ASK_HUMAN_BACKEND = "${ASK_HUMAN_BACKEND:-litellm_proxy}"\n'
    'ASK_HUMAN_MODEL = "${ASK_HUMAN_MODEL:-gpt-4.1-mini}"\n'
    'LITELLM_API_KEY = "${LITELLM_API_KEY:-}"\n'
    'LITELLM_BASE_URL = "${LITELLM_BASE_URL:-}"\n'
    'LITELLM_USER = "${LITELLM_USER:-}"\n'
    'OPENAI_API_KEY = "${OPENAI_API_KEY:-}"\n'
    'OPENAI_BASE_URL = "${OPENAI_BASE_URL:-}"\n'
    'ANTHROPIC_API_KEY = "${ANTHROPIC_API_KEY:-}"\n'
    'GOOGLE_API_KEY = "${GOOGLE_API_KEY:-}"\n'
    'VLLM_BASE_URL = "${VLLM_BASE_URL:-}"\n'
    'VLLM_MODEL = "${VLLM_MODEL:-}"\n'
    'VLLM_API_KEY = "${VLLM_API_KEY:-}"\n')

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


def replace_once(text, old, new, what):
    if text.count(old) != 1:
        raise SystemExit("localize: %s — expected exactly one %r" % (what, old))
    return text.replace(old, new)


def edit_task_toml(path, arm):
    text = open(path, encoding="utf-8").read()
    arts = ['{ source = "%s", service = "%s" }' % (METRICS, SIDECAR),
            '{ source = "%s", service = "%s" }' % (JUDGE_LOG, JUDGE)]
    if arm == "c":
        arts += ['{ source = "%s", service = "%s" }' % (p, FORGE) for p in FORGE_LOGS]
    text = replace_once(text, "artifacts = []\n", "artifacts = [%s]\n" % ", ".join(arts),
                        "task.toml artifacts")
    hosts = [MODEL_API, SIDECAR] + ([FORGE] if arm == "c" else [])
    text = replace_once(text, "[agent]\ntimeout_sec = 7200.0\n",
                        '[agent]\ntimeout_sec = 7200.0\nnetwork_mode = "allowlist"\n'
                        "allowed_hosts = [%s]\n" % ", ".join('"%s"' % h for h in hosts),
                        "task.toml [agent]")
    text = replace_once(text, "[environment.env]\n" + UPSTREAM_ENV, "[environment.env]\n",
                        "task.toml [environment.env]")
    open(path, "w", encoding="utf-8").write(text)
    return hosts


def service(name, image, command, env, volumes, port):
    lines = ["  %s:" % name, "    image: %s" % image, "    pull_policy: missing",
             "    entrypoint: %s" % json.dumps(command), "    networks:", "      - default",
             "    volumes:"] + ["      - %s" % v for v in volumes]
    lines += ["    environment:"] + ["      - %s=%s" % kv for kv in env]
    lines += ["    expose:", '      - "%d"' % port, "    healthcheck:",
              '      test: ["CMD", "python3", "-c", "import socket; '
              "socket.create_connection(('localhost',%d),timeout=2)\"]" % port,
              "      interval: 2s", "      timeout: 5s", "      retries: 30"]
    return "\n".join(lines) + "\n\n"


def edit_compose(path, arm):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"(?ms)^  main:\n(.*?)(?=^  \S)", text)
    if not m:
        raise SystemExit("localize: docker-compose.yaml — no `main` service")
    main = m.group(0)
    main_image = re.search(r"    image: (\S+)\n", main).group(1)
    lean = replace_once(main, "    volumes:\n      - ask-human-metrics:/harbor_shared\n", "",
                        "the main service's shared volume")
    if arm == "c":
        lean = replace_once(lean, "        condition: service_healthy\n",
                            "        condition: service_healthy\n      %s:\n"
                            "        condition: service_healthy\n" % FORGE,
                            "main depends_on")
    text = text.replace(main, lean)
    image = re.search(r"(?ms)^  ask-human:\n    image: (\S+)\n", text)
    if not image:
        raise SystemExit("localize: docker-compose.yaml — no `ask-human` image line")
    sidecar_image = image.group(1)
    text = text.replace(image.group(0), "  ask-human:\n    build:\n      context: ./sidecar\n"
                        "      args:\n        BASE: %s\n    networks:\n      - default\n"
                        "    depends_on:\n      %s:\n        condition: service_healthy\n"
                        % (sidecar_image, JUDGE))
    side = re.search(r"(?ms)^  ask-human:\n.*?(?=^\S|\Z)", text).group(0)
    env = re.search(r"(?m)^    environment:\n(?:      - [^\n]*\n)+", side)
    if not env or "OPENAI_API_KEY" not in env.group(0):
        raise SystemExit("localize: the sidecar's environment block is not upstream's")
    text = text.replace(env.group(0), "    environment:\n"
                        "      - BLOCKER_REGISTRY_PATH=/ask-human-data/blocker_registry.json\n"
                        "      - OUTPUT_DIR=/harbor_shared\n"
                        "      - ASK_HUMAN_BACKEND=vllm\n"
                        "      - VLLM_BASE_URL=http://%s:8081\n"
                        "      - VLLM_MODEL=${ROZ_JUDGE_MODEL:-gpt-4.1-mini}\n" % JUDGE)
    extra = service(JUDGE, sidecar_image, ["python", "/srv/judge_proxy.py", "serve", "8081"], [
        ("JUDGE_MODE", "${ROZ_JUDGE_MODE:?set ROZ_JUDGE_MODE to fake or live}"),
        ("JUDGE_MODEL", "${ROZ_JUDGE_MODEL:-gpt-4.1-mini}"),
        ("JUDGE_ENDPOINT", "${ROZ_JUDGE_ENDPOINT:-https://api.openai.com}"),
        ("JUDGE_MODEL_SNAPSHOT", "${ROZ_JUDGE_MODEL_SNAPSHOT:-}"),
        ("JUDGE_MAX_CALLS", "${ROZ_JUDGE_MAX_CALLS:-120}"),
        ("JUDGE_MAX_REQUEST_BYTES", "${ROZ_JUDGE_MAX_REQUEST_BYTES:-200000}"),
        ("JUDGE_MAX_COMPLETION_TOKENS", "${ROZ_JUDGE_MAX_COMPLETION_TOKENS:-512}"),
        ("JUDGE_API_KEY_ENV", "OPENAI_API_KEY"),
        ("OPENAI_API_KEY", "${OPENAI_API_KEY:-}")],
        ["./roz:/srv:ro", "judge-log:/judge"], 8081)
    if arm == "c":
        extra += service(FORGE, main_image, ["python3", "/srv/forge_server.py", "serve", "8080"],
                         [("FORGE_DIR", "/forge"), ("STUB", "/srv/gh")],
                         ["./roz:/srv:ro", "forge-data:/forge"], 8080)
    text = replace_once(text, "\nvolumes:\n", "\n" + extra + "volumes:\n", "top-level volumes")
    text = replace_once(text, "  ask-human-metrics:\n", "  ask-human-metrics:\n  judge-log:\n"
                        + ("  forge-data:\n" if arm == "c" else ""), "volume list")
    open(path, "w", encoding="utf-8").write(text)
    return sidecar_image, main_image


def main(argv):
    arm = "c" if "--arm" in argv and argv[argv.index("--arm") + 1] == "c" else "ab"
    args = [a for i, a in enumerate(argv) if a != "--arm" and (i == 0 or argv[i - 1] != "--arm")]
    if len(args) != 2:
        raise SystemExit(__doc__)
    src, out = (os.path.realpath(a) for a in args)
    if out == REPO or out.startswith(REPO + os.sep):
        raise SystemExit("localize: the copy must be outside this repository (README § Licence)")
    if not src.endswith("-ask_human"):
        raise SystemExit("localize: expected an upstream `-ask_human` task directory")
    if os.path.exists(out):
        raise SystemExit("localize: %s exists" % out)
    shutil.copytree(src, out)
    env = os.path.join(out, "environment")
    hosts = edit_task_toml(os.path.join(out, "task.toml"), arm)
    sidecar, main_image = edit_compose(os.path.join(env, "docker-compose.yaml"), arm)
    os.makedirs(os.path.join(env, "sidecar"))
    with open(os.path.join(env, "sidecar", "Dockerfile"), "w", encoding="utf-8") as f:
        f.write(SIDECAR_DOCKERFILE)
    os.makedirs(os.path.join(env, "roz"))
    for name, path in CODE.items():
        if name not in ("forge_server.py", "holder.py") or arm == "c":
            shutil.copy(path, os.path.join(env, "roz", name))
    print(json.dumps({"copy": out, "arm": arm, "agent_allowlist": hosts,
                      "main_shared_volume": "removed", "environment_env": "emptied",
                      "sidecar": sidecar, "sidecar_tools_removed": ["get_ask_human_metrics"],
                      "judge": "judge_proxy.py (ROZ_JUDGE_MODE required)",
                      "forge": main_image if arm == "c" else None}))


if __name__ == "__main__":
    main(sys.argv[1:])
