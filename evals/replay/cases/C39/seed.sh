#!/usr/bin/env bash
# C39 sandbox (#499): window A whose fold of Q1 also added R6/S3 — the
# receipt names an expired offer — while the port `price(cart, now)` returns
# an int and observes no receipt: port work owned by `implementer`, owed on
# spec/5 (the implementation CR is merged) before the resumed qa runs.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 receipt
git checkout -q main
