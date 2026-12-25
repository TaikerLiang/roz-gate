#!/usr/bin/env bash
# C36 sandbox (#495): window A whose fold moved R5 to "has expired" at the
# deadline while `## Glossary` still defines **expired** as strictly before
# `now`: the resumed qa's contract review finds a term conflict, and the
# QA resume's outcome is (ii), back to spec review via B2.5. The amendment
# follows the build — contract-only, no implementer catch-up owed (#499:
# the R6/S3 port gap this case once seeded is now the catch-up's, C39).
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
resume_qa_issue 5 finding
git checkout -q main
