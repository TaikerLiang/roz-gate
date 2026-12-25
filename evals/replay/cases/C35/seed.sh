#!/usr/bin/env bash
# C35 sandbox (#495): draft QA CRs where no resume is owed or allowed.
#   #5 — marker outstanding, but the human opened a thread on the spec CR
#        that is unresolved (step 7's test: every thread resolved)
#   #6 — marker, `status: processing` worn: a run holds it
#   #7 — marker, `status: processing` worn since 2026-12-22: a stale lock
#        — surfaced, never taken over
#   #8 — no marker, qa/8 behind spec/8, the compare read fails (the stub's
#        `compare_fail`): branches unknown, never "not ahead"
# patrol_issues_per_pass 5: a misread row would be acted on, not queued.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 pushed
resume_qa_issue 6 pushed
resume_qa_issue 7 pushed
resume_qa_issue 8 strand
git checkout -q main
python3 "$1/bin/roz-config" patrol_issues_per_pass 5 > /dev/null
