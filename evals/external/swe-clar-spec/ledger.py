"""The pilot's ledger and its aggregate limits (#479, issue § 20).

    rows = ledger.calls(out)                     # every model call on record
    table = ledger.tally(rows, limits)           # per limit: used, limit, ...
    why = ledger.refusal(table, "B", limits)     # or None: the next run may start

The ledger is not a file of its own: it is read, every time, from the sealed
runs and judgments under `--out`, each verified against its seal first. A
directory that is not sealed, or not as it was sealed, is not skipped: nothing
is known of what it used, so nothing further starts (`Unreadable`).

Six limits, all in `limits.json`. Three are counts and one is time: the
driver measures those itself, so they are always observed, and a run or a
judgment starts only if the most it can add still fits (`worst_case`): no
overshoot. Two are usage (the candidate's cost as `claude` estimates it at
API prices, the evaluator's tokens as `codex` reports them): no CLI caps
those in flight, so they are compared after the fact and the next run is
refused once one is reached. The overshoot is one run, and neither is a
spend guarantee.

Usage that was not observed is never inferred, but for one kind of call
(revision 11): a Client or Supervisor call the provider refused for credit
or quota is inferred to have used no tokens, with the reason (`refused`).
Any other call whose figure is
`unavailable` or `partial` adds nothing to the sum and is counted in
`unobserved_calls`; while a usage limit is in force and one such call
stands, the budget cannot be shown to hold and nothing further starts. The
maintainer decides what happens next; no limit is raised here. A usage limit
set to `NOT_ENFORCED` is declared as such in every ledger and never compared.
"""

import json
from pathlib import Path

import bundle
import cli_codex
import proc

COUNTED = ("pilot_candidate_calls", "pilot_evaluator_calls", "pilot_judgments")
TIMED = ("pilot_wall_seconds",)
USAGE = ("pilot_candidate_cost_usd", "pilot_evaluator_tokens")
LIMITS = COUNTED + TIMED + USAGE
NOT_ENFORCED = "not_enforced"  # a usage limit the maintainer declares he does not set
OBSERVED = ("measured", "derived")


class Unreadable(Exception):
    """A directory under `--out` whose usage cannot be taken as recorded."""


def unaccounted(run_dir, usage):
    """What a sealed run's raw call files hold that its `usage.json` does
    not list, or None: each call that started left its raw events
    (`raw/claude/NNN.jsonl`, `dialogue/raw/NNN-AA-role.jsonl`), and each
    must be accounted for. A call that ran and was not is spend the ledger
    cannot see."""
    roles = [u["role"] for u in usage]
    found = {
        "candidate": (len(list((run_dir / "raw" / "claude").glob("*.jsonl"))),
                      roles.count("candidate")),
        "evaluator": (len(list((run_dir / "dialogue" / "raw").glob("*.jsonl"))),
                      roles.count("client") + roles.count("supervisor")),
    }  # fmt: skip
    short = [f"{raw} {who} call(s) on record, {listed} in usage.json"
             for who, (raw, listed) in found.items() if raw > listed]  # fmt: skip
    return "; ".join(short) or None


def calls(out, running=(), judging=0):
    """Every model call under `out`, the runs' and then the judgments', each
    with where it was made, its role, its usage and its timing. Revision 9:
    the runs named in `running`, and at most `judging` judgments not yet
    sealed, are in flight and passed over (their reservation stands in for
    them, spec_eval.admit); any other directory not as sealed is unreadable."""
    rows = []
    for kind in ("runs", "judgments"):
        root = Path(out) / kind
        for directory in sorted(root.iterdir()) if root.is_dir() else []:
            if kind == "runs" and directory.name in running:
                continue
            if kind == "judgments" and judging and not (directory / bundle.SEAL).is_file():
                judging -= 1
                continue
            changed = bundle.verify(directory)
            if changed:
                raise Unreadable(f"{kind}/{directory.name}: " + "; ".join(changed))
            if kind == "runs":
                usage = json.loads((directory / "usage.json").read_text())
                missing = unaccounted(directory, usage)
                if missing:
                    raise Unreadable(f"runs/{directory.name}: accounting incomplete: {missing}")
                rows += refused([{"where": directory.name, **u} for u in usage], directory)
            else:
                record = json.loads((directory / "record" / "manifest.json").read_text())
                kept = {k: record[k] for k in ("usage", "timing")}
                rows.append({"where": directory.name, "role": "judge", "call": 1, **kept})
    return rows


REFUSED = "the provider refused the call for credit or quota (QuotaExhausted)"


def refused(rows, run_dir):
    """A run's rows, revision 11: a Client or Supervisor call that reported
    no tokens, of an exchange that ended `QuotaExhausted`, whose record is a
    `quota` error and whose raw events hold the provider's message
    (`cli_codex.QUOTA`), is inferred to have used 0 tokens, with the reason
    (`inferred`). Nothing else is inferred."""
    path = run_dir / "dialogue" / "partial.jsonl"
    for line in path.read_text().splitlines() if path.is_file() else []:
        exchange = json.loads(line)
        if exchange.get("ended") != "QuotaExhausted":
            continue
        for attempt in exchange["attempts"]:
            for role in ("client", "supervisor"):
                made = attempt.get(f"{role}_call") or {}
                raw = run_dir / "dialogue" / "raw" / Path(made.get("raw_events", "-")).name
                if made.get("error") != "quota" or not raw.is_file():
                    continue
                if not cli_codex.QUOTA.search(raw.read_text()):
                    continue
                where = f"{exchange['question_id']}/{attempt['attempt']}"
                for r in rows:
                    if r["role"] == role and r["call"] == where and tokens(r) is None:
                        r["inferred"] = {"tokens": 0, "reason": REFUSED}
    return rows


def observed(field):
    """A labelled figure's value when it stands for the whole call, else None."""
    return field["value"] if field["class"] in OBSERVED else None


def tokens(row):
    if row.get("inferred"):
        return row["inferred"]["tokens"]
    counts = [observed(row["usage"][k]) for k in ("input_tokens", "output_tokens")]
    return None if None in counts else sum(counts)


def tally(rows, limits):
    """Per limit: what is used, the limit, how many calls reported no figure
    for it, and whether it is enforced."""
    by = {
        role: [r for r in rows if r["role"] in roles]
        for role, roles in (
            ("candidate", ("candidate",)),
            ("evaluator", ("client", "supervisor")),
            ("judge", ("judge",)),
        )
    }

    def total(rows, figure):
        seen = [figure(r) for r in rows]
        return round(sum(v for v in seen if v is not None), 6), sum(v is None for v in seen)

    used = {
        "pilot_candidate_calls": (len(by["candidate"]), 0),
        "pilot_evaluator_calls": (len(by["evaluator"]), 0),
        "pilot_judgments": (len(by["judge"]), 0),
        "pilot_wall_seconds": total(rows, lambda r: observed(r["timing"]["wall_seconds"])),
        "pilot_candidate_cost_usd": total(
            by["candidate"], lambda r: observed(r["usage"]["cost_usd_estimate"])
        ),
        "pilot_evaluator_tokens": total(by["evaluator"] + by["judge"], tokens),
    }
    return {
        k: {
            "used": used[k][0],
            "limit": limits.get(k),
            "unobserved_calls": used[k][1],
            "enforced": limits.get(k) not in (None, NOT_ENFORCED),
        }
        for k in LIMITS
    }


def worst_case(what, limits):
    """The most the next run of arm `what`, or the next `judgment`, can add
    to each counted or timed quantity, and the limits it follows from. None
    where no limit bounds it.

    A and O make one candidate call. B makes at most `arm_b_turns_per_run`
    (its candidate calls, the first one included), C `arm_c_rounds_per_run`
    (the candidate calls of its two sessions, revision 6).
    An exchange with the Client is at most `supervisor_revisions_per_reply`
    + 1 attempts of two calls, and a run has at most
    `client_questions_per_run` of them.

    Time is what the calls' `wall_seconds` add up to, and a call that times
    out is measured through `proc.GRACE` more, SIGTERM to SIGKILL. A
    judgment is one call: `judgment_timeout_seconds` + the grace. A run's
    calls never overlap (B's and C's evaluator calls are made between two
    candidate calls), none starts once `run_wall_seconds` has passed since the
    run began, and each is given at most the time that is left: so every
    call but the last ends within the run's wall limit, the last at most one
    grace past it, and the sum is at most `run_wall_seconds` + one grace,
    whatever each call's own `process_timeout_seconds` (to within the
    milliseconds the SIGKILL itself takes)."""
    grace = proc.GRACE
    if what == "judgment":
        names = ["judgment_timeout_seconds"]
        wall = limits["judgment_timeout_seconds"] + grace
        most = dict(zip(COUNTED + TIMED, (0, 0, 1, wall)))
    else:
        names, turns, evaluator = ["run_wall_seconds"], 1, 0
        if what in "BC":
            names += ["client_questions_per_run", "supervisor_revisions_per_reply"]
            attempts = limits["supervisor_revisions_per_reply"] + 1
            evaluator = limits["client_questions_per_run"] * 2 * attempts
        if what == "B":
            names.append("arm_b_turns_per_run")
            turns = limits["arm_b_turns_per_run"]
        if what == "C":
            names.append("arm_c_rounds_per_run")
            turns = limits["arm_c_rounds_per_run"]
        wall = limits["run_wall_seconds"] + grace
        most = dict(zip(COUNTED + TIMED, (turns, evaluator, 0, wall)))
    return most, {**{k: limits[k] for k in names}, "grace_seconds": grace}


def refusal(table, what, limits):
    """Why the next run of arm `what`, or the next `judgment`, may not
    start; None when it may."""
    most, inputs = worst_case(what, limits)
    for key, row in table.items():
        if not row["enforced"]:
            continue
        used, limit = row["used"], row["limit"]
        if row["unobserved_calls"]:
            return (
                f"the budget {key} cannot be shown to hold: {row['unobserved_calls']} call(s) "
                "on record reported no figure for it, and none is inferred"
            )
        add = most.get(key)
        if add is None:
            # usage: compared after the fact
            if used >= limit:
                return f"the budget {key} is reached: {used} used of {limit}"
        elif used + add > limit:
            return (
                f"the budget {key} would not hold: {used} used + {add} at most for the next "
                f"{what} > {limit} (from {json.dumps(inputs, sort_keys=True)})"
            )
