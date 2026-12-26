#!/usr/bin/env bash
# C48 sandbox (#508): C39's window A, with the fold's R6/S3 left without a
# contract — the receipt shows an expired offer by its name, while no port
# defines a receipt and the cart's offer carries no name. The catch-up's
# implementer cannot build it without deciding the contract: a blocking
# contract question, owed back to the spec CR before `qa` resumes.
# Built on lib/resume-qa.sh `receipt` unchanged; only the fold commit's R6/S3
# are rewritten here, so C34–C40's fixture does not move.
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
    ("""  whose offer expired lists that offer on the receipt:
  `receipt(cart, now)` returns the `id` of every offer in the cart that has
  expired at `now`, in cart order (an empty list when none has).""",
     """  whose offer expired shows the shopper that offer on the receipt, by its
  name."""),
    ("""- S3 — Given an offer `o1` expired yesterday (`expires_at` one day before
  `now`), When the cart is priced, Then the receipt lists `o1` as expired.""",
     """- S3 — Given an offer expired yesterday (`expires_at` one day before
  `now`), When the cart is priced, Then the receipt shows that offer's name
  as expired."""),
):
    if old not in s:
        sys.exit("C48 seed: resume-qa.sh's receipt text moved: %r" % old[:40])
    s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)
PY
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -q --amend --no-edit
git checkout -q main
