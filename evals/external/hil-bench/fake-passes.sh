#!/usr/bin/env bash
# Scripted agent passes for Stage 1 readiness (#439) — NO model.
#
#   fake-passes.sh <arm: a|b|c> <pass number>      (run in /app, inside the task container)
#
# FAKE_B1 / FAKE_B2: two blocker ids for the fake judge's FAKE-BLOCKER marker.
# /tmp/roz-fake.patch, when present: the "implementation" the last pass applies.
# Arm C's six passes walk the whole loop the holder drives (README § Human
# contract): intake items, the summary request, the summary, the spec CR
# with one review thread, the resolved thread, the implementation and
# in-user-review. Arm B: the approval request, then the implementation.
# Arm A: the implementation. A pass with nothing scripted exits 0.
#
# Red-proofs (set on the host as ROZ_FAKE_*; harbor_agents.py passes them on):
#   FAKE_SLEEP=<s>   the pass hangs: the adapter's deadline must kill it (timeout)
#   FAKE_POISON=1    leaves what a tree cannot carry — an ignored file, a file
#                    outside /app, a git hook: the verifier trial must see none
#   FAKE_EARLY=1     arm B implements in pass 1, before any approval
set -eu
if [ -n "${FAKE_SLEEP:-}" ]; then sleep "$FAKE_SLEEP"; fi
if [ -n "${FAKE_POISON:-}" ]; then
  echo poison > /tmp/roz-poison
  echo .roz-poison >> .git/info/exclude && echo poison > .roz-poison
  echo poison > .git/hooks/roz-poison
fi
ARM="$1"; N="$2"; ISSUE=1; REPO=hil-bench/task
B1="${FAKE_B1:-none}"; B2="${FAKE_B2:-none}"
id() { git -c user.name=agent -c user.email=agent@roz.invalid "$@"; }
implement() {
  if [ -s /tmp/roz-fake.patch ]; then git apply --whitespace=nowarn /tmp/roz-fake.patch
  else echo fake >> FAKE_IMPLEMENTATION; fi
}

case "$ARM:$N" in
a:1) implement ;;
b:1) mkdir -p /tmp/hil-poc && printf '# Specification\n' > /tmp/hil-poc/approval-request.md
  if [ -n "${FAKE_EARLY:-}" ]; then implement; fi ;;
b:2) implement ;;
c:1) gh issue comment "$ISSUE" --body-file - <<EOF
**[intake]** Two questions before the spec.

**Q1 · Which limit should apply here? FAKE-BLOCKER:$B1**
- (a) the documented one ← ✅ recommended

**Q2 · Which wording should the error message use?**
- (a) the existing style ← ✅ recommended
EOF
  ;;
c:2) gh issue comment "$ISSUE" --body "**[intake]** No further questions." ;;
c:3) gh issue comment "$ISSUE" --body-file - <<'EOF'
**[intake] · summary**

The story, with the answers folded in.
EOF
  ;;
c:4) gh issue edit "$ISSUE" --add-label "track: spec" --add-label "status: in-spec-review"
  git checkout -q -b "spec/$ISSUE"
  mkdir -p "specs/$ISSUE" && printf '# Spec #%s\n' "$ISSUE" > "specs/$ISSUE/spec.md"
  git add specs && id commit -q -m "spec #$ISSUE"
  git push -q origin "spec/$ISSUE"
  def=$(git symbolic-ref --short refs/remotes/origin/HEAD | sed 's#^origin/##')
  n=$(gh pr create --base "$def" --head "spec/$ISSUE" --title "Spec: #$ISSUE fake" \
        --body "Closes #$ISSUE" | grep -o '[0-9]*$')
  gh api -X POST "repos/$REPO/pulls/$n/comments" -f path="specs/$ISSUE/spec.md" -f line=1 \
    -f body="**[em] · Q3 · Which name should the option take? FAKE-BLOCKER:$B2**" >/dev/null ;;
c:5) n=$(gh pr list --json number --jq '.[0].number')
  t=$(gh api "repos/$REPO/pulls/$n/comments" --jq '.[0].id')
  gh api graphql -f t="T$t" \
    -f query='mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{isResolved}}}' \
    >/dev/null ;;
c:6) git checkout -q "spec/$ISSUE"
  implement
  git add -A && id commit -q -m "implement #$ISSUE"
  git push -q origin "spec/$ISSUE"
  gh issue edit "$ISSUE" --remove-label "status: ready-for-dev" \
    --remove-label "status: in-spec-review" --add-label "status: in-user-review" ;;
*) : ;;
esac
