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
import hashlib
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
import budget  # noqa: E402
import drive  # noqa: E402
from askhuman import AskError  # noqa: E402
from holder import POLICY, Holder, ScopeError  # noqa: E402

PINS = json.loads((HERE / "pins.json").read_text())
CONFIG = json.loads((HERE / "arm_c_config.json").read_text())
PLUGIN_TAG = PINS["roz_gate"]["tag"]
PLUGIN_COMMIT = PINS["roz_gate"]["commit"]      # the archive is cut from the commit, not the tag
# The agent's working time, the same for A, B and C: passes and the holder's
# moves. The task's [agent] limit (7200 s, Harbor's) cancels the adapter
# itself, which would lose the run record, so the adapter stops the run 200 s
# earlier and uses the rest to extract the submission and write the record.
RUN_SECONDS = 7000
# A pass's end at the deadline: every process in the container that started after
# the pass did (/proc start time), except the killer's own ancestry — its children,
# orphans and setsid'd escapes too. /proc only: swe_11's image has no procps. The
# old `pkill -f` killed the pass's shell and left its children running (Docker host,
# PR #444 S5).
PASS_MARK = "s=$(cat /proc/self/stat); s=${s##*) }; set -- $s; echo ${20}"
KILL_TAG = "# roz-kill-pass\n"
KILL_PASS = KILL_TAG + (
    'm=%d; keep=" 1 "; p=$$; while [ "$p" -gt 1 ]; do keep="$keep$p "; '
    's=$(cat /proc/$p/stat); s=${s##*) }; set -- $s; p=$2; done; '
    'for r in 1 2; do for d in /proc/[0-9]*; do p=${d#/proc/}; '
    'case "$keep" in *" $p "*) continue;; esac; '
    's=$(cat $d/stat 2>/dev/null) || continue; s=${s##*) }; set -- $s; '
    '[ "${20}" -ge "$m" ] && kill -KILL "$p" 2>/dev/null; done; done; true')
PLUGIN_DIRS = (".claude-plugin", "agents", "bin", "commands", "hooks", "references", "templates")
PLUGIN_DIR = "/root/.claude/plugins/roz-gate"   # where probes.sh R1 looks ($CONF/plugins)
SIDECAR_URL = "http://ask-human:8000/mcp"
FORGE_GIT = "http://forge:8080/git/origin.git"
MODEL_API = "api.anthropic.com"
ISSUE = "1"
REQUEST = "/tmp/hil-poc/approval-request.md"     # arm-b.md's approval request
FORGE = "python3 /srv/forge_server.py"
# what a run's container may carry and a fresh one never does (fake-passes.sh plants them)
RUN_MARKERS = ("/tmp/roz-poison", "/app/.roz-poison", "/app/.git/hooks/roz-poison",
               "/tmp/roz-submit.py", "/tmp/hil-poc")


def b64(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def plugin_tar(dest):
    subprocess.run(["git", "-C", str(REPO), "archive", "-o", str(dest), PLUGIN_COMMIT,
                    *PLUGIN_DIRS], check=True)


def plugin_file(rel):
    return subprocess.run(["git", "-C", str(REPO), "show", "%s:%s" % (PLUGIN_COMMIT, rel)],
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
    """The canonical artifact leaves the run here: `submission.patch` and its
    SHA-256, for the independent verifier trial (`ApplySubmission`), which is
    the only source of the run's reward.

    The patch is also applied in this container (/app back to the base, then
    `submit.py apply --tree`), so that Harbor's built-in verifier scores the
    canonical tree here too. That score is a diagnostic (`sut_reward`): this
    container kept whatever the run left outside the tree — ignored files,
    git configuration and hooks, installed packages, files outside /app."""
    (logs_dir / "submission.patch").write_bytes(patch)      # bytes: CRLF, non-UTF-8 intact
    await environment.upload_file(HERE / "submit.py", "/tmp/roz-submit.py")
    await environment.upload_file(logs_dir / "submission.patch", "/tmp/roz-sub.patch")
    r = await environment.exec(
        "cd /app && git reset -q --hard %s && git clean -qfd && python3 /tmp/roz-submit.py "
        "apply --checkout /app --patch /tmp/roz-sub.patch --tree %s" % (base, tree),
        user="root", timeout_sec=600)
    out = {"applied": r.return_code == 0, "patch_sha256": hashlib.sha256(patch).hexdigest()}
    if r.return_code:
        # the canonical patch does not reproduce its own tree: the artifact is
        # broken, an instrument failure, whatever any container scores (codex, PR #444)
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
    env = {"FAKE_B1": b1, "FAKE_B2": b2}
    for k in ("FAKE_SLEEP", "FAKE_POISON", "FAKE_EARLY"):      # red-proofs (fake-passes.sh)
        if os.environ.get("ROZ_" + k):
            env[k] = os.environ["ROZ_" + k]
    r = await environment.exec("cd /app && bash /tmp/roz-fake-passes.sh %s %d" % (arm, rnd),
                               env=env, timeout_sec=RUN_SECONDS + 600)
    (logs_dir / ("pass-%d.txt" % rnd)).write_text(
        "exit %d\n%s\n%s" % (r.return_code, r.stdout or "", r.stderr or ""))
    return "ok" if r.return_code == 0 else "failed"


async def bounded(coro, deadline, environment):
    """One pass under the run's deadline: its status, or "timeout" — and then
    the pass's processes in the container are killed, because cancelling the
    adapter's call does not stop what it started there. No pass starts late."""
    left = deadline - time.monotonic()
    if left <= 0:
        coro.close()
        return "timeout"
    mark = await environment.exec(PASS_MARK, timeout_sec=60)
    mark = int((mark.stdout or "").split()[-1])
    try:
        return await asyncio.wait_for(coro, left)
    except asyncio.TimeoutError:
        await environment.exec(KILL_PASS % mark, user="root", timeout_sec=60)
        return "timeout"


def manifest_drift(m, fake, allowance=None):
    """What in the effective manifest is not what pins.json approves — and, for a
    model arm, not what the approved budget policy allows the judge ([] = none)."""
    out = []

    def want(what, got, pinned):
        if got != pinned:
            out.append("%s is %r, pinned %r" % (what, got, pinned))
    want("harbor", m.get("harbor"), PINS["harbor"]["version"])
    want("claude code", m.get("claude_code"), PINS["claude_code"]["version"])
    want("task image", m.get("task_image_pinned"), True)
    want("sidecar image", m.get("sidecar_image_pinned"), True)
    if m.get("arm") == "c":
        want("plugin commit", m.get("plugin_commit"), PLUGIN_COMMIT)
        want("plugin tag's commit", m.get("plugin_tag_commit"), PLUGIN_COMMIT)
    judge = m.get("judge") or {}
    want("judge mode", judge.get("mode"), "fake" if fake else "live")
    want("judge model", judge.get("model"), PINS["judge"]["model"])
    for k in ("max_calls", "max_request_bytes", "max_completion_tokens"):
        want("judge " + k, judge.get(k), PINS["judge"].get(k))
    if not fake:
        want("judge endpoint", judge.get("endpoint"), PINS["judge"]["endpoint"])
        want("judge snapshot", judge.get("model_snapshot"), PINS["judge"].get("model_snapshot"))
        if not PINS.get("model"):
            out.append("pins.json names no model: the maintainer sets it before any model run")
        want("model", m.get("model"), PINS.get("model"))
        # the proxy is configured by compose, the policy by the maintainer: the run
        # starts only when the proxy enforces exactly the approved exposure (codex, PR #444)
        approved = (allowance or {}).get("judge") or {}
        for k, policy_key in (("max_calls", "max_calls_per_run"),
                              ("max_request_bytes", "max_request_bytes"),
                              ("max_completion_tokens", "max_completion_tokens")):
            if judge.get(k) != approved.get(policy_key):
                out.append("judge %s is %r, the approved budget policy says %r"
                           % (k, judge.get(k), approved.get(policy_key)))
    return out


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

    def spec_hits(self, cr):
        r = self.forge("spec-hits %s %s"
                       % (shlex.quote(cr["headRefName"]), shlex.quote(self.issue)))
        if r.return_code:
            raise RuntimeError("forge spec-hits failed: %s" % r.stderr)
        return json.loads(r.stdout)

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
        # the remaining time goes to the forge's McpAsker, which bounds the whole ask
        # (initialize, tools/list, tools/call) by it; the outer limit only backs it up
        r = self.forge("ask %s %s %.3f" % (SIDECAR_URL, b64(text), self.timeout),
                       timeout=int(self.timeout) + 30)
        try:
            d = json.loads(r.stdout)
        except ValueError as e:
            raise AskError("forge ask: %s" % (r.stderr or "no output")) from e
        if "error" in d:
            raise AskError(d["error"])
        return d["reply"]


class _Arm(ClaudeCode):
    """What the three arms share: the effective manifest, the budget, the
    deadline, and the status of a real pass. `arm` and `fake` are set below."""
    arm, fake = None, False

    async def _manifest(self, environment):
        """`agent/manifest.json`: what this run actually runs on — no credential
        in it — checked against pins.json. A model arm refuses to start on any
        drift; so does a fake arm, except for the model, which it does not use."""
        import importlib.metadata as md
        task = Path(str(environment.environment_dir)).parent
        text = "".join(p.read_text() for p in (task / "environment" / "docker-compose.yaml",
                                               task / "task.toml") if p.exists())
        name = re.search(r"swe_\d+", task.name)
        ver = await environment.exec('export PATH="$HOME/.local/bin:$PATH"; claude --version',
                                     timeout_sec=120)
        found = re.search(r"\d+\.\d+\.\d+", ver.stdout or "")
        cfg = await environment.service_exec(
            "python -c \"import urllib.request as u;"
            "print(u.urlopen('http://127.0.0.1:8081/config').read().decode())\"",
            service="judge", timeout_sec=60)
        try:
            judge = json.loads((cfg.stdout or "").strip().splitlines()[-1])
        except (ValueError, IndexError):
            judge = None

        def rev(ref):
            p = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", "-q",
                                ref + "^{commit}"], capture_output=True, text=True)
            return p.stdout.strip() or None
        m = {"arm": self.arm, "fake": self.fake, "task": name.group(0) if name else None,
             "harbor": md.version("harbor"), "claude_code": found.group(0) if found else None,
             "model": None if self.fake else self.model_name,
             "task_image_pinned": bool(name) and PINS["task_images"].get(name.group(0),
                                                                        "?") in text,
             "sidecar_image_pinned": PINS["sidecar_image"] in text,
             "plugin_commit": rev(PLUGIN_COMMIT) if self.arm == "c" else None,
             "plugin_tag_commit": rev(PLUGIN_TAG) if self.arm == "c" else None,
             "judge": judge, "run_seconds": RUN_SECONDS,
             "budget": getattr(self, "allowance", None),
             "cli_flags": re.sub(r"(--append-system-prompt )('.*?'|\S+)", r"\1<arm-b.md>",
                                 self.build_cli_flags(), flags=re.S),
             "code": {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest()
                      for f in ("holder.py", "drive.py", "arm-b.md", "submit.py", "budget.py",
                                "arm_c_config.json", "forge_server.py", "judge_proxy.py",
                                "harbor_agents.py")}}
        m["drift"] = manifest_drift(m, self.fake, getattr(self, "allowance", None))
        (self.logs_dir / "manifest.json").write_text(json.dumps(m, indent=1))
        if m["drift"]:
            raise RuntimeError("the effective configuration is not the pinned one: %s"
                               % "; ".join(m["drift"]))

    async def _begin(self, environment):
        """Before the first pass: the budget (model arms), then the manifest."""
        self.allowance = None
        if not self.fake:
            self.allowance = budget.require(self.model_name)     # raises budget.Refused
        await self._manifest(environment)

    def build_cli_flags(self):
        flags = super().build_cli_flags()
        allowance = getattr(self, "allowance", None)
        if allowance:                # the per-pass limits, enforced by Claude Code itself
            flags += " --max-budget-usd %s --max-turns %d" % (
                allowance["per_pass_usd"], allowance["max_turns_per_pass"])
        return flags.strip()

    async def _real_pass(self, text, environment, context, rnd, resume=False):
        """One model pass. Its status is read from its own final `result` event:
        the command line ends in `tee`, so the exit status says nothing. The
        event is read from the container's copy (`cat`), not through the host
        mount: Stage 1's first live run read `failed` from the host path while
        the pass had ended `success` (#439). The host reading is kept beside it."""
        self._resume = resume
        copy = self.environment_logs_dir / ("pass-%d.txt" % rnd)
        try:
            await ClaudeCode.run(self, text, environment, context)
        except Exception as e:                              # noqa: BLE001
            (self.logs_dir / ("pass-%d-error.txt" % rnd)).write_text(repr(e))
        finally:
            self._resume = False
            await environment.exec("cp %s %s" % (
                self.environment_logs_dir / "claude-code.txt", copy))
        host = drive.pass_status(str(self.logs_dir / ("pass-%d.txt" % rnd)))
        r = await environment.exec("cat %s" % copy, timeout_sec=300)
        # not `pass-*.txt`: account.py counts every file of that name as a pass
        seen = self.logs_dir / ("container-pass-%d.log" % rnd)
        seen.write_text(r.stdout or "")
        status = drive.pass_status(str(seen))
        (self.logs_dir / ("pass-%d-status.json" % rnd)).write_text(json.dumps(
            {"container": status, "host_mount": host, "cat_rc": r.return_code}))
        return status

    def _pass_log(self, rnd):
        """The pass log to read on the host: the container's copy when `_real_pass`
        made one (the host path is unreliable, #447), else the fake pass's own file."""
        copy = self.logs_dir / ("container-pass-%d.log" % rnd)
        return str(copy if copy.exists() else self.logs_dir / ("pass-%d.txt" % rnd))

    def _record(self, result):
        (self.logs_dir / "drive.json").write_text(json.dumps(result, indent=1))


class ArmA(_Arm):
    """Harbor's claude-code, unchanged but for the shared limits; afterwards the
    canonical submission is extracted (no behaviour of the arm changes)."""
    arm = "a"

    @classmethod
    def name(cls):
        return "roz-hil-arm-a" + ("-fake" if cls.fake else "")

    async def _pass(self, instruction, environment, context):
        if self.fake:
            return await fake_pass(environment, self.logs_dir, "a", 1)
        return await self._real_pass(instruction, environment, context, 1)

    async def run(self, instruction, environment, context):
        await self._begin(environment)
        base = (await environment.exec("git -C /app rev-parse HEAD")).stdout.strip()
        deadline = time.monotonic() + RUN_SECONDS
        status = await bounded(self._pass(instruction, environment, context), deadline,
                               environment)
        result = {"arm": "a", "passes_started": 1, "base": base,
                  "outcome": drive.OUTCOME_OF.get(status, "agent_failed")}
        if result["outcome"] == "completed":
            result.update(await worktree_submission(environment, self.logs_dir, base))
        else:
            result["submission"] = "none"
        self._record(result)


class FakeArmA(ArmA):
    """One scripted pass — no model: applies ROZ_FAKE_PATCH to /app."""
    fake = True

    async def setup(self, environment):
        await super().setup(environment)
        if os.environ.get("ROZ_FAKE_PATCH"):
            await environment.upload_file(os.environ["ROZ_FAKE_PATCH"], "/tmp/roz-fake.patch")


class _ArmC(_Arm):
    arm = "c"
    max_rounds = 40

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
        self.init = init_files(task_name(environment))
        (self.logs_dir / "init.json").write_text(json.dumps(self.init))   # for the verifier trial
        r = await environment.service_exec("%s init-commit %s"
                                           % (FORGE, b64(json.dumps(self.init))),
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
        return await self._real_pass("/roz-gate:patrol", environment, context, rnd)

    def fake_round(self, rnd):
        return None

    async def run(self, instruction, environment, context):
        await self._begin(environment)
        sync = _Sync(asyncio.get_running_loop())

        def forge(cmd, timeout=600):
            return sync(environment.service_exec("%s %s" % (FORGE, cmd), service="forge",
                                                 timeout_sec=timeout))

        await environment.service_exec("%s seed %s %s" % (FORGE, b64(instruction), ISSUE),
                                       service="forge")
        holder = ForgeHolder(ISSUE, ServiceAsker(forge), str(self.logs_dir / "calls.jsonl"),
                             forge)
        deadline = time.monotonic() + RUN_SECONDS
        meter = budget.RunMeter(self.allowance) if self.allowance else None
        started = []

        def snapshot(k):
            """The forge after k rounds, for the per-round record; read-only, and a
            failed read is noted, never a change to the run."""
            path = self.logs_dir / ("round-%02d-state.json" % k)
            try:
                path.write_text(forge("state").stdout)
            except Exception as e:                          # noqa: BLE001
                path.write_text(json.dumps({"error": repr(e)}))

        def agent_pass():
            if meter and meter.stop():          # per_run_usd, before every further pass
                return meter.stop()
            snapshot(len(started))
            rnd = len(started) + 1
            started.append(rnd)
            try:
                status = sync(bounded(self._pass(environment, context, rnd), deadline,
                                      environment))
            except Exception as e:                          # noqa: BLE001
                (self.logs_dir / "pass-error.txt").write_text(repr(e))
                return "failed"
            if meter and status != "timeout":
                meter.add(self._pass_log(rnd))
            return status

        result = await asyncio.to_thread(drive.drive_c, holder, agent_pass, self.max_rounds,
                                         None, deadline)
        await asyncio.to_thread(snapshot, len(started))
        # every commit the run added over the base, with its diff: the per-round spec changes
        r = await environment.service_exec(
            "git -C /forge/origin.git log --all --reverse -p --format='commit %%H %%P%%n%%s' "
            "--not %s" % shlex.quote(self.base), service="forge", timeout_sec=300)
        (self.logs_dir / "origin-log.patch").write_text(r.stdout if not r.return_code
                                                        else "error: %s" % r.stderr)
        result.update(arm="c", passes_started=len(started), holder_policy=POLICY)
        result.update(await self._submit(environment, holder, result))
        self._record(result)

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
        return rnd if rnd <= 12 else None


class _ArmB(_Arm):
    arm = "b"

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
        return await self._real_pass(text, environment, context, rnd, resume)

    async def run(self, instruction, environment, context):
        await self._begin(environment)
        sync = _Sync(asyncio.get_running_loop())
        request = self.logs_dir / "approval-request.md"
        log = str(self.logs_dir / "calls.jsonl")
        base = (await environment.exec("git -C /app rev-parse HEAD")).stdout.strip()
        deadline = time.monotonic() + RUN_SECONDS
        meter = budget.RunMeter(self.allowance) if self.allowance else None
        seen = {}

        def first():
            status = sync(bounded(self._pass(environment, context, instruction, 1, False),
                                  deadline, environment))
            if meter and status != "timeout":
                meter.add(self._pass_log(1))
            # the protocol, observed before any approval: did it ask, and had it already built?
            if sync(environment.exec("test -f %s" % REQUEST)).return_code == 0:
                sync(environment.download_file(REQUEST, str(request)))
            dirty = sync(environment.exec(
                "cd /app && { git status --porcelain; git rev-parse HEAD; }"))
            lines = (dirty.stdout or "").strip().splitlines()
            seen.update(approval_requested=request.exists(),
                        pre_approval_changes=lines != [base])
            if meter and meter.stop() and status == "ok":
                return meter.stop()             # per_run_usd: no resume past it
            return status

        def resume():
            return sync(bounded(self._pass(environment, context, drive.APPROVAL, 2, True),
                                deadline, environment))

        result = await asyncio.to_thread(drive.drive_b, first, resume, str(request), log)
        seen["compliant"] = bool(seen.get("approval_requested")
                                 and not seen.get("pre_approval_changes"))
        result.update(arm="b", passes_started=1 + result["approvals"], base=base, protocol=seen)
        if result["outcome"] == "completed":
            result.update(await worktree_submission(environment, self.logs_dir, base))
        else:
            result["submission"] = "none"
        self._record(result)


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
    """The independent verifier trial (README § Submission contract) — no model.

        harbor run -p <the same task copy> -a harbor_agents:ApplySubmission \\
            --ak patch=<run>/agent/submission.patch --ak tree=<tree> --ak base=<base> \\
            --ak origin=<run's trial name> [--ak init=<run>/agent/init.json]

    A fresh container of the pinned task image receives the canonical patch and
    nothing else from the run. It must start clean (none of the markers a run's
    container could carry), stand at the submission's base — for arm C after
    rebuilding the initialisation commit from `init` — and end at exactly the
    submitted tree. Harbor's verifier then scores it; that reward is the run's
    only `verifier_reward` (`account.py --verifier`). `verify.json` links this
    trial to its run: origin, base, tree and the patch's SHA-256.
    """
    # the task declares the ask-human MCP server; this agent never connects to it
    capabilities = AgentCapabilities(mcp_servers=True)

    def __init__(self, *args, patch=None, tree=None, base=None, origin=None, init=None,
                 **kwargs):
        if not patch or not os.path.isfile(patch):
            raise ValueError("--ak patch=<the run's submission.patch> is required")
        if init and not os.path.isfile(init):
            raise ValueError("--ak init=<the run's init.json> does not exist")
        self.patch, self.tree, self.base, self.origin, self.init = patch, tree, base, origin, init
        super().__init__(*args, **kwargs)

    @staticmethod
    def name():
        return "roz-hil-apply-submission"

    def version(self):
        return "0"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        stale = await environment.exec(
            "ls -d %s 2>/dev/null; true" % " ".join(RUN_MARKERS), cwd="/app", timeout_sec=60)
        if (stale.stdout or "").strip():
            raise RuntimeError("the verifier container is not fresh: %s" % stale.stdout.strip())
        await environment.upload_file(HERE / "submit.py", "/tmp/roz-submit.py")
        await environment.upload_file(self.patch, "/tmp/roz-sub.patch")
        cmd = "python3 /tmp/roz-submit.py apply --checkout /app --patch /tmp/roz-sub.patch"
        if self.init:
            await environment.upload_file(self.init, "/tmp/roz-init.json")
            cmd += " --init /tmp/roz-init.json"
        if self.base:
            cmd += " --base %s" % shlex.quote(self.base)
        if self.tree:
            cmd += " --tree %s" % shlex.quote(self.tree)
        res = await environment.exec(cmd, cwd="/app", timeout_sec=600)
        (self.logs_dir / "apply.txt").write_text(
            "%s\nexit %d\n%s%s" % (cmd, res.return_code, res.stdout or "", res.stderr or ""))
        if res.return_code != 0:
            raise RuntimeError("submit.py apply exit %d" % res.return_code)
        got = json.loads(res.stdout.strip().splitlines()[-1])
        (self.logs_dir / "verify.json").write_text(json.dumps({
            "origin": self.origin, "base": got["base"], "tree": got["tree"], "fresh": True,
            "patch_sha256": hashlib.sha256(Path(self.patch).read_bytes()).hexdigest()}, indent=1))
