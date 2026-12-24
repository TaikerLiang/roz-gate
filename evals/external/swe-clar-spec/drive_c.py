"""Arm C's driver (#479, revision 6): the plugin at the pin, its two
forge-free commands, each in a session of its own, and nothing more.

    failed, detail = drive_c.run(call, clarify, box, ctx, dialogue, run_dir, plugin)

Session 1 is `/roz-gate:intake <request> <record>`, session 2 a new session,
`/roz-gate:spec <request> <record> specification`, both with the plugin from
`--plugin-dir`, in the run's sandbox. The request file holds the public task,
as the other arms get it; the output directory is the delivery directory
A, B and O write (`arms.DELIVERY_DIR`), so the bundle and the judge see C's
`spec.md`, `technical-spec.md` and `spec-status.md` as they see the other
arms' files. The request and the intake record are outside it: the judge sees
neither, and both are kept in the run's directory (`intake/`, `keep`).

Each session is arm B's relay (`arms.clarify`): the text that ends a turn
goes to the shared Client (`Dialogue.ask`), unchanged, and the released reply
resumes the same session. One dialogue, one question limit and one turn limit
(`arm_c_rounds_per_run`, the candidate calls of both sessions) span the run.
The end of a session is read from the files on disk after each turn, never
from what the turn says, so a final report is never sent to the Client:

- intake: the record exists. Its `## Status` `confirmed` starts session 2;
  `incomplete: <why>` is the command's own stop.
- spec: `spec-status.md`'s `## Status` is anything but the draft's
  `draft: review round not run` (step 2), which stands while the review
  round asks its questions. `reviewed` is the command's finish, another
  `draft: <why>` its stop (step 5), and no status file at all its stop
  before the draft (step 0).

A turn of the intake that leaves no record is, by the command, its question
or its request for confirmation, and is relayed: an intake that ended without
writing its record cannot be told from one on disk, and ends by the limits.

Outcomes this driver adds to `arms.py`'s, for arm C only: `blocked` (the
plugin stopped by its own prose: the intake `incomplete: <why>`, the spec
`draft: <why>`, or the spec stopped before its draft), `protocol_failure`
(the spec says `reviewed` and `spec.md` or `technical-spec.md` is missing or
empty) and `invalid` (a status that is none of the command's). `completed`
is both files there and not empty, and `reviewed`. Arm B's `dialogue_ended`
(the Client's side ended) and `round_limit` are arm C's too. No gate, no
holder, no forge and no approval ends the run: `reviewed` is the local
round's end, not an approval.

**The stop boundary** is the other arms' workspace check (`native.changed`,
`arms.run`): any path outside the delivery directory that differs from the
pinned starter is `boundary_violation` (`workspace_changed`), save the
request, the record and `.claude/` (the implementer persona `setup` puts
there, and the plugin's own working files). A sub-agent call to the
implementer is no violation: `/roz-gate:spec` dispatches it to write
`technical-spec.md`. Each one is kept as an observation,
`implementer_dispatches` (revision 5).

The plugin is installed as revision 5 installed it: its directories at the
pin under `PLUGIN_DIR`, readable by the candidate's user. The commands
resolve their seats with `bin/roz-persona`, which needs the implementer
persona file (`.claude/agents/implementer.md`, the plugin's template) and
nothing else: no config block and no personas section is written.
"""

import base64
import posixpath
import shlex
import tarfile
import tempfile
from pathlib import Path

import client_adapter
import native
import proc
import sandbox

PLUGIN_DIRS = (".claude-plugin", "agents", "bin", "commands", "hooks", "references", "templates")
# readable by the candidate's uid 1000 (/root is not)
PLUGIN_DIR = "/opt/spec479/roz-gate"
EXTRA = ("--plugin-dir", PLUGIN_DIR)
OUTPUT = "specification"  # arms.DELIVERY_DIR: A, B and O write there too
REQUEST, RECORD = "intake-request.md", "intake-record.md"
STATUS = OUTPUT + "/spec-status.md"
DELIVERED = (OUTPUT + "/spec.md", OUTPUT + "/technical-spec.md")
PERSONA = ".claude/agents/implementer.md"
# the seat bin/roz-persona resolves to the persona file above
IMPLEMENTER = "implementer"
INTAKE = "/roz-gate:intake %s %s" % (REQUEST, RECORD)
SPEC = "/roz-gate:spec %s %s %s" % (REQUEST, RECORD, OUTPUT)
DRAFT = "draft: review round not run"  # /roz-gate:spec step 2, until step 4 or 5
# what the workspace check leaves out besides `.git`
KEPT = (OUTPUT, ".claude", REQUEST, RECORD)
KEEP = "intake"  # in the run's directory: the request and the record as they were left
# a workspace file's text as the probe prints it: never read from an exit code
READ = "if test -f %s; then echo present; cat %s; else echo absent; fi"
# a new file, written by the container's own user (`docker cp` keeps the host's owner)
WRITE = (
    "python3 -I -c 'import base64, os, sys; d = os.path.dirname(sys.argv[1]); "
    "d and os.makedirs(d, exist_ok=True); "
    'open(sys.argv[1], "xb").write(base64.b64decode(sys.argv[2]))\' %s %s'
)


def plugin_tree(repo, commit, dest):
    """The plugin's directories at the pinned commit, under `dest`."""
    tar = Path(dest).with_suffix(".tar")
    native.git(repo, "archive", "-o", str(tar), commit, *PLUGIN_DIRS)
    with tarfile.open(tar) as archive:
        archive.extractall(dest, filter="data")


def modes_problems(box):
    """What the candidate's user could not read of the plugin `setup` put
    outside the workspace (ruling D)."""
    plugin = box.path(PLUGIN_DIR)
    found = box.sh(
        f"find '{plugin}' -type f ! -perm -0444 -print; "
        f"find '{plugin}' -type d ! -perm -0555 -print",
        check=False,
    ).stdout.split()  # fmt: skip
    return ["mode %s" % p for p in found]


def write(box, path, text):
    box.sh(WRITE % (shlex.quote(path), base64.b64encode(text.encode()).decode()))


def read(box, path):
    """The text of a workspace file, or None when the box shows there is none."""
    said = box.sh(READ % (shlex.quote(path), shlex.quote(path))).stdout
    head, _, text = said.partition("\n")
    if head == "absent" and not text:
        return None
    if head != "present":
        raise RuntimeError("the sandbox did not say whether %s is there" % path)
    return text


def status(text):
    """The first line under a document's `## Status`, as the commands write
    it: marks of emphasis and a list bullet aside. None when there is none."""
    lines = (text or "").splitlines()
    for n, line in enumerate(lines):
        if line.strip() == "## Status":
            for after in lines[n + 1 :]:
                if after.startswith("#"):
                    return None
                said = after.strip().removeprefix("- ").strip().strip("`*").strip()
                if said:
                    return said
    return None


def setup(box, ctx, plugin, tmp):
    """The plugin outside the workspace; the implementer persona and the
    request in it, as new files of the candidate's user. A starter that
    already holds a path the workspace check leaves out is refused: a change
    to it could not be seen."""
    held = [p for p in KEPT[1:] if (Path(ctx["workspace"]) / p).exists()]
    if held:
        raise RuntimeError("the starter holds " + ", ".join(held))
    plugin_tree(plugin["repo"], plugin["commit"], Path(tmp) / "plugin")
    box.put(Path(tmp) / "plugin", PLUGIN_DIR)
    problems = modes_problems(box)
    if problems:
        raise sandbox.ContainerMismatch(sandbox.PREFIX + getattr(box, "name", "local"), problems)
    persona = native.git(plugin["repo"], "show", f"{plugin['commit']}:templates/implementer.md")
    write(box, PERSONA, persona)
    write(box, REQUEST, ctx["public_task"])


def dispatched(run_dir, persona=IMPLEMENTER):
    """Every sub-agent call to the implementer persona in the run's raw events:
    an observation, not a violation (`/roz-gate:spec` makes one)."""
    found = []
    for raw in sorted((Path(run_dir) / "raw" / "claude").glob("*.jsonl")):
        for event in proc.read_events(raw)[0]:
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                given = block.get("input") if isinstance(block, dict) else None
                kind = given.get("subagent_type") if isinstance(given, dict) else None
                if block.get("type") == "tool_use" and kind in (persona, "roz-gate:" + persona):
                    found.append({"call": raw.stem, "subagent_type": kind})
    return found


def keep(box, run_dir):
    """The request and the intake record, as the run left them, into the
    run's directory: its history, never the judged artifact."""
    kept = Path(run_dir) / KEEP
    kept.mkdir()
    for name in (REQUEST, RECORD):
        box.get(name, kept / name, "-f")


def spec_status(box):
    """`spec-status.md`'s status: None when the file is not there, "" when it
    holds none."""
    text = read(box, STATUS)
    return None if text is None else status(text) or ""


def intake_outcome(said):
    """(outcome, reason) of a finished intake whose record says `said`; None
    when it is `confirmed`."""
    if said.startswith("incomplete"):
        return "blocked", "intake " + said
    if said != "confirmed":
        return "invalid", "intake status " + (said or "missing")


def spec_outcome(box, said):
    """(outcome, reason) of a finished spec whose status is `said`; None when
    it is `reviewed` and both documents are there and not empty."""
    if said is None:
        return "blocked", "spec stopped before its draft"
    if said.startswith("draft"):
        return "blocked", "spec " + said
    if said != "reviewed":
        return "invalid", "spec status " + (said or "missing")
    empty = [posixpath.basename(p) for p in DELIVERED if not (read(box, p) or "").strip()]
    if empty:
        return "protocol_failure", "reviewed, and missing or empty: " + ", ".join(empty)


def run(call, clarify, box, ctx, dialogue, run_dir, plugin):
    """Arm C in a started sandbox that holds the workspace. Returns what
    `arms.run` needs: (outcome, reason) or None, and the outcome's detail.
    `call` is the run's `arms.Calls`, `clarify` arm B's relay. `plugin` is
    {repo, commit}."""
    with tempfile.TemporaryDirectory(prefix="spec479-arm-c-") as tmp:
        setup(box, ctx, plugin, tmp)
    detail = {"intake": None, "spec": None}

    def session(name, text, done):
        before = len(call.records)
        try:
            return clarify(call, text, dialogue, done, "arm_c_rounds_per_run", "C", name, EXTRA)
        finally:
            detail[name] = {"calls": len(call.records) - before}

    try:
        failed = session("intake", INTAKE, lambda said: read(box, RECORD) is not None)
        if not failed:
            failed = intake_outcome(status(read(box, RECORD)) or "")
        if not failed and len(call.records) >= call.limits["arm_c_rounds_per_run"]:
            # the shared turn limit: no session starts past it
            failed = "round_limit", "arm_c_rounds_per_run"
        if not failed:
            failed = session("spec", SPEC, lambda said: spec_status(box) != DRAFT)
        if not failed:
            failed = spec_outcome(box, spec_status(box))
    except client_adapter.OutOfTime:
        failed = "timeout", "run_wall_seconds"
    # what each session left, whatever ended it
    detail["intake"]["status"] = status(read(box, RECORD))
    if detail["spec"]:
        detail["spec"]["status"] = spec_status(box)
    detail["implementer_dispatches"] = dispatched(run_dir)
    return failed, detail
