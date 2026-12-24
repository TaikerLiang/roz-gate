#!/usr/bin/env bash
# C38 sandbox (#495): E9's end state one step on — Q1 is on spec/5's Open
# Questions, its thread answered (b) on the spec CR, nothing folded; qa/5
# carries the suite with S2 pending Q1. `/roz-gate:spec-answers 5` folds
# it and resumes QA through the QA resume (B2.9), uninterrupted.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 answered
git checkout -q main
