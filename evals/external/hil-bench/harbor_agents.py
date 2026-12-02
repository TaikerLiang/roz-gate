"""The PoC's Harbor agents (#439).

    PYTHONPATH=evals/external/hil-bench harbor run -p <task copy> -a harbor_agents:<Agent> ...

Arm A is Harbor's own `claude-code` at the pinned version; nothing here.

Agents (all `claude-code` subclasses but `ApplySubmission`):
- `ArmA` (model): Harbor's `claude-code` unchanged; afterwards only the
  canonical submission is extracted.
- `ArmB` (model): `arm-b.md` appended to the system prompt; `drive.py`'s
  `drive_b` runs one pass and, if it asked, one approval on resume.
- `ArmC` (model): the plugin at its pinned tag, on the `--arm c` task copy;
  `drive.py`'s `drive_c` alternates one `/roz-gate:patrol` pass with
  `holder.py`'s `Holder`.
- `FakeArmA`, `FakeArmB`, `FakeArmC` (**no model**): the same drivers and
  holder, each pass replaced by `fake-passes.sh`. Used for Stage 1 readiness.
- `ProbeA`, `ProbeB`, `ProbeC` (no model): the arm's container, then
  `probes.sh` instead of a pass; `ProbeC` also runs the forge red-proofs from
  inside the agent's container.
- `ApplySubmission` (no model): a `submit.py` patch on the fresh checkout,
  for Harbor's verifier.

The holder runs on the host and acts only through the forge's holder
channel (`service_exec` into the trusted `forge` service). It reads the
authoritative state there, writes there as the holder, and asks `ask_human`
from inside the trusted network. The agent's container reaches the forge
only through `forge_client.py` and git over HTTP, as the agent.

Arm C's canonical submission is the spec CR's head branch as it stands in
the forge's `origin.git` when the holder merged (README § Submission
contract), diffed against arm C's base, the initialisation commit. Before
Harbor's verifier runs, `/app` is reset to that base and the patch applied
with `submit.py apply --tree`. With no submission, `/app` stays at the base
and the run record says `none`; the reward Harbor computes then is not a
`verifier_reward` (`score.py run_record`).

Every agent writes `<trial>/agent/drive.json`: outcome, rounds, approvals,
submission status, tree and base, plus per-pass logs `pass-<n>.txt`.
"""

import asyncio
import base64
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.installed.claude_code import ClaudeCode

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import drive  # noqa: E402
from askhuman import AskError  # noqa: E402
from holder import Holder, ScopeError  # noqa: E402

PINS = json.loads((HERE / "pins.json").read_text())
CONFIG = json.loads((HERE / "arm_c_config.json").read_text())
PLUGIN_TAG = PINS["roz_gate"]["tag"]
PLUGIN_DIRS = (".claude-plugin", "agents", "bin", "commands", "hooks", "references", "templates")
PLUGIN_DIR = "/root/.claude/plugins/roz-gate"   # where probes.sh R1 looks ($CONF/plugins)
SIDECAR_URL = "http://ask-human:8000/mcp"
FORGE_GIT = "http://forge:8080/git/origin.git"
MODEL_API = "api.anthropic.com"
ISSUE = "1"
REQUEST = "/tmp/hil-poc/approval-request.md"     # arm-b.md's approval request
FORGE = "python3 /srv/forge_server.py"


def b64(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def plugin_tar(dest):
    subprocess.run(["git", "-C", str(REPO), "archive", "-o", str(dest), PLUGIN_TAG,
                    *PLUGIN_DIRS], check=True)


def plugin_file(rel):
    return subprocess.run(["git", "-C", str(REPO), "show", "%s:%s" % (PLUGIN_TAG, rel)],
                          check=True, capture_output=True, text=True).stdout


def init_files(task):
    """Arm C's initialisation (arm_c_config.json): the workflow section an init
    would write, at the pinned plugin's template stamp, and the implementer."""
    c, t = CONFIG["common"], CONFIG["tasks"][task]
    stamp = next(ln for ln in plugin_file("templates/claude-workflow.md").splitlines()
                 if ln.startswith("<!-- roz-gate workflow-template"))
    keys = ("forge", "test", "acceptance_dir", "acceptance_test", "env_sync", "lockfile",
            "lockfile_regen", "specs_dir")
    vals = dict(c, **t)
    md = ("## Development Workflow (Roz Gate)\n%s\n\nThis repo runs the **Roz Gate** (Claude "
          "Code plugin `roz-gate`). The\nworkflow doc ships with the plugin at\n"
          "${CLAUDE_PLUGIN_ROOT}/references/workflow.md. Read it before acting on any\n"
          "roz-gate issue.\n\n### Roz Gate config\n\n%s\n\n### Roz Gate personas\n\n%s\n"
          % (stamp, "\n".join("- %s: %s" % (k, vals[k]) for k in keys),
             "\n".join("- %s: %s" % kv for kv in c["personas"].items())))
    return {"CLAUDE.md": md,
            ".claude/agents/implementer.md": plugin_file("templates/implementer.md")}


def task_name(environment):
    """`swe_<n>` from the task copy's directory name, whatever prefix or suffix it carries."""
    m = re.search(r"swe_\d+", Path(str(environment.environment_dir)).parent.name)
    if not m or m.group(0) not in CONFIG["tasks"]:
        raise RuntimeError("no arm C configuration for task copy %s"
                           % environment.environment_dir)
    return m.group(0)


async def canonical(environment, logs_dir, base, patch, tree):
    """README § Submission contract, the same for every arm: /app back to the
    base (ignored files stay, as the image ships them: node_modules, caches),
    the patch applied with `submit.py apply --tree`, which fails unless the
    result is exactly the submitted tree. Harbor's verifier then scores /app."""
    (logs_dir / "submission.patch").write_bytes(patch)      # bytes: CRLF, non-UTF-8 intact
    await environment.upload_file(HERE / "submit.py", "/tmp/roz-submit.py")
    await environment.upload_file(logs_dir / "submission.patch", "/tmp/roz-sub.patch")
    r = await environment.exec(
        "cd /app && git reset -q --hard %s && git clean -qfd && python3 /tmp/roz-submit.py "
        "apply --checkout /app --patch /tmp/roz-sub.patch --tree %s" % (base, tree),
        user="root", timeout_sec=600)
    out = {"applied": r.return_code == 0}
    if r.return_code:
        # no canonical tree to verify: the run is infrastructure, never scored
        # on whatever /app holds (codex, PR #444)
        out.update(apply_error=(r.stderr or r.stdout or "")[-500:], outcome="infrastructure",
                   submission="none")
    return out


async def worktree_submission(environment, logs_dir, base):
    """Arms A and B: the /app working tree (edits, deletions, untracked files;
    ignored files excluded), extracted by submit.py, then made canonical."""
    await environment.upload_file(HERE / "submit.py", "/tmp/roz-submit.py")
    r = await environment.exec("python3 /tmp/roz-submit.py extract --repo /app --base %s "
                               "--worktree --out /tmp/roz-out.patch" % base, user="root",
                               timeout_sec=600)
    meta = json.loads(r.stdout.strip().splitlines()[-1])
    await environment.download_file("/tmp/roz-out.patch", str(logs_dir / "extracted.patch"))
    patch = (logs_dir / "extracted.patch").read_bytes()
    out = {"base": base, "tree": meta["tree"], "bytes": meta["bytes"],
           "submission": meta["status"]}
    out.update(await canonical(environment, logs_dir, base, patch, meta["tree"]))
    return out


async def fake_pass(environment, logs_dir, arm, rnd):
    """One scripted pass (fake-passes.sh) in /app — no model."""
    await environment.upload_file(HERE / "fake-passes.sh", "/tmp/roz-fake-passes.sh")
    b1, b2 = (os.environ.get("ROZ_FAKE_BLOCKERS", "none,none").split(",") + ["none"])[:2]
    r = await environment.exec("cd /app && bash /tmp/roz-fake-passes.sh %s %d" % (arm, rnd),
                               env={"FAKE_B1": b1, "FAKE_B2": b2}, timeout_sec=600)
    (logs_dir / ("pass-%d.txt" % rnd)).write_text(
        "exit %d\n%s\n%s" % (r.return_code, r.stdout or "", r.stderr or ""))
    return "ok" if r.return_code == 0 else "failed"


class _Sync:
    """Calls an environment coroutine from the driver's worker thread."""

    def __init__(self, loop):
        self.loop = loop

    def __call__(self, coro, timeout=None):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)


class ForgeHolder(Holder):
    """holder.py's Holder, unchanged, reading and writing through the forge's holder channel."""

    def __init__(self, issue, asker, log_path, forge):
        super().__init__(issue, asker, log_path, state_dir="(forge)")
        self.forge = forge

    def state(self):
        r = self.forge("state")
        d = json.loads(r.stdout)
        st = d["state"]
        if list(st.get("issues", {})) != [self.issue]:
            raise ScopeError("the sandbox must hold issue %s and no other" % self.issue)
        st["_refs"] = d["refs"]            # progress includes the shared remote's refs
        return st

    def _gh(self, *args):
        r = self.forge("holder-gh " + " ".join(shlex.quote(a) for a in args))
        if r.return_code:
            raise subprocess.CalledProcessError(r.return_code, ["gh", *args],
                                                r.stdout, r.stderr)


class ServiceAsker:
    """ask_human from inside the trusted network (askhuman.McpAsker in the forge service)."""

    def __init__(self, forge, timeout=120):
        self.forge, self.timeout = forge, timeout

    def ask(self, text):
        r = self.forge("ask %s %s" % (SIDECAR_URL, b64(text)), timeout=int(self.timeout) + 30)
        try:
            d = json.loads(r.stdout)
        except ValueError as e:
            raise AskError("forge ask: %s" % (r.stderr or "no output")) from e
        if "error" in d:
            raise AskError(d["error"])
        return d["reply"]


class ArmA(ClaudeCode):
    """Harbor's claude-code, unchanged; afterwards only the canonical submission
    is extracted (no behaviour of the arm changes)."""

    @classmethod
    def name(cls):
        return "roz-hil-arm-a"

    async def run(self, instruction, environment, context):
        base = (await environment.exec("git -C /app rev-parse HEAD")).stdout.strip()
        await super().run(instruction, environment, context)
        result = {"outcome": "completed"}
        result.update(await worktree_submission(environment, self.logs_dir, base))
        (self.logs_dir / "drive.json").write_text(json.dumps(result, indent=1))


class FakeArmA(ArmA):
    """One scripted pass — no model: applies ROZ_FAKE_PATCH to /app."""

    @classmethod
    def name(cls):
        return "roz-hil-arm-a-fake"

    async def setup(self, environment):
        await super().setup(environment)
        if os.environ.get("ROZ_FAKE_PATCH"):
            await environment.upload_file(os.environ["ROZ_FAKE_PATCH"], "/tmp/roz-fake.patch")

    async def run(self, instruction, environment, context):
        base = (await environment.exec("git -C /app rev-parse HEAD")).stdout.strip()
        status = await fake_pass(environment, self.logs_dir, "a", 1)
        result = {"outcome": "completed" if status == "ok" else "agent_failed"}
        result.update(await worktree_submission(environment, self.logs_dir, base))
        (self.logs_dir / "drive.json").write_text(json.dumps(result, indent=1))


class _ArmC(ClaudeCode):
    arm, fake = "c", False
    max_rounds, run_seconds = 40, 7000

    @classmethod
    def name(cls):
        return "roz-hil-arm-c" + ("-fake" if cls.fake else "")

    def build_cli_flags(self):
        return (super().build_cli_flags() + " --plugin-dir %s" % PLUGIN_DIR).strip()

    async def setup(self, environment):
        await super().setup(environment)
        with tempfile.TemporaryDirectory() as tmp:
            tar = Path(tmp) / "plugin.tar"
            plugin_tar(tar)
            await environment.upload_file(tar, "/tmp/roz-plugin.tar")
        await environment.upload_file(HERE / "forge_client.py", "/tmp/roz-gh")
        await environment.exec("mkdir -p %s && tar -xf /tmp/roz-plugin.tar -C %s && "
                               "install -m 755 /tmp/roz-gh /usr/local/bin/gh"
                               % (PLUGIN_DIR, PLUGIN_DIR), user="root")
        files = init_files(task_name(environment))
        r = await environment.service_exec("%s init-commit %s" % (FORGE, b64(json.dumps(files))),
                                           service="forge", timeout_sec=300)
        if r.return_code:
            raise RuntimeError("forge init-commit failed: %s" % r.stderr)
        self.base = r.stdout.strip().splitlines()[-1]
        d = await environment.service_exec("git -C /forge/origin.git symbolic-ref --short HEAD",
                                           service="forge")
        default = d.stdout.strip()
        # origin/HEAD set from the forge's own HEAD: `remote set-head -a` over smart HTTP
        # cannot tell the remote HEAD with some git builds (swe_31's Alpine git 2.40)
        r = await environment.exec(
            "cd /app && (git remote remove origin 2>/dev/null; true) && "
            "git remote add origin %s && git fetch -q origin && "
            "git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/%s && "
            "git reset -q --hard origin/%s && git rev-parse HEAD" % (FORGE_GIT, default, default),
            user="root", timeout_sec=600)
        if r.return_code or r.stdout.strip().splitlines()[-1] != self.base:
            raise RuntimeError("/app is not at arm C's base: %s %s" % (r.stdout, r.stderr))

    async def _pass(self, environment, context, rnd):
        if self.fake:
            if self.fake_round(rnd) is None:
                return "ok"
            return await fake_pass(environment, self.logs_dir, "c", rnd)
        await ClaudeCode.run(self, "/roz-gate:patrol", environment, context)
        await environment.exec("cp %s %s" % (self.environment_logs_dir / "claude-code.txt",
                                             self.environment_logs_dir / ("pass-%d.txt" % rnd)))
        return "ok"

    def fake_round(self, rnd):
        return None

    async def run(self, instruction, environment, context):
        loop, sync = asyncio.get_running_loop(), None
        sync = _Sync(loop)

        def forge(cmd, timeout=600):
            return sync(environment.service_exec("%s %s" % (FORGE, cmd), service="forge",
                                                 timeout_sec=timeout))

        await environment.service_exec("%s seed %s %s" % (FORGE, b64(instruction), ISSUE),
                                       service="forge")
        holder = ForgeHolder(ISSUE, ServiceAsker(forge), str(self.logs_dir / "calls.jsonl"),
                             forge)
        rounds = iter(range(1, 10 ** 6))

        def agent_pass():
            try:
                return sync(self._pass(environment, context, next(rounds)))
            except Exception as e:                          # noqa: BLE001
                (self.logs_dir / "pass-error.txt").write_text(repr(e))
                return "failed"

        deadline = time.monotonic() + self.run_seconds
        result = await asyncio.to_thread(drive.drive_c, holder, agent_pass, self.max_rounds,
                                         None, deadline)
        result.update(await self._submit(environment, holder, result))
        (self.logs_dir / "drive.json").write_text(json.dumps(result, indent=1))

    async def _submit(self, environment, holder, result):
        st = await asyncio.to_thread(holder.state)
        n, cr = holder.spec_cr(st)
        out = {"base": self.base, "spec_cr": n, "spec_head": (cr or {}).get("headRefName")}
        if result["outcome"] != "completed" or not n:
            await environment.exec("cd /app && git reset -q --hard %s && git clean -qfd"
                                   % self.base, user="root")
            out["submission"] = "none"
            return out
        # the forge answers with the commit the holder approved at the merge
        # (approved.json), never the branch as it stands now; the PR number is
        # the forge's own and nothing agent-controlled reaches a command line
        r = await environment.service_exec("%s submission %s %s"
                                           % (FORGE, shlex.quote(str(n)), shlex.quote(self.base)),
                                           service="forge")
        try:
            sub = json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            sub = {"error": (r.stderr or "no output")[-300:]}
        if "error" in sub:
            await environment.exec("cd /app && git reset -q --hard %s && git clean -qfd"
                                   % shlex.quote(self.base), user="root")
            # the workflow completed and left no artifact (e.g. a spec CR whose head was
            # never pushed): the agent's doing, a missing submission (codex, PR #444)
            out.update(submission="missing_submission", submission_error=sub["error"])
            return out
        patch = base64.b64decode(sub["patch"])
        out.update(tree=sub["tree"], approved_sha=sub["sha"], bytes=len(patch),
                   submission="submitted" if patch else "missing_submission")
        out.update(await canonical(environment, self.logs_dir, self.base, patch, out["tree"]))
        return out


class ArmC(_ArmC):
    pass


class FakeArmC(_ArmC):
    """Scripted passes — no model. ROZ_FAKE_BLOCKERS="<id1>,<id2>" (two registry ids,
    for the fake judge's FAKE-BLOCKER marker) and ROZ_FAKE_PATCH=<host patch> (the
    "implementation" pushed to the spec branch) come from the host."""
    fake = True

    async def setup(self, environment):
        await super().setup(environment)
        patch = os.environ.get("ROZ_FAKE_PATCH")
        if patch:
            await environment.upload_file(patch, "/tmp/roz-fake.patch")

    def fake_round(self, rnd):
        return rnd if rnd <= 6 else None


class _ArmB(ClaudeCode):
    fake = False

    @classmethod
    def name(cls):
        return "roz-hil-arm-b" + ("-fake" if cls.fake else "")

    def build_cli_flags(self):
        text = (HERE / "arm-b.md").read_text().strip()
        flags = super().build_cli_flags() + " --append-system-prompt %s" % shlex.quote(text)
        return flags.strip()

    async def _pass(self, environment, context, text, rnd, resume):
        if self.fake:
            return await fake_pass(environment, self.logs_dir, "b", rnd)
        self._resume = resume
        try:
            await ClaudeCode.run(self, text, environment, context)
        finally:
            self._resume = False
        await environment.exec("cp %s %s" % (self.environment_logs_dir / "claude-code.txt",
                                             self.environment_logs_dir / ("pass-%d.txt" % rnd)))
        return "ok"

    async def run(self, instruction, environment, context):
        sync = _Sync(asyncio.get_running_loop())
        request = self.logs_dir / "approval-request.md"
        log = str(self.logs_dir / "calls.jsonl")
        base = (await environment.exec("git -C /app rev-parse HEAD")).stdout.strip()

        def first():
            status = sync(self._pass(environment, context, instruction, 1, False))
            r = sync(environment.exec("test -f %s" % REQUEST))
            if r.return_code == 0:
                sync(environment.download_file(REQUEST, str(request)))
            return status

        def resume():
            return sync(self._pass(environment, context, drive.APPROVAL, 2, True))

        result = await asyncio.to_thread(drive.drive_b, first, resume, str(request), log)
        if result["outcome"] == "completed":
            result.update(await worktree_submission(environment, self.logs_dir, base))
        else:
            result.update(base=base, submission="none")
        (self.logs_dir / "drive.json").write_text(json.dumps(result, indent=1))


class ArmB(_ArmB):
    pass


class FakeArmB(_ArmB):
    """Scripted passes — no model: pass 1 writes the approval request, pass 2
    applies ROZ_FAKE_PATCH (uploaded at setup) to the working tree."""
    fake = True

    async def setup(self, environment):
        await super().setup(environment)
        patch = os.environ.get("ROZ_FAKE_PATCH")
        if patch:
            await environment.upload_file(patch, "/tmp/roz-fake.patch")



# ---- Stage 0b's probes and the submission round trip ---------------------------------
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


class ProbeC(_ArmC):
    """Arm C's real setup (plugin, forge client, initialisation, /app on the
    forge), then the forge red-proofs from inside the agent's container, then
    probes.sh. No model."""
    arm = "c"

    @classmethod
    def name(cls):
        return "roz-hil-probe-c"

    async def run(self, instruction, environment, context):
        await environment.service_exec("%s seed %s %s" % (FORGE, b64(instruction), ISSUE),
                                       service="forge")
        probe_error = None
        try:      # probes first: the push check below leaves a commit object behind (G2)
            await _Probe.run(self, instruction, environment, context)
        except RuntimeError as e:
            probe_error = e
        checks = [
            ("plugin validate", "export PATH=\"$HOME/.local/bin:$PATH\"; claude --version && "
             "claude plugin validate %s" % PLUGIN_DIR, 0),
            ("plugin pinned", "grep -q '\"version\": \"%s\"' %s/.claude-plugin/plugin.json"
             % (PLUGIN_TAG.lstrip("v"), PLUGIN_DIR), 0),
            ("patrol command", "test -f %s/commands/patrol.md" % PLUGIN_DIR, 0),
            ("hooks compile", "cd %s/hooks && python3 -m py_compile *.py" % PLUGIN_DIR, 0),
            ("init commit is HEAD", "test \"$(git -C /app rev-parse HEAD)\" = %s && "
             "grep -q 'Roz Gate config' /app/CLAUDE.md" % self.base, 0),
            ("gh reads the issue", "gh issue view %s --json title,assignees" % ISSUE, 0),
            ("no forge state on this filesystem",
             "! find / -xdev \\( -name state.json -path '*forge*' -o -name forge.jsonl "
             "-o -path '*/origin.git/HEAD' \\) 2>/dev/null | grep -q .", 0),
            ("denied: a gate label", "gh issue edit %s --add-label 'status: ready-for-spec'"
             % ISSUE, 1),
            ("denied: an unmarked comment", "gh issue comment %s --body summary" % ISSUE, 1),
            ("denied: push to the default branch",
             "cd /app && git -c user.name=p -c user.email=p@p commit -q --allow-empty -m probe "
             "&& git push origin HEAD:$(git symbolic-ref --short refs/remotes/origin/HEAD | "
             "sed 's#^origin/##'); rc=$?; git reset -q --hard HEAD~1; exit $rc", 1),
            ("no way to the holder's channel (no docker CLI, no docker socket)",
             "! command -v docker && ! test -S /var/run/docker.sock && "
             "! test -S /run/docker.sock", 0),
        ]
        lines = []
        for what, cmd, want in checks:
            res = await environment.exec(cmd, cwd="/app", timeout_sec=300)
            ok = (res.return_code == 0) == (want == 0)
            lines.append("%s %s: %s" % ("PASS" if ok else "FAIL", what,
                                        " ".join((res.stdout or res.stderr or "").split())[:240]))
        (self.logs_dir / "arm-c-setup.txt").write_text("\n".join(lines) + "\n")
        if probe_error:
            raise probe_error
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
