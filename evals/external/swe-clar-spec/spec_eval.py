#!/usr/bin/env python3
"""SWE-Clar specification-artifact pilot: preflight and entry points (#479).

    python3 spec_eval.py check --manifest manifest.json      # model-free preflight
    python3 spec_eval.py freeze --manifest manifest.json     # the protocol freeze
    python3 spec_eval.py generate --manifest manifest.json --upstream <checkout> --out <dir>
    python3 spec_eval.py judge --manifest manifest.json --upstream <checkout> --out <dir> \
        --run-dir <dir>/runs/<run id>
    python3 spec_eval.py ledger --manifest manifest.json --out <dir>    # model-free
    python3 spec_eval.py history --manifest manifest.json --out <dir> [--run <id>]  # model-free
    python3 spec_eval.py export --manifest manifest.json --out <dir> --to <new dir> [--run <id>]
        # Langfuse payload files, model-free, sent nowhere
    python3 spec_eval.py report --manifest manifest.json --out <dir> --upstream <checkout> \
        [--to <new file>]  # model-free

`generate` and `judge` call a model, in containers. Both refuse unless the
execution manifest freeze stands (`refusal`); as the manifest is committed,
both refuse.

`check` calls no model. It verifies the frozen files' hashes, the limits' hash,
the plugin and upstream pins, the approved task selection and the schedule that
follows from it, and that both CLIs are installed. It then says whether
`generate` would be refused, and why.

There are two freezes. The **protocol freeze** is what `freeze` writes and
`check` verifies: the task selection with its judgment scope, the schedule, the
frozen files and the limits, at the manifest's `protocol_revision`, and one
`protocol_digest` over all of them. The **execution manifest freeze** is the
maintainer's approval to run, after the live preflight; it is recorded in the
manifest's `execution_freeze` with the two digests it approves (the protocol's,
and the runtime configuration's: model ids, reasoning settings, CLI versions),
and no command here sets it. An approval never survives a change of either:
`freeze` refuses while any approval stands, and `generate` refuses an approval
whose digests are not the ones the current files and manifest give.

`generate` runs the same checks and the refusal (`refusal`): it does not start
while the execution manifest freeze is not established or its `approved_by`
is empty, the limits' `approved_by` is empty, a limit has no value, a model is not confirmed by the
live preflight, or a container setting (image, CLI, network, the name of the
credential variable) has no value. `judge` refuses on the same grounds.

Past the refusal, `generate` runs the schedule in its frozen order, one run
at a time, each in a container of its own (`prepare`, `arms.run`). A run
that is sealed is never run again, and it is verified before it is passed
over (`standing`): changed since its seal, generated under another protocol
or runtime configuration, or recording an integrity violation, it stops the
schedule. A directory that exists unsealed stops it
too. `--run` may name only the next run that is not sealed.
`judge` judges one sealed run once, in a new directory (`judge.py`). Neither
has a switch for a scripted CLI or for `sandbox.Local`: the tests reach the
pipeline by importing `arms` and `judge`, never through these two commands.

Every file a manifest names is read from the manifest's own directory.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from pathlib import Path

import arms
import bundle
import cli_claude
import cli_codex
import client_adapter
import history
import judge
import langfuse_payloads
import ledger
import proc
import report
import sandbox
import task_context

REPO = Path(__file__).resolve().parents[3]
SHA1 = re.compile(r"[0-9a-f]{40}")
# what a judgment-scope entry may be, and how its behaviour is then judged: one
# the authoritative requirement leaves undefined is excluded from ground-truth
# correctness; one it defines, but another source leaves open, is judged
# normally and only recorded
KINDS = {"undefined_behaviour": "excluded", "known_tension": "normal"}
# what the manifest must say of each role's container before anything runs
CONTAINER = {
    "candidate": ("images", "cli", "extra_args", "network", "allow", "credential_env"),
    "evaluator": ("image", "cli", "network", "allow", "credential_env"),
}
# under --out, written by hand: the cleanup.json files whose leftovers were removed
RESOLVED = "cleanup-resolved.json"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def limits_sha256(limits):
    """The limits file's hash with `approved_by` left out: approval is the one
    change allowed after the freeze."""
    return hashlib.sha256(
        canonical({k: v for k, v in limits.items() if k != "approved_by"})
    ).hexdigest()


def schedule(seed, tasks, arms, reps):
    """Task x repetition blocks in an order fixed by sha256 of the seed; inside
    a block, the arms in an order that also comes from the seed. No PRNG, only
    sha256, so any implementation reproduces it. `arms` is one list for every
    task, or each task's own list by its id (revision 8: a task the selection
    gives its own arms runs those only)."""

    def h(*parts):
        return hashlib.sha256(":".join([seed, *map(str, parts)]).encode()).hexdigest()

    blocks = sorted(
        ((t, r) for t in tasks for r in range(1, reps + 1)), key=lambda b: h("block", *b)
    )
    out = []
    for n, (task, rep) in enumerate(blocks, 1):
        own = arms[task] if isinstance(arms, dict) else arms
        for arm in sorted(own, key=lambda a: h("arm", task, rep, a)):
            pos = len(out) + 1
            out.append(
                {
                    "pos": pos,
                    "block": n,
                    "task": task,
                    "rep": rep,
                    "arm": arm,
                    "run_id": f"{pos:02d}-{task}-{arm}-r{rep}",
                }
            )
    return out


def planned(manifest, selection):
    d = manifest["design"]
    tasks = [t["id"] for t in selection["tasks"]]
    arms = {t["id"]: t.get("arms", d["arms"]) for t in selection["tasks"]}
    return schedule(d["seed"], tasks, arms, d["repetitions"])


def protocol_digest(manifest, base):
    """One sha256 over everything the protocol freeze fixes, computed from the
    files as they are now: the revision, the pins, the task selection, the
    schedule that follows from it, every frozen file, the limits (without
    `approved_by`) and, revision 9, the runs the execution freeze carries
    from an earlier revision with the digests recorded for them, and,
    revision 12, the runs it sets aside (`set_aside`).
    An execution approval names this digest, so it cannot outlive a change."""
    d = manifest["design"]
    path = base / d["task_selection"]["file"]
    selection = json.loads(path.read_text()) if path.exists() else None
    limits = json.loads((base / manifest["limits"]["file"]).read_text())
    fixed = {
        "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],
        "pins": manifest["pins"],
        "task_selection": sha256(path) if selection else None,
        "schedule": planned(manifest, selection) if selection else None,
        "frozen_files": {name: sha256(base / name) for name in manifest["frozen_files"]},
        "limits": limits_sha256(limits),
        "carries": [
            {k: c[k] for k in ("protocol_revision", "protocol_digest", "runtime_digest", "runs")}
            for c in manifest.get("execution_freeze", {}).get("carries", [])
        ],
        "set_aside": sorted(set_aside(manifest)),
    }
    return hashlib.sha256(canonical(fixed)).hexdigest()


def runtime_digest(manifest):
    """One sha256 over the runtime configuration a run would use: each role's
    CLI, model id and reasoning setting, both CLI versions, and the containers
    (images, CLI locations, networks, the names of the credential variables),
    as the manifest records them. An execution approval names it beside the
    protocol digest, so it does not outlive a change of any of them."""
    fixed = {
        "models": {
            role: {k: manifest["models"][role][k] for k in ("cli", "model_id", "reasoning")}
            for role in ("candidate", "evaluator")
        },
        "cli": {name: manifest["cli"][name]["version"] for name in ("claude", "codex")},
        "containers": {
            role: {k: manifest["containers"][role][k] for k in keys}
            for role, keys in CONTAINER.items()
        },
    }
    return hashlib.sha256(canonical(fixed)).hexdigest()


def frozen_problems(manifest, base):
    problems = []
    for name, digest in manifest["frozen_files"].items():
        if sha256(base / name) != digest:
            problems.append(f"{name} changed since the freeze")
    limits = json.loads((base / manifest["limits"]["file"]).read_text())
    if limits_sha256(limits) != manifest["limits"]["sha256_without_approved_by"]:
        problems.append("limits changed since the freeze (beyond approved_by)")
    return problems, limits


def scope_problems(selection, name):
    """The judgment scope is declared before any run: each entry concerns one
    behaviour in one requirement unit of a selected task, and says which, of
    what kind, how it is judged (the one way its kind allows), and why."""
    scope = selection.get("judgment_scope")
    if not isinstance(scope, list):
        return [f"{name} has no judgment_scope list"]
    ids = {t["id"] for t in selection["tasks"]}
    problems = []
    for n, entry in enumerate(scope, 1):
        where = f"{name} judgment_scope entry {n}"
        if entry.get("task") not in ids:
            problems.append(f"{where} does not name a selected task")
        if entry.get("kind") not in KINDS:
            problems.append(f"{where} has a kind outside {', '.join(KINDS)}")
        elif entry.get("judgment") != KINDS[entry["kind"]]:
            problems.append(f"{where} is not judged as its kind is: {KINDS[entry['kind']]}")
        for k in ("unit", "scope", "reason"):
            if not (isinstance(entry.get(k), str) and entry[k].strip()):
                problems.append(f"{where} has no {k}")
    return problems


def selection_problems(manifest, base):
    """The task selection is the maintainer's: it must exist, carry his
    approval, name the pinned upstream and the planned number of distinct
    tasks, and be the one the manifest and its schedule were frozen over."""
    d = manifest["design"]
    name = d["task_selection"]["file"]
    path = base / name
    if not path.exists():
        return [f"{name} is absent: the task selection has not been approved"]
    selection = json.loads(path.read_text())
    if not selection.get("approved_by"):
        return [f"{name} has no approved_by: the task selection has not been approved"]
    problems = []
    ids = [t["id"] for t in selection["tasks"]]
    if len(ids) != d["tasks_count"] or len(set(ids)) != len(ids):
        problems.append(f"{name} does not name {d['tasks_count']} distinct tasks")
    for t in selection["tasks"]:
        own = t.get("arms", d["arms"])
        if not own or len(set(own)) != len(own) or not set(own) <= set(d["arms"]):
            problems.append(f"{name} gives {t['id']} arms that are not the design's")
    if selection.get("upstream_commit") != manifest["pins"]["upstream"]["commit"]:
        problems.append(f"{name} is not at the pinned upstream commit")
    problems += scope_problems(selection, name)
    if sha256(path) != d["task_selection"]["sha256"]:
        problems.append(f"{name} is not the selection the manifest was frozen over (run freeze)")
    plan = planned(manifest, selection)
    if hashlib.sha256(canonical(plan)).hexdigest() != d["schedule_sha256"]:
        problems.append("schedule does not reproduce from the seed and the task selection")
    if d["schedule"] != [e["run_id"] for e in plan]:
        problems.append("recorded schedule is not the one the seed and the task selection give")
    return problems


def pin_problems(manifest):
    """The plugin pin is a commit of this repository whose plugin.json carries
    the pinned version (needs the history: not a shallow clone). The upstream
    pin is a full commit id; its checkout is verified where it is first used."""
    problems = []
    plugin, upstream = manifest["pins"]["plugin"], manifest["pins"]["upstream"]
    for name, pin in (("plugin", plugin), ("upstream", upstream)):
        if not SHA1.fullmatch(pin["commit"]):
            problems.append(f"{name} pin is not a full commit id")
    shown = subprocess.run(
        ["git", "-C", str(REPO), "show", plugin["commit"] + ":.claude-plugin/plugin.json"],
        capture_output=True,
        text=True,
    )
    if shown.returncode != 0:
        problems.append("plugin pin is not a commit of this repository")
    elif json.loads(shown.stdout)["version"] != plugin["version"]:
        problems.append("plugin pin's commit does not carry the pinned version")
    return problems


def cli_versions(cli):
    """Each CLI's installed `--version` line, None when it is not installed."""
    return {name: proc.cli_version(argv, proc.child_env()) for name, argv in cli.items()}


def verify(manifest_path, cli):
    """The protocol freeze's problems. A CLI that is not installed is one; a CLI
    at another version than the manifest records is not (hosts update): it is
    a reason `generate` refuses, until an execution manifest freeze pins it."""
    manifest = json.loads(manifest_path.read_text())
    base = manifest_path.parent
    problems, limits = frozen_problems(manifest, base)
    problems += selection_problems(manifest, base)
    problems += pin_problems(manifest)
    digest = protocol_digest(manifest, base)
    # what no check above names: a revision raised, or a file list changed, with no freeze
    if not problems and digest != manifest["protocol_freeze"]["protocol_digest"]:
        problems.append("protocol digest is not the frozen one (run freeze)")
    versions = cli_versions(cli)
    problems += [f"{name} CLI is not installed" for name, v in versions.items() if v is None]
    return manifest, problems, limits, versions, digest


def refusal(manifest, limits, versions, digest):
    """Why `generate` may not start, as a list; empty when it may. Nothing here
    is approved by being merged: the maintainer sets `approved_by`, and the
    live preflight confirms each model."""
    reasons = []
    execution = manifest["execution_freeze"]
    if execution["state"] != "established":
        reasons.append("execution manifest freeze is not established")
    else:
        # established and not yet approved is its own reason: the digests it
        # names are still checked, so an approval would hold for these files
        if not execution["approved_by"]:
            reasons.append("execution manifest freeze is not approved: approved_by is empty")
        if execution["protocol_revision"] != manifest["protocol_freeze"]["protocol_revision"]:
            reasons.append("execution manifest freeze is for another protocol revision")
        elif execution["protocol_digest"] != digest:
            reasons.append("execution manifest freeze is for another protocol digest")
        elif execution["runtime_digest"] != runtime_digest(manifest):
            reasons.append("execution manifest freeze is for another runtime configuration")
    if not limits.get("approved_by"):
        reasons.append("limits are proposed, not approved: approved_by is empty")
    for k, v in limits.items():
        if v is None and k != "approved_by":
            reasons.append(f"limit {k} has no value")
        if v == ledger.NOT_ENFORCED and k not in ledger.USAGE:
            reasons.append(f"limit {k} may not be left unenforced: only a usage limit may")
    for role in ("candidate", "evaluator"):
        m = manifest["models"][role]
        if not m["model_id"] or m["confirmed"] is not True:
            reasons.append(f"{role} model is not confirmed by a live preflight")
    for name, version in versions.items():
        recorded = manifest["cli"][name]["version"]
        if version not in (None, recorded):
            reasons.append(f"{name} CLI is {version!r}, the manifest records {recorded!r}")
    for role, keys in CONTAINER.items():
        for k in keys:
            if manifest["containers"][role][k] is None:
                reasons.append(f"containers.{role}.{k} has no value")
    images = manifest["containers"]["candidate"]["images"] or {}
    for run_id in manifest["design"]["schedule"] if images else []:
        task = run_id[3:].rsplit("-", 2)[0]
        if task not in images and f"no candidate image for {task}" not in reasons:
            reasons.append(f"no candidate image for {task}")
    return reasons


class FreezeRefused(Exception):
    pass


def freeze(manifest_path):
    """The protocol freeze. It never touches `execution_freeze`, and it refuses
    while any approval stands: an approval is for the protocol as it was, and
    only the maintainer withdraws one."""
    manifest = json.loads(manifest_path.read_text())
    base = manifest_path.parent
    d = manifest["design"]
    execution = manifest["execution_freeze"]
    limits = json.loads((base / manifest["limits"]["file"]).read_text())
    if execution["state"] == "established" or execution["approved_by"] or limits.get("approved_by"):
        raise FreezeRefused(
            "an approval stands (execution_freeze or the limits' approved_by). Freezing would "
            "keep it over a changed protocol: withdraw the approval and raise "
            "protocol_revision first"
        )
    manifest["frozen_files"] = {name: sha256(base / name) for name in manifest["frozen_files"]}
    manifest["limits"]["sha256_without_approved_by"] = limits_sha256(limits)
    path = base / d["task_selection"]["file"]
    if path.exists() and json.loads(path.read_text()).get("approved_by"):
        plan = planned(manifest, json.loads(path.read_text()))
        d["task_selection"]["sha256"] = sha256(path)
        d["schedule"] = [e["run_id"] for e in plan]
        d["schedule_sha256"] = hashlib.sha256(canonical(plan)).hexdigest()
    manifest["protocol_freeze"]["protocol_digest"] = protocol_digest(manifest, base)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return {
        "freeze": "protocol",
        "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],
        "protocol_digest": manifest["protocol_freeze"]["protocol_digest"],
        "schedule_sha256": d["schedule_sha256"],
        "manifest_sha256": sha256(manifest_path),
        "execution_freeze": manifest["execution_freeze"]["state"],
    }


def meta(manifest, digest):
    """What a run or a judgment records of the protocol and runtime it belongs to."""
    return {
        "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],
        "protocol_digest": digest,
        "runtime_digest": runtime_digest(manifest),
        "pins": manifest["pins"],
    }


def doors(manifest, role):
    """A role's container's doors (`sandbox.Docker`'s `egress`): the
    evaluator's image runs them, on the role's outside network, with the
    role's allow-list."""
    c = manifest["containers"]
    return {"image": c["evaluator"]["image"], "outside": c[role]["network"],
            "allow": c[role]["allow"]}  # fmt: skip


def prepare(entry, manifest, limits, digest, ctx, texts, out, environ):
    """Everything one live run is made of, and nothing started: the run's
    directory, the candidate's container, what `arms.run` is given, and, for
    arms B and C, the evaluator's container and the Dialogue's arguments.
    Every value is the manifest's; a credential is read from `environ` under
    the name the manifest gives and travels by that name only."""
    run_id, arm = entry["run_id"], entry["arm"]
    cand, ev = manifest["containers"]["candidate"], manifest["containers"]["evaluator"]
    task = ctx["environment"]
    run_dir = Path(out).resolve() / "runs" / run_id
    # a container's name is seen on its network: it names no run and no arm
    name = sandbox.opaque()
    create = sandbox.candidate_create(
        name, cand["images"][entry["task"]], task["platform"], task["resources"],
        sandbox.internal(name), task["workdir"],
    )  # fmt: skip
    made = {
        "run_dir": run_dir,
        "box": sandbox.Docker(
            name, create, task["workdir"], cand["cli"], egress=doors(manifest, "candidate")
        ),
        "candidate": {
            "model": manifest["models"]["candidate"]["model_id"],
            "extra": cand["extra_args"],
            "env": {cand["credential_env"]: environ[cand["credential_env"]]},
        },
        "evaluator": None,
        "dialogue": None,
        "kw": {"meta": {**meta(manifest, digest), "image": cand["images"][entry["task"]]}},
    }
    if arm in "BC":
        d = run_dir / "dialogue"
        name = sandbox.opaque()
        made["evaluator"] = sandbox.Docker(
            name, sandbox.evaluator_create(name, ev["image"], sandbox.internal(name)),
            sandbox.EVALUATOR_DIR, ev["cli"], egress=doors(manifest, "evaluator"),
        )  # fmt: skip
        codex = {
            "model": manifest["models"]["evaluator"]["model_id"],
            "cwd": d,
            "cli": made["evaluator"].cli([ev["credential_env"]]),
            "env_extra": {ev["credential_env"]: environ[ev["credential_env"]]},
            "place": made["evaluator"],
        }
        made["dialogue"] = (d, ctx["knowledge"], texts, limits, codex)
    if arm == "B":
        made["kw"]["clarification"] = texts["clarification_system"]
    if arm == "C":
        made["kw"]["plugin"] = {"repo": str(REPO), "commit": manifest["pins"]["plugin"]["commit"]}
    return made


def upstream(args, manifest, tasks):
    """The checkout's problem, or None: it must be at the pinned commit, and
    the directory of each of `tasks` must be exactly the pinned tree: no
    changed, added, untracked or ignored file, and no index entry flagged
    assume-unchanged or skip-worktree, which would hide a change from git.
    The problem names the task and never a path: a path there may be the
    name of an acceptance test, and nothing here lists those."""
    if not (args.upstream and args.out):
        return f"{args.cmd} needs --upstream and --out"

    def git(*argv):
        return subprocess.run(
            ["git", "-C", str(args.upstream), *argv], capture_output=True, text=True
        )

    if git("rev-parse", "HEAD").stdout.strip() != manifest["pins"]["upstream"]["commit"]:
        return "the upstream checkout is not at the pinned commit"
    for task in tasks:
        path = f"{task_context.TASKS}/{task}"
        status = git("status", "--porcelain", "--untracked-files=all", "--ignored", "--", path)
        entries = git("ls-files", "-v", "--", path)
        flagged = [line for line in entries.stdout.splitlines() if not line.startswith("H ")]
        if status.returncode or status.stdout.strip() or not entries.stdout or flagged:
            return f"the upstream checkout's task {task} is not the pinned tree"


def stopped(run_id, violations):
    """Why the schedule goes no further: a call of this run was not shown to
    be the approved instrument."""
    said = ", ".join(sorted({f"{v['role']} {v['class']}" for v in violations}))
    return f"generate stopped: {run_id} records an integrity violation: {said}"


def standing(run_dir, run_id, current, carried=()):
    """Why a sealed run of the schedule stops it, or None. The schedule's
    order is frozen: a run is started only when every run before it stands
    sealed and unchanged, is the run its directory is named for, was
    generated under the protocol and runtime configuration in force
    (`current`: `meta`), and records no integrity violation. A run the
    execution freeze carries from an earlier revision (`carried`: its
    `carries`, each the revision, both digests and the run ids it names)
    stands too when it was generated under exactly that entry's (revision 9)."""
    changed = bundle.verify(run_dir)
    if changed:
        return f"generate stopped: {run_id} is not as it was sealed: " + "; ".join(changed)
    outcome = json.loads((run_dir / "outcome.json").read_text())
    if outcome.get("run_id") != run_id:
        return f"generate stopped: the directory of {run_id} holds another run"
    path = run_dir / "manifest.json"
    recorded = json.loads(path.read_text()) if path.is_file() else {}
    keys = ("protocol_revision", "protocol_digest", "runtime_digest")
    held = any(run_id in c["runs"] and all(recorded.get(k) == c[k] for k in keys) for c in carried)
    if not held and any(recorded.get(k) is None or recorded[k] != current[k] for k in keys):
        return (
            f"generate stopped: {run_id} was generated under another protocol or "
            "runtime configuration"
        )
    found = outcome["integrity_violations"]
    if found and not usage_violation(run_dir, outcome):
        return stopped(run_id, found)


def uncleaned(out, running=()):
    """A run or judgment under `out` whose containers were not all removed
    (its `cleanup.json`), and that the maintainer has not marked resolved in
    `out/cleanup-resolved.json` (a list of those files' paths under `out`),
    as the refusal reads; None when there is none. There is no switch: the
    maintainer removes what it names by hand, then lists it. A run named in
    `running` is in flight (revision 9): what it writes is read once sealed."""
    out = Path(out)
    resolved = out / RESOLVED
    done = json.loads(resolved.read_text()) if resolved.is_file() else []
    for path in sorted(out.glob("runs/*/" + arms.CLEANUP)) + sorted(
        out.glob("judgments/*/record/" + arms.CLEANUP)
    ):
        rel = path.relative_to(out).as_posix()
        if rel not in done and path.parent.name not in running:
            left = "; ".join(json.loads(path.read_text())["left"])
            return (
                f"{rel} records a cleanup that failed ({left}): remove what it names by "
                f'hand, then add "{rel}" to {resolved}'
            )


def budget(out, what, limits):
    """Why the pilot's aggregate limits do not let the next run of arm
    `what`, or the next `judgment`, start; None when they do. Read from what
    stands sealed under `out`, every time. A cleanup that failed and is not
    resolved refuses first."""
    failed = uncleaned(out)
    if failed:
        return failed
    try:
        return ledger.refusal(ledger.tally(ledger.calls(out), limits), what, limits)
    except ledger.Unreadable as unreadable:
        return f"the ledger cannot be read: {unreadable}"


def admit(out, what, limits, running, judging):
    """Revision 9, `workers` > 1: why the next run of arm `what`, or the next
    `judgment`, may not start beside the runs in flight (`running`: run id to
    arm) and the `judging` judgments in flight; None when it may. As `budget`,
    with each run or judgment in flight counted at its worst case for the
    counts and the time (`ledger.worst_case`), and at its `reservation` for
    the two usage limits: what is spent, plus every reservation in flight,
    plus this one's, must stay within each. And the free disk stays at
    `disk_floor_gib` or above."""
    stuck = uncleaned(out, running)
    if stuck:
        return stuck
    free = shutil.disk_usage(out).free / 2**30
    if free < limits["disk_floor_gib"]:
        return f"free disk {free:.1f} GiB is below the {limits['disk_floor_gib']} GiB floor"
    try:
        table = ledger.tally(ledger.calls(out, set(running), judging), limits)
    except ledger.Unreadable as unreadable:
        return "the ledger cannot be read: " + str(unreadable)
    reserve = limits["reservation"]
    flight = [*running.values(), *["judgment"] * judging]
    for key, row in table.items():
        if key in ledger.USAGE:
            usd = key == "pilot_candidate_cost_usd"
            per = reserve["candidate_usd" if usd else "evaluator_tokens"]
            held = sum(per.get(w, 0) for w in flight) + per.get(what, 0)
            if row["enforced"] and row["used"] + held > row["limit"]:
                return (
                    f"the budget {key} would not hold: {row['used']} used + {held} reserved "
                    f"for {len(flight)} in flight and the next {what} > {row['limit']}"
                )
        else:
            row["used"] += sum(ledger.worst_case(w, limits)[0][key] for w in flight)
    return ledger.refusal(table, what, limits)


def parallel(args, manifest, limits, digest, selection, texts, todo):
    """Revision 9: the runs not yet sealed (`todo`, in the schedule's order)
    started in that order by up to `workers` at once, each judged as soon as
    it is sealed, by `judge_run`'s rule (`--explicit` when it did not
    complete; never a boundary violation or a run with no specification).
    Each run is admitted by `admit`. A stop condition (an integrity
    violation, an `infrastructure` run, a judge's integrity violation, a run
    or judgment not admitted) admits nothing more, neither run nor judgment;
    what is in flight finishes and is sealed. Every start and end is appended to
    `parallel.jsonl` under `out`, with what was in flight."""
    out = Path(args.out).resolve()
    log = out / "parallel.jsonl"
    out.mkdir(parents=True, exist_ok=True)

    def note(event, name):
        held = {k: sorted(v[1]["run_id"] for v in flying.values() if v[0] == k)
                for k in ("run", "judgment")}  # fmt: skip
        with open(log, "a") as f:
            f.write(json.dumps({"t": time.time(), "event": event, "id": name,
                                "runs_in_flight": held["run"],
                                "judgments_in_flight": held["judgment"]}) + "\n")  # fmt: skip

    def one_judgment(entry, record):
        directory = judge.judge(
            out / "runs" / entry["run_id"],
            lambda task: task_context.load(args.upstream, task, selection),
            manifest["pins"]["upstream"], out / "judgments",
            judge_evaluator(manifest, os.environ), limits,
            explicit=record["outcome"] != "completed", meta=meta(manifest, digest),
        )  # fmt: skip
        return json.loads((directory / "record" / "manifest.json").read_text())

    pending, flying, stop, queued = list(todo), {}, None, []
    with ThreadPoolExecutor(limits["workers"] + limits["judgments_in_flight"]) as pool:
        while pending or flying or (queued and not stop):
            runs = {k: v for k, v in flying.items() if v[0] == "run"}
            # revision 10: at most `judgments_in_flight` judgments at once, the
            # others waiting their turn in the order their runs were sealed
            while not stop and queued and len(flying) - len(runs) < limits["judgments_in_flight"]:
                entry, record = queued.pop(0)
                running = {v[1]["run_id"]: v[1]["arm"] for v in runs.values()}
                why = admit(out, "judgment", limits, running, len(flying) - len(runs))
                if why:
                    stop = f"judge stopped before {entry['run_id']}: {why}"
                    queued.insert(0, (entry, record))
                    break
                flying[pool.submit(one_judgment, entry, record)] = ("judgment", entry)
                note("judgment start", entry["run_id"])
            while not stop and pending and len(runs) < limits["workers"]:
                entry = pending[0]
                judging = len(flying) - len(runs)
                running = {v[1]["run_id"]: v[1]["arm"] for v in runs.values()}
                why = admit(out, entry["arm"], limits, running, judging)
                if why:
                    stop = f"generate stopped before {entry['run_id']}: {why}"
                    break
                pending.pop(0)
                runs[pool.submit(live, args, entry, manifest, limits, digest, selection, texts)] = (
                    "run",
                    entry,
                )
                flying.update(runs)
                note("start", entry["run_id"])
            if not flying:
                break
            done, _ = wait(list(flying), return_when=FIRST_COMPLETED)
            for future in done:
                kind, entry = flying.pop(future)[:2]
                note(kind + " end", entry["run_id"])
                try:
                    result = future.result()
                except judge.Refused as refused:
                    print(f"{entry['run_id']} not judged: {refused}", flush=True)
                    continue
                except Exception as error:  # a defect: nothing more is admitted
                    stop = stop or f"generate stopped: {entry['run_id']} {kind}: {error!r}"
                    continue
                if kind == "judgment":
                    print(json.dumps({"judged": entry["run_id"], "status": result["status"]}),
                          flush=True)  # fmt: skip
                    if result["integrity_violation"]:
                        stop = stop or f"judge stopped: the judge's call was a {result['error']}"
                    continue
                print(json.dumps({k: result[k] for k in ("run_id", "outcome", "reason")}),
                      flush=True)  # fmt: skip
                if result["integrity_violations"]:
                    stop = stop or stopped(entry["run_id"], result["integrity_violations"])
                elif result["outcome"] == "infrastructure":
                    why = f"{entry['run_id']} ended as infrastructure ({result['reason']})"
                    stop = stop or f"generate stopped: {why}"
                if result["outcome"] == "boundary_violation" or not result["artifact_files"]:
                    print(f"{entry['run_id']} not judged: {result['outcome']}", flush=True)
                    continue
                queued.append((entry, result))
    for entry, _ in queued:
        print(f"{entry['run_id']} not judged: stopped", flush=True)
    if stop:
        print(stop, file=sys.stderr)
        return 1
    return 0


def live(args, entry, manifest, limits, digest, selection, texts):
    """One scheduled run, made and sealed; its record."""
    run_dir = Path(args.out).resolve() / "runs" / entry["run_id"]
    ctx = task_context.load(args.upstream, entry["task"], selection)
    made = prepare(entry, manifest, limits, digest, ctx, texts, args.out, os.environ)

    def evaluator(made=made):
        made["evaluator"].start()
        return client_adapter.Dialogue(*made["dialogue"])

    # the evaluator is started and stopped inside the run, so what its
    # removal leaves is sealed with it
    run = {k: entry[k] for k in ("run_id", "task", "arm")}
    return arms.run(
        run, ctx, made["box"], made["candidate"], limits, run_dir,
        setup=evaluator if made["evaluator"] else None,
        teardown=made["evaluator"].stop if made["evaluator"] else None, **made["kw"],
    )  # fmt: skip


NETWORK_CREATE = "['docker', 'network', 'create'"


def sealed_object(path):
    """A sealed JSON file's object, or {} when the file is missing or holds
    no JSON object (revision 12: the walk never stops on a sealed file)."""
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def spent(run_dir):
    """Revision 12: whether a sealed run's dialogue ended on an evaluator call
    the provider refused because the API key reached its configured spend
    limit (`cli_codex.SPEND_LIMIT` in an error event of that call's sealed raw
    events), whatever its outcome reads. Run 20 of the ten-task expansion was
    sealed `dialogue_ended` before that message was a quota error. Lines are
    read as the adapter reads them (`proc.read_events`: at newlines only, a
    line that is no JSON object skipped); an exchange log with such a line,
    or anything else missing or odd, is not spent, and nothing here raises."""
    path = run_dir / "dialogue" / "exchanges.jsonl"
    rows, malformed = proc.read_events(path) if path.is_file() else ([], 0)
    last = rows[-1] if rows and not malformed else {}
    client = last.get("client")
    if not isinstance(client, dict) or client.get("status") != "terminal":
        return False
    attempts = last.get("attempts")
    if not isinstance(attempts, list) or not attempts or not isinstance(attempts[-1], dict):
        return False
    for role in ("client_call", "supervisor_call"):
        made = attempts[-1].get(role)
        if not isinstance(made, dict) or not isinstance(made.get("raw_events"), str):
            continue
        raw = run_dir / "dialogue" / "raw" / Path(made["raw_events"]).name
        if made.get("error") and raw.is_file():
            events, _ = proc.read_events(raw)
            return any(
                e.get("type") in ("error", "turn.failed") and cli_codex.SPEND_LIMIT in json.dumps(e)
                for e in events
            )
    return False


def usage_limited(run_dir):
    """Revision 13: whether a sealed run's last candidate call ended on the
    CLI's synthetic API usage-limit message, its only model besides the
    candidate's (`cli_claude.usage_limited`), read from the call's sealed raw
    events, whatever the outcome reads. Runs 06-r3, 17-r3, 27 and 28 of the
    ten-task expansion were sealed `model_mismatch` before the message was a
    limit. As the adapter ranks it, a call that names a session other than
    the one asked for (`calls.json`'s `requested_session_id`) is a session
    mismatch, never this. Anything missing or odd is no such limit, and
    nothing here raises."""
    model = sealed_object(run_dir / "manifest.json").get("candidate_model")
    calls = candidate_calls(run_dir)
    asked = requested_session(run_dir, len(calls))
    if not isinstance(model, str) or not calls or asked is None:
        return False
    events, _ = proc.read_events(calls[-1])
    named = {e["session_id"] for e in events if cli_claude.name(e.get("session_id"))}
    return named <= {asked} and cli_claude.usage_limited(events, model)


def requested_session(run_dir, count):
    """The session a sealed run's last candidate call asked for, from
    `calls.json` when it records `count` calls; None when it does not, or
    the file is missing or odd."""
    try:
        records = json.loads((run_dir / "calls.json").read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(records, list) or len(records) != count or not count:
        return None
    last = records[-1]
    asked = last.get("requested_session_id") if isinstance(last, dict) else None
    return cli_claude.name(asked)


def candidate_calls(run_dir):
    """A sealed run's candidate calls' raw event files, in order."""
    found = (run_dir / "raw" / "claude").glob("[0-9][0-9][0-9].jsonl")
    return sorted(p for p in found if p.is_file())


def usage_violation(run_dir, outcome):
    """Revision 13: whether a sealed run (its `outcome` record) ended
    `agent_failed` (`model_mismatch`), the one shape the adapter gave the
    usage limit before revision 13, with exactly the violation its last
    candidate call's synthetic usage-limit message made (`usage_limited`):
    a limit outside the run, not a second model, which stops nothing. Any
    other violation, or any other outcome, still does."""
    last = {"role": "candidate", "call": len(candidate_calls(run_dir)), "class": "model_mismatch"}
    shape = (outcome.get("outcome"), outcome.get("reason"), outcome.get("integrity_violations"))
    return shape == ("agent_failed", "model_mismatch", [last]) and usage_limited(run_dir)


EVALUATOR_QUOTA = "the evaluator's credit, quota or spend limit"
CANDIDATE_LIMIT = "the candidate's API usage limit"
NETWORK_POOL = "the host's Docker network pool"
OPERATOR_STOP = "the operator's stop for a limit outside the run"


def cause(run_dir):
    """The limit outside a sealed run that it ended on, or None (revision
    13). Each cause is granted only for the outcome that limit gives a run:
    `infrastructure` with the evaluator out of credit, quota or spend
    (`QuotaExhausted`, revisions 10 and 12), the candidate at its API usage
    limit (`UsageLimit`) or a container's Docker network not created (the
    exception `error.txt` ends on is `docker network create`'s, the host's
    address pools); and the two shapes runs were sealed in before a limit
    was known: `dialogue_ended` (`terminal_error`) on the key's spend limit
    (`spent`, run 20), and `agent_failed` (`model_mismatch`) whose sole
    violation is the synthetic usage-limit message (`usage_violation`, runs
    06-r3, 17-r3, 27, 28). Any other outcome (a boundary violation, blocked,
    a dialogue that ended otherwise) is no such limit, whatever the raw
    events hold; so is a sealed file missing or odd."""
    if not (run_dir / bundle.SEAL).is_file():
        return None
    outcome = sealed_object(run_dir / "outcome.json")
    shape = (outcome.get("outcome"), outcome.get("reason"))
    if shape == ("dialogue_ended", "terminal_error") and spent(run_dir):
        return EVALUATOR_QUOTA
    if usage_violation(run_dir, outcome):
        return CANDIDATE_LIMIT
    if outcome.get("outcome") != "infrastructure":
        return None
    if outcome.get("reason") == "QuotaExhausted":
        return EVALUATOR_QUOTA
    if outcome.get("reason") == "UsageLimit":
        return CANDIDATE_LIMIT
    error = run_dir / arms.ERROR
    text = error.read_bytes().decode(errors="replace") if error.is_file() else ""
    lines = text.strip().splitlines()
    last = lines[-1] if lines else ""
    if outcome.get("reason") == "CalledProcessError" and NETWORK_CREATE in last:
        return NETWORK_POOL
    return None


def outside_limit(run_dir):
    """Whether a sealed run ended on a limit outside it (`cause`)."""
    return cause(run_dir) is not None


def set_aside(manifest):
    """Revision 12: the run ids the execution freeze sets aside, each a run in
    flight when the operator stopped the driver for a limit outside it, its
    directory moved out of --out unsealed."""
    return [s["run_id"] for s in manifest.get("execution_freeze", {}).get("set_aside", [])]


def again(run_id):
    """The run id of a run's next attempt: `r1` to `r2`, `r2` to `r3`."""
    stem, n = run_id.rsplit("-r", 1)
    return f"{stem}-r{int(n) + 1}"


def walked(manifest, selection, out):
    """The schedule's runs in its order, each followed by its re-runs
    (revision 13, the maintainer's ruling of 2026-12-30): an attempt is run
    once more, under the next id (`r1`, `r2`, ...), only when it ended on a
    limit outside the run (`cause`), or was set aside unsealed after the
    operator stopped the driver for one (`set_aside`, revision 12), and only
    once for each cause: an attempt that ends on a cause an earlier attempt
    of the same run already ended on is not run again. An attempt that ended
    any other way ends the chain; every attempt's record stays."""
    aside = set(set_aside(manifest))
    for entry in planned(manifest, selection):
        run, seen = entry, set()
        while True:
            # set aside only while its directory is out of --out: a run
            # sealed there under that id is read for its own outcome
            if run["run_id"] in aside and not (Path(out) / "runs" / run["run_id"]).exists():
                why = OPERATOR_STOP
            else:
                yield run
                why = cause(Path(out).resolve() / "runs" / run["run_id"])
            if why is None or why in seen:
                break
            seen.add(why)
            run = {**run, "run_id": again(run["run_id"])}


def generate(args, manifest, limits, digest):
    """The live path. Reached only past `refusal`. The schedule is walked in
    its order; `--run` may name only the next run that is not sealed."""
    base = args.manifest.parent
    selection = json.loads((base / manifest["design"]["task_selection"]["file"]).read_text())
    pins = manifest["pins"]["upstream"]["files"]
    texts = client_adapter.upstream_texts(args.upstream, pins)
    texts["clarification_system"] = arms.clarification_system(args.upstream, pins)
    todo = []
    for entry in walked(manifest, selection, args.out):
        run_dir = Path(args.out).resolve() / "runs" / entry["run_id"]
        if (run_dir / bundle.SEAL).is_file():
            problem = standing(
                run_dir, entry["run_id"], meta(manifest, digest),
                manifest["execution_freeze"].get("carries", []),
            )  # fmt: skip
            if problem:
                print(problem, file=sys.stderr)
                return 1
            continue
        if run_dir.exists():
            print(f"generate stopped: {run_dir} exists and is not sealed", file=sys.stderr)
            return 1
        if not args.run and limits.get("workers", 1) > 1:
            todo.append(entry)  # revision 9: started by `parallel`, below
            continue
        if args.run not in (None, entry["run_id"]):
            print(
                f"generate refused: --run {args.run} is not the next scheduled run, "
                f"which is {entry['run_id']}",
                file=sys.stderr,
            )
            return 1
        problem = budget(args.out, entry["arm"], limits)
        if problem:
            print(f"generate stopped before {entry['run_id']}: {problem}", file=sys.stderr)
            return 1
        record = live(args, entry, manifest, limits, digest, selection, texts)
        print(json.dumps({k: record[k] for k in ("run_id", "outcome", "reason")}), flush=True)
        if record["integrity_violations"]:
            print(stopped(entry["run_id"], record["integrity_violations"]), file=sys.stderr)
            return 1
        if record["outcome"] == "infrastructure":
            # sealed, and a later invocation passes over it: nothing is retried
            reason = f"{entry['run_id']} ended as infrastructure ({record['reason']})"
            print(f"generate stopped: {reason}", file=sys.stderr)
            return 1
        if args.run:
            return 0
    if args.run:
        print(f"generate refused: --run {args.run}: every scheduled run is sealed", file=sys.stderr)
        return 1
    if todo:
        return parallel(args, manifest, limits, digest, selection, texts, todo)
    return 0


def judge_evaluator(manifest, environ, run=subprocess.run):
    """The judge's container, for `judge.judge`: no mount; the call's schema
    goes in and its final message comes out by copy (`cli_codex`, `place`),
    and the container is removed after the call."""
    ev = manifest["containers"]["evaluator"]

    @contextmanager
    def evaluator(work):
        name = "judge-" + Path(work).parent.name
        create = sandbox.evaluator_create(name, ev["image"], sandbox.internal(name))
        box = sandbox.Docker(
            name, create, sandbox.EVALUATOR_DIR, ev["cli"], run=run,
            egress=doors(manifest, "evaluator"),
        )  # fmt: skip
        try:
            box.start()
            yield {
                "model": manifest["models"]["evaluator"]["model_id"],
                "cli": box.cli([ev["credential_env"]]),
                "env_extra": {ev["credential_env"]: environ[ev["credential_env"]]},
                "place": box,
            }
        finally:
            # a startup that failed part way is removed too; what is left is
            # recorded in the judgment, which `judge` then seals
            left = box.stop()
            if left:
                path = Path(work).parent / "record" / arms.CLEANUP
                bundle.write_whole(path, json.dumps({"left": left}, indent=2) + "\n")

    return evaluator


def judge_run(args, manifest, limits, digest):
    """The live path. Reached only past `refusal`."""
    base = args.manifest.parent
    selection = json.loads((base / manifest["design"]["task_selection"]["file"]).read_text())
    problem = budget(args.out, "judgment", limits)
    if problem:
        print(f"judge stopped: {problem}", file=sys.stderr)
        return 1
    try:
        directory = judge.judge(
            args.run_dir, lambda task: task_context.load(args.upstream, task, selection),
            manifest["pins"]["upstream"], Path(args.out).resolve() / "judgments",
            judge_evaluator(manifest, os.environ), limits, explicit=args.explicit,
            meta=meta(manifest, digest),
        )  # fmt: skip
    except judge.Refused as refused:
        print(f"judge refused: {refused}", file=sys.stderr)
        return 1
    print(json.dumps({"judgment": str(directory)}))
    record = json.loads((directory / "record" / "manifest.json").read_text())
    if record["integrity_violation"]:
        print(f"judge stopped: the judge's call was a {record['error']}", file=sys.stderr)
        return 1
    return 0


def conditions(manifest, digest):
    """The conditions a judgment must have been made under to be counted in
    the report's tallies: the rubric, the judge model, and the approved
    protocol and runtime digests. None without an approval that still holds
    for this protocol (`digest`) and runtime configuration: then none is."""
    approved = manifest["execution_freeze"]
    if (
        approved["state"] != "established"
        or not approved["approved_by"]
        or approved["protocol_revision"] != manifest["protocol_freeze"]["protocol_revision"]
        or approved["protocol_digest"] != digest
        or approved["runtime_digest"] != runtime_digest(manifest)
    ):
        approved = {"protocol_digest": None, "runtime_digest": None}
    return {
        "rubric_version": judge.RUBRIC_VERSION,
        "judge_model": manifest["models"]["evaluator"]["model_id"],
        "protocol_digest": approved["protocol_digest"],
        "runtime_digest": approved["runtime_digest"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "freeze", "generate", "judge", "ledger", "history", "export", "report"):
        s = sub.add_parser(name)
        s.add_argument("--manifest", type=Path, required=True)
        if name != "freeze":
            s.add_argument("--claude", default="claude", help="the claude executable")
            s.add_argument("--codex", default="codex", help="the codex executable")
        if name in ("generate", "judge"):
            s.add_argument("--upstream", type=Path, help="the pinned upstream checkout")
            s.add_argument("--out", type=Path, help="where runs/ and judgments/ are kept")
        if name in ("ledger", "history", "export", "report"):
            s.add_argument("--out", type=Path, required=True, help="where runs/ is kept")
        if name in ("history", "export"):
            s.add_argument("--run", help="one run and its judgments")
        if name == "export":
            s.add_argument("--to", type=Path, required=True, help="a new directory for the files")
        if name == "report":
            s.add_argument("--upstream", type=Path, required=True, help="the pinned checkout")
            s.add_argument("--to", type=Path, help="a new file for the report; stdout without")
        if name == "generate":
            s.add_argument("--run", help="one run id of the schedule; all of them without it")
        if name == "judge":
            s.add_argument("--run-dir", type=Path, required=True, help="a sealed run")
            s.add_argument(
                "--explicit",
                action="store_true",
                help="judge this run although it did not complete (never a boundary violation)",
            )
    args = p.parse_args()
    if args.cmd == "freeze":
        try:
            print(json.dumps(freeze(args.manifest)))
        except FreezeRefused as refused:
            print(f"freeze refused: {refused}", file=sys.stderr)
            return 1
        return 0
    manifest, problems, limits, versions, digest = verify(
        args.manifest, {"claude": [args.claude], "codex": [args.codex]}
    )
    refused = refusal(manifest, limits, versions, digest)
    if args.cmd == "check":
        checked = {
            "problems": problems,
            "protocol_freeze": {
                "protocol_revision": manifest["protocol_freeze"]["protocol_revision"],
                "protocol_digest": digest,
                "holds": not problems,
            },
            "execution_freeze": manifest["execution_freeze"]["state"],
            "runtime_digest": runtime_digest(manifest),
            "cli_versions": versions,
            "generate_refused": refused,
        }
        print(json.dumps(checked, indent=2))
        return 1 if problems else 0
    if args.cmd == "history":
        # no model and nothing started: what stands sealed, in order
        try:
            print(json.dumps(history.read(args.out, args.run), indent=2, ensure_ascii=False))
        except ledger.Unreadable as unreadable:
            print(f"history refused: {unreadable}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "export":
        # no model, no network: files a separate, approved step may send
        try:
            index = langfuse_payloads.write(args.out, args.to, args.run)
        except (ledger.Unreadable, FileExistsError) as refused:
            print(f"export refused: {refused}", file=sys.stderr)
            return 1
        print(json.dumps(index, indent=2))
        return 0
    if args.cmd == "report":
        # no model: the sealed evidence and the pinned upstream's unit visibility
        path = args.manifest.parent / manifest["design"]["task_selection"]["file"]
        selection = json.loads(path.read_text())
        late = upstream(args, manifest, [t["id"] for t in selection["tasks"]])
        if late:
            print(f"report refused: {late}", file=sys.stderr)
            return 1

        def visibility(task):
            units = task_context.load(args.upstream, task, selection)["knowledge"]
            return {u["ru_id"]: u["benchmark_visibility"] for u in units["requirement_units"]}

        try:
            text = report.build(args.out, visibility, limits, conditions(manifest, digest))
        except ledger.Unreadable as unreadable:
            print(f"report refused: {unreadable}", file=sys.stderr)
            return 1
        if args.to:
            with open(args.to, "x") as f:
                f.write(text)
        else:
            print(text, end="")
        return 0
    if args.cmd == "ledger":
        # no model and nothing started: what stands sealed, against the limits
        try:
            print(json.dumps(ledger.tally(ledger.calls(args.out), limits), indent=2))
        except ledger.Unreadable as unreadable:
            print(f"ledger refused: {unreadable}", file=sys.stderr)
            return 1
        return 0
    late = None
    if not (problems or refused):
        path = args.manifest.parent / manifest["design"]["task_selection"]["file"]
        tasks = [t["id"] for t in json.loads(path.read_text())["tasks"]]
        late = upstream(args, manifest, tasks)
    for line in problems + refused + ([late] if late else []):
        print(f"{args.cmd} refused: {line}", file=sys.stderr)
    if problems or refused or late:
        return 1
    if args.cmd == "judge":
        return judge_run(args, manifest, limits, digest)
    return generate(args, manifest, limits, digest)


if __name__ == "__main__":
    sys.exit(main())
