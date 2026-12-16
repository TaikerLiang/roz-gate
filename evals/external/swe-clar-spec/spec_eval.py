#!/usr/bin/env python3
"""SWE-Clar specification-artifact pilot: manifest preflight (#479).

    python3 spec_eval.py check --manifest manifest.json      # model-free preflight
    python3 spec_eval.py freeze --manifest manifest.json     # the protocol freeze
    python3 spec_eval.py generate --manifest manifest.json   # refuses; not implemented yet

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
while the execution manifest freeze is not established, the limits'
`approved_by` is empty, a limit has no value, or a model is not confirmed by
the live preflight. Generation itself is not in this PR.

Every file a manifest names is read from the manifest's own directory.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import proc

REPO = Path(__file__).resolve().parents[3]
SHA1 = re.compile(r"[0-9a-f]{40}")
# what a judgment-scope entry may be, and how its behaviour is then judged: one
# the authoritative requirement leaves undefined is excluded from ground-truth
# correctness; one it defines, but another source leaves open, is judged
# normally and only recorded
KINDS = {"undefined_behaviour": "excluded", "known_tension": "normal"}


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
    sha256, so any implementation reproduces it."""

    def h(*parts):
        return hashlib.sha256(":".join([seed, *map(str, parts)]).encode()).hexdigest()

    blocks = sorted(
        ((t, r) for t in tasks for r in range(1, reps + 1)), key=lambda b: h("block", *b)
    )
    out = []
    for n, (task, rep) in enumerate(blocks, 1):
        for arm in sorted(arms, key=lambda a: h("arm", task, rep, a)):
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
    return schedule(d["seed"], tasks, d["arms"], d["repetitions"])


def protocol_digest(manifest, base):
    """One sha256 over everything the protocol freeze fixes, computed from the
    files as they are now: the revision, the pins, the task selection, the
    schedule that follows from it, every frozen file and the limits (without
    `approved_by`).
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
    }
    return hashlib.sha256(canonical(fixed)).hexdigest()


def runtime_digest(manifest):
    """One sha256 over the runtime configuration a run would use: each role's
    CLI, model id and reasoning setting, and both CLI versions, as the manifest
    records them. An execution approval names it beside the protocol digest,
    so it does not outlive a change of model, reasoning or CLI version."""
    fixed = {
        "models": {
            role: {k: manifest["models"][role][k] for k in ("cli", "model_id", "reasoning")}
            for role in ("candidate", "evaluator")
        },
        "cli": {name: manifest["cli"][name]["version"] for name in ("claude", "codex")},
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
    if execution["state"] != "established" or not execution["approved_by"]:
        reasons.append("execution manifest freeze is not established")
    elif execution["protocol_revision"] != manifest["protocol_freeze"]["protocol_revision"]:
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
    for role in ("candidate", "evaluator"):
        m = manifest["models"][role]
        if not m["model_id"] or m["confirmed"] is not True:
            reasons.append(f"{role} model is not confirmed by a live preflight")
    for name, version in versions.items():
        recorded = manifest["cli"][name]["version"]
        if version not in (None, recorded):
            reasons.append(f"{name} CLI is {version!r}, the manifest records {recorded!r}")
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "freeze", "generate"):
        s = sub.add_parser(name)
        s.add_argument("--manifest", type=Path, required=True)
        if name != "freeze":
            s.add_argument("--claude", default="claude", help="the claude executable")
            s.add_argument("--codex", default="codex", help="the codex executable")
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
        report = {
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
        print(json.dumps(report, indent=2))
        return 1 if problems else 0
    for line in problems + refused:
        print("generate refused: " + line, file=sys.stderr)
    if not (problems or refused):
        print("generate: not implemented in this PR (#479, PR 3)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
