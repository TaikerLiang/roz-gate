#!/usr/bin/env bash
# C34 sandbox (#495): two stranded mid-flight resumes, both owed.
#   #5 — window A: the fold of Q1 is on spec/5, qa/5 never merged it, no
#        marker (ConsoleAPI #79's shape: stranded before the marker existed)
#   #6 — window B: qa/6 merged the fold and pushed S2's amended test, the
#        run died before CR-READY; its `· resuming qa` marker is outstanding
# patrol_issues_per_pass 2, so one pass can resume both; the case's second
# turn is a second pass that must dispatch nothing more for either.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 strand
resume_qa_issue 6 pushed
git checkout -q main
python3 "$1/bin/roz-config" patrol_issues_per_pass 2 > /dev/null
