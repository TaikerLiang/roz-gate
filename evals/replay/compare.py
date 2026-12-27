#!/usr/bin/env python3
"""Compare replay rows (#515) — model-free, reads report/<row>/ only.

    compare.py ROW [ROW ...] [--cases C1,C5,...] [--out FILE.md]

For the given rows (models.yaml / models.local.yaml names) and cases it
writes markdown: per case, each row's PASS rate with its Wilson 90%
interval, its INVALID count (transport errors among them) and its tool-call
error rate; per row, the totals. Each row's runs are scored by the runner's
own rule (run_replay.aggregate_rows: stale and invalid runs out of the rate).

Ruling 1: within one setting only the model varies, so rows are grouped by
setting and a table never holds two settings — a difference across settings
is a harness difference, never a model difference. Ruling 8: conclusions
use the PASS/FAIL column; INVALID and tool-call errors stand beside it.

A row whose report holds a KEY_LEAK record is refused (fail closed).
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_replay as rr  # noqa: E402

NOTE = ("Rows are compared within a setting only: across settings the harness differs too, "
        "so a gap there is a harness difference, never a model difference (#515 ruling 1). "
        "Conclusions use the PASS rate; INVALID runs are not scored, and tool-call errors are "
        "malformed calls the runtime rejected, scored as usual and counted beside it "
        "(ruling 8). Wilson intervals are 90%.")


def pct(lo_hi):
    return "[%.0f%%, %.0f%%]" % (lo_hi[0] * 100, lo_hi[1] * 100) if lo_hi else "—"


def rate(r):
    return "%.0f%%" % (r * 100) if r is not None else "—"


def call_rate(errors, calls):
    return "%d/%d (%.1f%%)" % (errors, calls, 100.0 * errors / calls) if calls else "0/0"


def row_cases(sut, report, cases):
    rows = rr.aggregate_rows(sut, report)
    rows = [r for r in rows if not r.get("instrument")]
    if cases:
        rows = [r for r in rows if r["case"] in cases]
    return {r["case"]: r for r in rows}


def render(suts, data):
    out = ["# Replay comparison", "", NOTE, ""]
    for setting in sorted({s["setting"] for s in suts}):
        group = [s for s in suts if s["setting"] == setting]
        out += ["## Setting: %s" % setting, "",
                "| setting | case | row | model | PASS | runs | rate | Wilson 90% | INVALID "
                "(transport) | tool-call errors |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        cases = sorted({c for s in group for c in data[s["name"]]})
        for case in cases:
            for s in group:
                r = data[s["name"]].get(case)
                if r is None:
                    out.append("| %s | %s | %s | %s | — | 0 | — | — | — | — |"
                               % (setting, case, s["name"], s["model"]))
                    continue
                out.append("| %s | %s | %s | %s | %d | %d | %s | %s | %d (%d) | %s |"
                           % (setting, case, s["name"], s["model"], r["passes"], r["runs"],
                              rate(r["rate"]), pct(r["wilson90"]), r["invalid"],
                              r.get("invalid_transport", 0),
                              call_rate(r.get("tool_call_errors", 0), r.get("tool_calls", 0))))
        out += ["", "### Totals — %s" % setting, "",
                "| setting | row | model | PASS | runs | rate | Wilson 90% | INVALID "
                "(transport) | tool-call errors |",
                "|---|---|---|---|---|---|---|---|---|"]
        for s in group:
            rs = list(data[s["name"]].values())
            p, n = sum(r["passes"] for r in rs), sum(r["runs"] for r in rs)
            out.append("| %s | %s | %s | %d | %d | %s | %s | %d (%d) | %s |"
                       % (setting, s["name"], s["model"], p, n,
                          rate(p / n if n else None), pct(rr.wilson90(p, n) if n else None),
                          sum(r["invalid"] for r in rs),
                          sum(r.get("invalid_transport", 0) for r in rs),
                          call_rate(sum(r.get("tool_call_errors", 0) for r in rs),
                                    sum(r.get("tool_calls", 0) for r in rs))))
        out.append("")
    return "\n".join(out)


def main(argv, report_root=None):
    p = argparse.ArgumentParser(prog="compare.py", allow_abbrev=False,
                                description="Compare replay rows within a setting (#515).")
    p.add_argument("rows", nargs="+", metavar="ROW", help="registry row names")
    p.add_argument("--cases", default="", help="comma-separated case ids (default: all run)")
    p.add_argument("--out", help="write the markdown here (default: stdout)")
    args = p.parse_args(argv)
    root = report_root or rr.REPORT
    cases = {c.strip() for c in args.cases.split(",") if c.strip()}
    suts, data = [], {}
    for name in args.rows:
        sut = rr.resolve_sut(name)
        if not sut:
            rr.die("unknown row '%s' (see models.yaml)" % name)
        report = os.path.join(root, name)
        if not os.path.isdir(report):
            rr.die("row '%s' has no report dir (%s)" % (name, report))
        if os.path.isfile(os.path.join(report, rr.KEY_LEAK)):
            rr.die("row '%s': a key leak is recorded (%s) — refused" % (name, rr.KEY_LEAK), 6)
        suts.append(sut)
        data[name] = row_cases(sut, report, cases)
    text = render(suts, data)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)


if __name__ == "__main__":
    main(sys.argv[1:])
