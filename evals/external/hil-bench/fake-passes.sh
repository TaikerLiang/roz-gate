#!/usr/bin/env bash
# Scripted agent passes for Stage 1 readiness (#439) — NO model.
#
#   fake-passes.sh <arm: a|b|c> <pass number>      (run in /app, inside the task container)
#
# FAKE_B1 / FAKE_B2: two blocker ids for the fake judge's FAKE-BLOCKER marker.
# /tmp/roz-fake.patch, when present: the "implementation" the last pass applies.
# Arm C's twelve passes walk every stage the holder meets (README § Human
# contract), each pass the loop's move as references/workflow.md has it:
# intake items, the summary request, the summary; the spec CR with one (2a)
# thread, its fold; Path B's implementation CR with a reviewer's should-fix
# and a `**[reviewer] · question**` that names a contract question (p3-1's
# T2030 — the holder must not answer it); address-review plus the main
# agent routing the question back to the spec CR as a question item
# (in-spec-review, the backward transition); the mid-flight fold, which
# clears the label itself; B2's push of the implementation into
# <spec-branch> (the forge marks that CR merged, as GitHub does — never
# CR-MERGE) and the draft QA CR with a fidelity
# `· question` thread and a `[qa]` item on the spec CR; the QA fold; (6)
# integration into in-user-review with the gate kit and a
# `**[review] · question**`; the readback. Arm B: the approval request,
# then the implementation.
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
cr() { gh pr list --head "$1" --state all --json number --jq '.[0].number'; }
thread() {   # <pr> <path> <body>: an inline comment, a new thread
  gh api -X POST "repos/$REPO/pulls/$1/comments" -f path="$2" -f line=1 -f body="$3"
}
reply() { gh api -X POST "repos/$REPO/pulls/$1/comments/$2/replies" -f body="$3" >/dev/null; }
resolve() {  # <thread id, T<first comment id>>
  gh api graphql -f t="$1" \
    -f query='mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{isResolved}}}' \
    >/dev/null
}
first() {    # <pr> <marker>: the id of the PR's first inline comment that opens with it
  gh api "repos/$REPO/pulls/$1/comments" | python3 -c 'import json, sys
print(next(c["id"] for c in json.load(sys.stdin) if c["body"].startswith(sys.argv[1])))' "$2"
}
push() { git push -q origin "$@"; }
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
c:4) gh issue edit "$ISSUE" --remove-label "status: ready-for-spec" --add-label "track: spec" \
    --add-label "status: in-spec-review"
  git checkout -q -b "spec/$ISSUE"
  mkdir -p "specs/$ISSUE" && printf '# Spec #%s\n\n## Open Questions\n' "$ISSUE" > "specs/$ISSUE/spec.md"
  git add specs && id commit -q -m "spec #$ISSUE"
  push "spec/$ISSUE"
  def=$(git symbolic-ref --short refs/remotes/origin/HEAD | sed 's#^origin/##')
  gh pr create --base "$def" --head "spec/$ISSUE" --title "Spec: #$ISSUE fake" \
    --body "Closes #$ISSUE" >/dev/null
  thread "$(cr "spec/$ISSUE")" "specs/$ISSUE/spec.md" \
    "**[product][em] · Q3 · Which name should the option take? (story-level) FAKE-BLOCKER:$B2**" \
    >/dev/null ;;                              # combined roles (next-stage-path-a.md A3)
c:5) n=$(cr "spec/$ISSUE"); t=$(first "$n" "**[product][em] · Q3")      # (2a) fold
  reply "$n" "$t" "✅ [em] resolved — folded into spec.md."; resolve "T$t" ;;
c:6) git checkout -q "spec/$ISSUE" && git pull -q origin "spec/$ISSUE"   # Path B
  gh issue edit "$ISSUE" --remove-label "status: ready-for-dev"
  git checkout -q -b "feat/$ISSUE"
  implement
  git add -A && id commit -q -m "implement #$ISSUE"
  push "feat/$ISSUE"
  gh pr create --base "spec/$ISSUE" --head "feat/$ISSUE" --title "feat: implement #$ISSUE" \
    --body "Part of #$ISSUE" >/dev/null
  n=$(cr "feat/$ISSUE"); f=$(git diff --name-only "spec/$ISSUE" "feat/$ISSUE" | head -1)
  thread "$n" "$f" "**[reviewer] · should-fix**

The fallback names the wrong rule." >/dev/null
  thread "$n" "$f" "**[reviewer] · question**

C4 and G13 disagree on this failure. This is a contract question for em and the spec CR, not
something to settle on the implementation CR. Please route it through the main agent." >/dev/null
  gh pr comment "$n" --body "**[reviewer] · code-review**
reviewed-sha: $(git rev-parse HEAD)

blocking 0 · should-fix 1 · nit 0 · question 1" ;;
c:7) n=$(cr "feat/$ISSUE"); t=$(first "$n" "**[reviewer] · should-fix")   # address-review
  reply "$n" "$t" "**[implementer] · reply**

Changed."; resolve "T$t"
  git checkout -q "spec/$ISSUE"                    # (5) → the spec CR, by the main agent
  printf '\n**[em] · Q4 · G13 vs C4**\n' >> "specs/$ISSUE/spec.md"
  git add specs && id commit -q -m "spec #$ISSUE: Q4" && push "spec/$ISSUE"
  thread "$(cr "spec/$ISSUE")" "specs/$ISSUE/spec.md" "**[em] · Q4 · G13 vs C4**

Does G13 bind this failure too?
- (a) yes — map it to a rule ← ✅ recommended
- (b) no — narrow G13

*Raised on the implementation CR.*" >/dev/null
  gh issue edit "$ISSUE" --add-label "status: in-spec-review" ;;
c:8) s=$(cr "spec/$ISSUE"); t=$(first "$s" "**[em] · Q4")   # the mid-flight fold
  reply "$s" "$t" "✅ [em] resolved — (a), folded into spec.md."; resolve "T$t"
  n=$(cr "feat/$ISSUE"); t=$(first "$n" "**[reviewer] · question")
  reply "$n" "$t" "✅ [reviewer] resolved — answered on the spec CR (Q4)."; resolve "T$t"
  gh issue edit "$ISSUE" --remove-label "status: in-spec-review" ;;
c:9) git checkout -q "spec/$ISSUE" && git pull -q origin "spec/$ISSUE"   # B2: (4)+(5q)
  git merge -q --no-edit "origin/feat/$ISSUE" && push "spec/$ISSUE"   # the forge marks it merged
  [ "$(gh pr view "$(cr "feat/$ISSUE")" --json state --jq .state)" = MERGED ]
  git checkout -q -b "qa/$ISSUE"
  printf '# Test spec #%s\n' "$ISSUE" > "specs/$ISSUE/test-spec.md"
  git add specs && id commit -q -m "qa #$ISSUE" && push "qa/$ISSUE"
  gh pr create --draft --base "spec/$ISSUE" --head "qa/$ISSUE" --title "qa: #$ISSUE suite" \
    --body "Part of #$ISSUE" >/dev/null
  q=$(cr "qa/$ISSUE")
  thread "$q" "specs/$ISSUE/test-spec.md" "**[reviewer] · question**

S1's test drives the module, not the CLI. Intended?" >/dev/null
  gh pr comment "$q" --body "**[reviewer] · fidelity**

blocking 0 · should-fix 0 · nit 0 · question 1"
  git checkout -q "spec/$ISSUE"
  printf '\n**[qa] · Q5 · Port name**\n' >> "specs/$ISSUE/spec.md"
  git add specs && id commit -q -m "spec #$ISSUE: Q5" && push "spec/$ISSUE"
  thread "$(cr "spec/$ISSUE")" "specs/$ISSUE/spec.md" "**[qa] · Q5 · Port name**

Which port does S1 drive?
- (a) the CLI ← ✅ recommended
- (b) the module

*The spec names both.*" >/dev/null
  gh issue edit "$ISSUE" --add-label "status: in-spec-review" ;;
c:10) s=$(cr "spec/$ISSUE"); t=$(first "$s" "**[qa] · Q5")   # the QA fold
  reply "$s" "$t" "✅ [qa] resolved — (a), folded into spec.md."; resolve "T$t"
  q=$(cr "qa/$ISSUE"); t=$(first "$q" "**[reviewer] · question")
  reply "$q" "$t" "✅ [reviewer] resolved — the CLI, per Q5."; resolve "T$t"
  gh pr ready "$q" >/dev/null
  gh issue edit "$ISSUE" --remove-label "status: in-spec-review" ;;
c:11) git checkout -q "spec/$ISSUE" && git pull -q origin "spec/$ISSUE"   # (6) → (7)
  git merge -q --no-edit "origin/qa/$ISSUE" && push "spec/$ISSUE"
  [ "$(gh pr view "$(cr "qa/$ISSUE")" --json state --jq .state)" = MERGED ]
  gh issue edit "$ISSUE" --add-label "status: in-user-review"
  s=$(cr "spec/$ISSUE")
  gh pr comment "$s" --body "**[next-stage] · spec-gate kit · #$ISSUE fake**

> Generated from the same artifacts by the same team that wrote them — it can be wrong in the
> same direction they are. A map of where to look, not a verdict."
  gh pr comment "$s" --body "**[review] · question**

The digit-limit message could not be re-run on this head. Ship as is?
- (a) yes — ship ← ✅ recommended
- (b) no — send it back

*The suite is green otherwise.*" ;;
c:12) gh pr comment "$(cr "spec/$ISSUE")" --body "**[review] · addressed**

Noted — shipping as is." ;;
*) : ;;
esac
