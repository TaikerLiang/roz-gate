#!/usr/bin/env bash
# C36 sandbox (#495): window A whose fold added R6/S3 — the receipt names
# an expired offer — while the port `price(cart, now)` returns an int and
# observes no receipt: the resumed qa's contract review finds a port gap,
# and the QA resume's outcome is (ii), back to spec review via B2.5.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 finding
git checkout -q main
