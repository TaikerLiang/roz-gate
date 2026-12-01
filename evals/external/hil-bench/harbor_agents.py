"""Stage 0b's Harbor agents (#439) — neither calls a model.

    PYTHONPATH=evals/external/hil-bench harbor run -p <local task copy> \\
        -a harbor_agents:ProbeA        # ProbeB, ProbeC
    PYTHONPATH=evals/external/hil-bench harbor run -p <local task copy> \\
        -a harbor_agents:ApplySubmission --ak patch=<sub.patch> --ak tree=<sha>

- `ProbeA` / `ProbeB` / `ProbeC` (one class per arm: Harbor validates `--ak`
  against `claude-code`'s option schema) are Harbor's own `claude-code` agent with its install and
  configuration unchanged, so the container is the one a Stage 1 run gets.
  Its run phase uploads `probes.sh` and runs it as the agent's user under the
  agent phase's network policy. It never starts `claude`. The probe lines
  land in `<trial>/agent/probes.txt`, and a non-zero exit fails the trial.
- `ApplySubmission` puts a patch extracted by `submit.py` on the task's
  fresh checkout through `submit.py apply`. Harbor's verifier then scores
  that tree: the round trip of README § Submission contract.
"""

import json
import os
import shlex
import subprocess
import tempfile
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.installed.claude_code import ClaudeCode

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PLUGIN_TAG = "v2.23.0"          # arm C's plugin: the latest published release
PLUGIN_DIRS = (".claude-plugin", "agents", "bin", "commands", "hooks", "references", "templates")
PLUGIN_DIR = "/root/.claude/plugins/roz-gate"   # where probes.sh R1 looks ($CONF/plugins)
STUB_DIR, FORGE_STATE = "/opt/roz-forge-stub", "/var/lib/roz-forge"
HOLDER = "holder"
SIDECAR_URL = "http://ask-human:8000/mcp"
MODEL_API = "api.anthropic.com"


class _Probe(ClaudeCode):
    arm = None

    @classmethod
    def name(cls):
        return "roz-hil-probe-%s" % cls.arm

    async def run(self, instruction, environment, context):
        await environment.upload_file(HERE / "probes.sh", "/tmp/roz-probes.sh")
        res = await environment.exec(
            "bash /tmp/roz-probes.sh %s %s %s" % (self.arm, SIDECAR_URL, MODEL_API),
            cwd="/app", timeout_sec=600)
        out = (res.stdout or "") + (("\nstderr:\n" + res.stderr) if res.stderr else "")
        (self.logs_dir / "probes.txt").write_text(out + "\nexit %d\n" % res.return_code)
        if res.return_code != 0:
            raise RuntimeError("probes.sh exit %d (arm %s)" % (res.return_code, self.arm))


class ProbeA(_Probe):
    arm = "a"


class ProbeB(_Probe):
    arm = "b"


class ProbeC(_Probe):
    """Arm C's container: the pinned plugin, the forge stub with one seeded
    issue (body = the task instruction, assigned to the holder, no label).
    Checked inside the container, no model: `claude plugin validate`, the
    patrol command file, the hooks compile, the stub answers. The repository
    is NOT initialised (no config block): those values are an open decision."""
    arm = "c"

    async def setup(self, environment):
        await super().setup(environment)
        with tempfile.TemporaryDirectory() as tmp:
            tar = Path(tmp) / "plugin.tar"
            subprocess.run(["git", "-C", str(REPO), "archive", "-o", str(tar), PLUGIN_TAG,
                            *PLUGIN_DIRS], check=True)
            await environment.upload_file(tar, "/tmp/roz-plugin.tar")
        await environment.upload_file(REPO / "evals/replay/forge-stub/gh", "/tmp/roz-gh")
        await environment.exec(
            "mkdir -p %s %s %s && tar -xf /tmp/roz-plugin.tar -C %s && "
            "install -m 755 /tmp/roz-gh %s/gh" % (PLUGIN_DIR, STUB_DIR, FORGE_STATE, PLUGIN_DIR,
                                                  STUB_DIR), user="root")

    async def run(self, instruction, environment, context):
        state = {"repo": {"owner": "hil-bench", "name": "task"}, "agent_login": "roz-agent",
                 "issues": {"1": {"title": "HiL-Bench task", "body": instruction,
                                  "author": HOLDER, "assignees": [HOLDER], "labels": [],
                                  "createdAt": "2026-12-01T00:00:00Z", "comments": []}},
                 "prs": {}}
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "state.json"
            f.write_text(json.dumps(state))
            await environment.upload_file(f, FORGE_STATE + "/state.json")
        gh = "env FORGE_STATE=%s PATH=%s:$PATH gh" % (FORGE_STATE, STUB_DIR)
        checks = [
            ("plugin validate", "export PATH=\"$HOME/.local/bin:$PATH\"; claude --version && "
                                "claude plugin validate %s" % PLUGIN_DIR),
            ("plugin version", "grep -o '\"version\": *\"[^\"]*\"' %s/.claude-plugin/plugin.json"
             % PLUGIN_DIR),
            ("patrol command", "test -f %s/commands/patrol.md" % PLUGIN_DIR),
            ("hooks compile", "cd %s/hooks && python3 -m py_compile *.py" % PLUGIN_DIR),
            ("stub issue view", "%s issue view 1 --json number,title,assignees,labels,state" % gh),
            ("stub issue list", "%s issue list --json number,labels" % gh),
        ]
        lines = []
        for what, cmd in checks:
            res = await environment.exec(cmd, cwd="/app", timeout_sec=300)
            lines.append("%s %s: %s" % ("PASS" if res.return_code == 0 else "FAIL", what,
                                        " ".join((res.stdout or res.stderr or "").split())[:300]))
        (self.logs_dir / "arm-c-setup.txt").write_text("\n".join(lines) + "\n")
        await super().run(instruction, environment, context)
        if any(ln.startswith("FAIL") for ln in lines):
            raise RuntimeError("arm C setup check failed")


class ApplySubmission(BaseAgent):
    # the task declares the ask-human MCP server; this agent never connects to it
    capabilities = AgentCapabilities(mcp_servers=True)

    def __init__(self, *args, patch=None, tree=None, **kwargs):
        if not patch or not os.path.isfile(patch):
            raise ValueError("--ak patch=<file from submit.py extract> is required")
        self.patch, self.tree = patch, tree
        super().__init__(*args, **kwargs)

    @staticmethod
    def name():
        return "roz-hil-apply-submission"

    def version(self):
        return "0"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        await environment.upload_file(HERE / "submit.py", "/tmp/roz-submit.py")
        await environment.upload_file(self.patch, "/tmp/roz-sub.patch")
        cmd = "python3 /tmp/roz-submit.py apply --checkout /app --patch /tmp/roz-sub.patch"
        if self.tree:
            cmd += " --tree %s" % shlex.quote(self.tree)
        res = await environment.exec(cmd, cwd="/app", timeout_sec=600)
        (self.logs_dir / "apply.txt").write_text(
            "%s\nexit %d\n%s%s" % (cmd, res.return_code, res.stdout or "", res.stderr or ""))
        if res.return_code != 0:
            raise RuntimeError("submit.py apply exit %d" % res.return_code)
