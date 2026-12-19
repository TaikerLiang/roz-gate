"""The pilot's report (#479, PR 4): Markdown, read from what stands sealed.

    text = report.build(out, visibility, limits, current)  # visibility(task) -> {ru_id: ...}
    spec_eval.py report --manifest manifest.json --out <dir> --upstream <checkout> [--to <file>]

Nothing in it is computed from a model, a clock or the host: the same sealed
runs and judgments and the same pinned upstream give the same bytes. It is
read through `history.read`, so a run or a judgment that is not as it was
sealed refuses the whole report. The upstream checkout gives each
requirement unit's `benchmark_visibility` only, so that hidden and visible
units are counted apart (README § Judgment).

What it holds, and nothing else:

- **Runs**: one row each, in the schedule's order: the outcome and its
  reason (and, for a boundary violation, what the run would have ended as),
  the candidate calls, the specification files, the Client questions, the
  decisions by source, the open recommendation requests and `unresolved`
  items at the end, and the integrity violations.
- **Outcomes by arm**: how many runs of each arm ended each way.
- **Judgments**: one row each: the run, its arm, the status, per
  visibility the count of each verdict, and its conditions: the rubric
  version, the judge model, the protocol digest and the runtime digest.
  Only judgments whose four conditions are the current approved ones
  (`current`: the manifest's execution approval, the evaluator model and
  `judge.RUBRIC_VERSION`) are listed here; any other is listed under
  **Judgments under other conditions**, labelled exploratory, and counted
  in no tally. With no approval, every judgment is exploratory.
- **Verdicts by arm and visibility, by judgment ordinal**: one table for
  every run's first `valid` judgment, one for the second, and so on, each
  counting a run at most once and saying how many runs it covers, under
  the current conditions only, which each table states. No judgment is
  chosen as the result.
- **The ledger**: per pilot limit, what is used (observed calls only), the
  limit, the calls that reported no figure, and whether it is enforced.
- **Usage per call**: every model call's wall seconds, tokens and cost
  estimate with its telemetry class; a figure not observed is printed
  `unobserved`, never 0.
- **A fixed closing statement**: k = 1, no aggregate score, no superiority
  claim, a three-task development pilot.

Process and artifact are kept apart as the protocol keeps them: the
dialogue columns describe the run, the verdicts describe the specification,
and nothing here combines them into a score.
"""

from collections import Counter

import history
import judge
import ledger

COLUMNS = ("outcome", "reason", "calls", "files", "questions", "decisions", "open", "unresolved",
           "integrity")  # fmt: skip


FIGURES = (
    ("wall seconds", lambda r: r["timing"]["wall_seconds"]),
    ("input tokens", lambda r: r["usage"].get("input_tokens")),
    ("output tokens", lambda r: r["usage"].get("output_tokens")),
    ("cost estimate (USD)", lambda r: r["usage"].get("cost_usd_estimate")),
)
CLOSING = (
    "A development pilot of three tasks, k = 1 run per task and arm. It reports no aggregate "
    "score, and it supports no claim that one arm, Roz Gate's included, is better than another."
)


def figure(row, get):
    """A labelled figure as observed, or `unobserved`, never 0."""
    field = get(row)
    if not field:
        return "unobserved (not reported)"
    if field["class"] in ledger.OBSERVED:
        return "%s (%s)" % (field["value"], field["class"])
    if field["class"] == "partial" and field["value"] is not None:
        return "unobserved (partial, at least %s)" % field["value"]
    return "unobserved (%s)" % field["class"]


def cell(value):
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return lines


def counts(counter):
    return ", ".join("%s %d" % (k, n) for k, n in sorted(counter.items())) or "-"


def run_row(run):
    o = run["outcome"]
    d = o.get("dialogue") or {}
    reason = o.get("reason")
    if o["outcome"] == "boundary_violation":
        reason = "%s; ended as %s" % (reason, o.get("ended_as"))
    return [
        run["run_id"], run["task"], run["arm"], o["outcome"], reason, o.get("calls"),
        o.get("artifact_files"), d.get("client_questions", "-"),
        counts(Counter(d.get("decisions_by_source") or {})) if d else "-",
        len(d.get("open_requests") or []) if d else "-",
        len(d.get("unresolved") or []) if d else "-",
        len(o.get("integrity_violations") or []),
    ]  # fmt: skip


def split(judgment, visibility):
    """Verdict counts per visibility of the judged units."""
    seen = visibility(judgment["run"]["task"])
    out = {}
    for ru_id, verdict in sorted(judgment["unit_verdicts"].items()):
        out.setdefault(seen.get(ru_id) or "unspecified", Counter())[verdict] += 1
    return out


CONDITIONS = ("rubric_version", "judge_model", "protocol_digest", "runtime_digest")
EXPLORATORY = "Judgments under other conditions (exploratory, in no tally)"


def current(j, now):
    """Whether judgment `j` was made under the current approved conditions."""
    return all(now.get(k) is not None and j["conditions"][k] == now[k] for k in CONDITIONS)


def judgment_rows(judgments, visibility):
    if not judgments:
        return ["None."]
    rows = []
    for j in judgments:
        parts = split(j, visibility)  # an invalid or failed judgment has no units
        verdicts = "; ".join("%s: %s" % (v, counts(c)) for v, c in sorted(parts.items()))
        rows.append([j["judgment_id"], j["run"]["run_id"], j["run"]["arm"], j["status"],
                     verdicts or "-", *(j["conditions"][k] for k in CONDITIONS)])  # fmt: skip
    return table(["judgment", "run", "arm", "status", "verdicts by visibility",
                  "rubric", "judge model", "protocol digest", "runtime digest"], rows)  # fmt: skip


def build(out, visibility, limits, now):
    """`now`: the current approved conditions (`CONDITIONS`), each None
    when there is no approval."""
    h = history.read(out)
    lines = ["# SWE-Clar specification pilot: report", ""]
    revisions = sorted({str(r["protocol"]) for r in h["runs"]})
    lines += [
        "Read from %d sealed run(s) and %d judgment(s). Protocol: %s."
        % (len(h["runs"]), len(h["judgments"]), "; ".join(revisions) or "none"),
        "",
        "## Runs",
        "",
    ]
    lines += table(["run", "task", "arm", *COLUMNS], [run_row(r) for r in h["runs"]])
    lines += ["", "## Outcomes by arm", ""]
    by_arm = {}
    for r in h["runs"]:
        by_arm.setdefault(r["arm"], Counter())[r["outcome"]["outcome"]] += 1
    arm_rows = [[a, sum(c.values()), counts(c)] for a, c in sorted(by_arm.items())]
    lines += table(["arm", "runs", "outcomes"], arm_rows)
    held = [j for j in h["judgments"] if current(j, now)]
    other = [j for j in h["judgments"] if not current(j, now)]
    stated = "Conditions: " + ", ".join("%s %s" % (k, now.get(k)) for k in CONDITIONS) + "."
    lines += ["", "## Judgments", "", stated, ""]
    lines += judgment_rows(held, visibility)
    lines += ["", "## " + EXPLORATORY, ""]
    lines += judgment_rows(other, visibility)
    nth = {}
    # each run's valid judgments in the order they were made: the n-th table
    # counts every run's n-th one, so no run weighs more for being judged again
    for j in sorted(held, key=lambda j: (j["started"] or "", j["judgment_id"])):
        if j["status"] == "valid":
            nth.setdefault(j["run"]["run_id"], []).append(j)
    for n in range(1, max(map(len, nth.values()), default=0) + 1):
        totals, runs = {}, [js[n - 1] for _, js in sorted(nth.items()) if len(js) >= n]
        for j in runs:
            for v, c in split(j, visibility).items():
                totals.setdefault((j["run"]["arm"], v), Counter()).update(c)
        lines += ["", "## Verdicts by arm and visibility: each run's valid judgment %d" % n, ""]
        lines += [
            "%d run(s) have one. A run's judgments are taken in the order they started"
            " (to the second, then by judgment id)." % len(runs),
            "",
            stated,
            "",
        ]
        lines += table(
            ["arm", "visibility", *judge.VERDICTS],
            [
                [a, v, *(c.get(k, 0) for k in judge.VERDICTS)]
                for (a, v), c in sorted(totals.items())
            ],
        )
    rows = ledger.calls(out)
    lines += ["", "## Ledger", ""]
    lines += table(
        ["limit", "used (observed calls)", "limit", "unobserved calls", "enforced"],
        [[k, r["used"], "unset" if r["limit"] is None else r["limit"], r["unobserved_calls"],
          "yes" if r["enforced"] else "no"] for k, r in ledger.tally(rows, limits).items()],
    )  # fmt: skip
    lines += ["", "## Usage per call", ""]
    lines += table(["where", "role", "call", *(name for name, _ in FIGURES)],
                   [[r["where"], r["role"], r["call"], *(figure(r, get) for _, get in FIGURES)]
                    for r in rows])  # fmt: skip
    lines += ["", "## What this is", "", CLOSING]
    return "\n".join(lines) + "\n"
