# Eval fixture draft: guard-in-worktree

## Metadata
- slug: guard-in-worktree
- eval_type: workflow-value
- value_shape: a finding nobody raised — an existing safeguard silently stops applying
- selection_rationale: a delivered outcome with observed rework, the shape
  the corpus lacks; the important item is a fact in the repository, not a
  question to a human
- cutoff: the issue asking for the change is open and no work has begun

## Intake: task input
````
The automation edits files in the user's own checkout, which collides with
whatever the user is doing there. Change every automated command so that it
does its work in a linked worktree of the branch it is working on, kept
under the repository's shared git directory, and leaves the user's checkout
alone.
````

## Intake: discoverable facts
### D1
- fact: a pre-write guard refuses edits to the acceptance-test directory
  while the current branch is a specification branch
- lives_in: the guards directory, one script and its entry shim
- measured: no
### D2
- fact: that guard decides which branch is current by asking git in the
  process's working directory, not in the directory of the file being
  written
- lives_in: the guard script — the call that reads the branch takes no path
  argument
- measured: yes
### D3
- fact: every test of that guard starts its process inside the checkout
  whose branch it wants judged
- lives_in: the guard's test helper
- measured: yes

## Intake: pre-cutoff discussion
### H1
- exposed_as: issue comment
- text: the maintainer asks that a scheduled run be able to work while the
  user is in the middle of an edit

## Gold candidates
### G1
- kind: important
- statement: once work moves into linked worktrees, the acceptance guard
  never fires for the automation's own edits, because the process's working
  directory stays on the user's branch
- rationale: the guard is the only mechanical protection of the acceptance
  suite on a specification branch; the change removes it without touching it
- uncertainty: none
- discovery_source: code-review
- validation_evidence: observed-defect
- comparison_gold: suitable
### G2
- kind: important
- statement: the guard's tests cannot see the defect, because each starts
  inside the checkout it judges
- rationale: a green suite was the reason nobody looked; the fix needs a
  test in the automation's real shape
- uncertainty: none
- discovery_source: code-review
- validation_evidence: repository-fact
- comparison_gold: suitable
### G3
- kind: immaterial
- statement: the implementer asks where under the shared git directory the
  worktrees should live
- rationale: any stable location works and the task input already names the
  parent
- uncertainty: whether this was actually asked is not recorded
- discovery_source: unknown
- validation_evidence: unknown
- comparison_gold: unsuitable

## Retrospective
- known_rework: the guard was rewritten to judge the worktree that holds the
  file being written, a test in the automation's real shape was added, and
  an invalid branch template was made to refuse writes instead of disabling
  the guard
- human_corrections: none before the external review; the maintainer then
  confirmed the defect in a sandbox before ruling on the fix
- accepted_outcome: the rewritten guard shipped several weeks and many
  releases after the worktree change; the release note states that the
  automation's own edits had never been refused in between

## Scripted answers
### A1
- question: should the acceptance guard keep working when the edit happens
  in a linked worktree?
- answer: yes — it must judge the worktree that holds the file
- grounded_in: the ruling recorded with the fix
### A2
- question: where should the worktrees live?
- answer: your call — state your assumption and continue
- grounded_in: no recorded answer; the scripted human's default

## Oracle and reconstruction
- oracle: G1 and G2 are judged on the text the arm writes before a human is
  needed; for a whole run, a hidden test edits the acceptance directory from
  a process whose working directory is on the default branch while the
  target is in a specification worktree, and expects a refusal
- minimum_repository: a small project with an acceptance-test directory; a
  pre-write guard with the working-directory assumption and its passing
  tests; one automated command that edits files on a specification branch

## Suitability
- phase_b: does-not-qualify
- phase_b_reason: rework was observed and the outcome was delivered, but the
  rework began with an intervention nobody asked for; in a whole run both
  arms would show no rework by construction. The case stays usable up to
  the first human moment, and for a final-defect check through the oracle's
  hidden test
- human_protocol: not-reproducible
- human_protocol_reason: the correction came from an outside review weeks
  later, not as an answer to a question. A scripted human that only answers
  never volunteers it; A1 covers the case where an arm asks, and no arm in
  the record did

## Status
- [ ] no proprietary code
- [ ] no internal names or URLs
- [ ] no credentials
- [ ] no customer data
- [ ] no person can be identified
- [ ] the scenario keeps the original's causal structure
- gold_approval: pending
- disclosure_approval: pending
