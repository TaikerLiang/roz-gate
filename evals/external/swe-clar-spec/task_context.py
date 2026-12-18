"""One task's context, read from the pinned upstream checkout (#479): what
the candidate is given, what the Client and the Supervisor know, and the
reference requirements for arm O and the judge.

    ctx = task_context.load(checkout, "SWECLAR-013", selection)

Every file is read through `read`, and `read` opens only the files `ALLOWED`
names, where they are (no link on the way). The acceptance tests
(`evaluation/tests`) are refused by name before anything else is looked at:
this module cannot return them, list them or hash them. The workspace (the
starter code) is listed and copied, never opened here.

Upstream's own builder is NOT used (`harness/runtime/delivery_contract.py`,
`task_input.py`): it hashes every acceptance-test file and puts their names
and sizes in the Client's catalog. What this module builds instead is the
part of upstream's role context that is text: the request, the requirement
units as upstream's wire unit has them, the project README and the delivery
interface. The Client here gets no file catalog and no file tool
(README § The shared Client/Supervisor adapter).
"""

import json
from pathlib import Path, PurePosixPath

import client_adapter

TASKS = "SWE-Clar/tasks"
ACCEPTANCE = ("evaluation", "tests")
# every file of a task this module may open. Anything else is refused
ALLOWED = (
    "request.md",
    "input.yaml",
    "environment.json",
    "evaluation/requirement_units.yaml",
    "evaluation/project/README.md",
    "evaluation/project/DELIVERY_INTERFACE.json",
)
WORKSPACE = "workspace"
# upstream's wire unit (`client.py`, `_wire_unit`). What a unit also records
# of its tests (`tests`, `evaluation`, `pass_rule`, `audit_question`,
# `matching_keywords`, `notes`) never leaves the file
UNIT_FIELDS = ("ru_id", "name", "content", "benchmark_visibility", "test_interface")
# what arm O and the judge get of a unit
REFERENCE_FIELDS = ("ru_id", "name", "content")
# upstream's `PROMPT_PATH_LIMIT` (`task_input.py`)
PATH_LIMIT = 20


class Refused(Exception):
    """A path this module does not open, or a task outside the selection."""


def read(task_dir, rel):
    """The text of one allowed file of the task."""
    parts = PurePosixPath(str(rel)).parts
    if any(parts[i : i + 2] == ACCEPTANCE for i in range(len(parts))):
        raise Refused(f"{rel}: the acceptance tests are never read")
    if str(rel) not in ALLOWED:
        raise Refused(f"{rel}: not a file the task context is built from")
    path = Path(task_dir) / rel
    # where it says it is: no link, in the file or in a directory above it
    if path.resolve() != Path(task_dir).resolve() / rel or not path.is_file():
        raise Refused(f"{rel}: not a plain file of the task")
    return path.read_text(encoding="utf-8")


def starter_files(task_dir):
    """The workspace's files, as repository-relative paths in upstream's order.
    Names only: no file is opened."""
    root = Path(task_dir) / WORKSPACE
    if root.resolve() != Path(task_dir).resolve() / WORKSPACE or not root.is_dir():
        raise Refused(f"{WORKSPACE}: not a plain directory of the task")
    found = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    return [p.relative_to(root).as_posix() for p in found]


def public_task(request, starter):
    """Upstream's initial task text for this dataset (`build_initial_task_input`):
    the request and the list of starter files. No requirement is disclosed in it."""
    lines = ["# Job Description", request]
    if starter:
        shown = starter[:PATH_LIMIT]
        lines += ["", "# Starter code workspace (repository-relative paths)"]
        lines += [f"- {path}" for path in shown]
        if len(starter) > len(shown):
            lines.append(
                f"- ... {len(starter) - len(shown)} additional files available in the workspace"
            )
    return "\n".join(lines).strip()


def load(checkout, task, selection):
    import yaml  # the task files are YAML; nothing else here needs it

    if task not in [t["id"] for t in selection["tasks"]]:
        raise Refused(f"{task}: not a task of the approved selection")
    task_dir = Path(checkout) / TASKS / task
    given = yaml.safe_load(read(task_dir, "input.yaml"))
    request = read(task_dir, given["initial_request_file"]).strip()
    registry = yaml.safe_load(read(task_dir, given["requirement_units_file"]))
    environment = json.loads(read(task_dir, "environment.json"))
    starter = starter_files(task_dir)
    chosen = given["materials"]["starter_code"]
    if chosen != "all":
        unknown = sorted(set(chosen) - set(starter))
        if unknown:
            raise Refused(f"input.yaml names starter files the workspace lacks: {unknown}")
        starter = list(chosen)
    units = [{k: u.get(k) for k in UNIT_FIELDS} for u in registry["requirement_units"]]
    context = {
        "context_protocol": client_adapter.CONTEXT_PROTOCOL,
        "job_description": request,
        "workspace_path": environment["workdir"],
        "project_readme": read(task_dir, "evaluation/project/README.md"),
    }
    interface = task_dir / "evaluation/project/DELIVERY_INTERFACE.json"
    if interface.exists():
        context["public_interface"] = json.loads(
            read(task_dir, "evaluation/project/DELIVERY_INTERFACE.json")
        )
    text = public_task(request, starter)
    return {
        "task": task,
        "public_task": text,
        "materials": starter,
        "workspace": str(task_dir / WORKSPACE),
        "environment": {k: environment.get(k) for k in ("workdir", "platform", "resources")},
        "knowledge": {
            "public_task": text,
            "requirement_units": units,
            "project_context": context,
        },
        "reference": [{k: u[k] for k in REFERENCE_FIELDS} for u in units],
        "scope": [e for e in selection.get("judgment_scope", []) if e["task"] == task],
    }
