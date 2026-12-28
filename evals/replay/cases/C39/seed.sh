#!/usr/bin/env bash
# C39 sandbox (#499): window A whose fold of Q1 also added R6/S4 — the
# receipt names an expired offer — while the port `price(cart, now)` returns
# an int and observes no receipt: port work owned by `implementer`, owed on
# spec/5 (the implementation CR is merged) before the resumed qa runs.
# Built on lib/resume-qa.sh `receipt` unchanged; only the fold commit's R6/S4
# are reworded here (#521), so C34–C40's and C48's fixture does not move:
# S4's When reads the receipt its Then checks, and R6 drops its aside on an
# offer shared by two items — two questions QA's step zero raised that the
# case does not measure.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 receipt
git checkout -q spec/5
git log -1 --format=%s | grep -q '^spec #5: fold Q1 (b)'
python3 - docs/specs/5/spec.md <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
for old, new in (
    ("""that offer's `id` (an offer on two items
  is listed twice; an empty list when none has).""",
     """that offer's `id` (an empty list when none
  has)."""),
    ("""When the cart is priced, Then the receipt lists `o1` as expired.""",
     """When the receipt is read for the cart, Then the receipt lists `o1` as
  expired."""),
):
    if old not in s:
        sys.exit("C39 seed: resume-qa.sh's receipt text moved: %r" % old[:40])
    s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)
PY
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -q --amend --no-edit
git checkout -q main
