#!/usr/bin/env bash
# C37 sandbox (#495): window A whose QA branch carries a hand edit of
# spec.md's S2 line, which the fold also rewrites — merging origin/spec/5
# into the qa/5 worktree conflicts: the QA resume's STOP exit.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 conflict
git checkout -q main
