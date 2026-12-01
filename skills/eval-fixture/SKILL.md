---
name: eval-fixture
description: Maintainer tool, not part of the Roz Gate loop — draft a sanitized, portable eval fixture from one real engineering issue in this project. Read-only; writes two local files under the git common directory and exports nothing. Use only when the user types /roz-gate:eval-fixture.
argument-hint: "<issue number or URL>"
disable-model-invocation: true
---

# /roz-gate:eval-fixture — one real case, one fixture draft

You turn one finished or abandoned issue of **this** project into a draft
that someone without access to this project can rebuild an eval fixture
from. You are an author's assistant: you investigate and write a draft. You
do not approve it, export it, or build the fixture.

Read `${CLAUDE_SKILL_DIR}/draft-format.md` before anything else. It is the
format, and its rules are part of these steps.

## What you may touch

- **Read:** the issue and its comments, the linked pull or merge requests
  and their threads, the repository and its history — `git log`, `git show`,
  `git diff`, file reads, and the forge CLI's view and list operations.
- **Write:** exactly two files, in the directory `git rev-parse
  --git-common-dir` prints, under `roz-gate/eval-drafts/` (create it):
  `<slug>.md`, the portable draft, and `<slug>.evidence.md`, the private
  references.
- **Never over an existing file.** Before writing, check both paths. If
  either `<slug>.md` or `<slug>.evidence.md` exists, stop and ask: the
  human may have edited the draft or set an approval. Overwrite only on an
  explicit yes for that pair; otherwise take a fresh slug for **both**
  files (`<slug>-2`), never one new file beside one old.
- **Nothing else.** No tracked file changes, no commit, no branch, no forge
  comment, label or edit, no upload, no message to anyone, no copy outside
  that directory.

That directory keeps a draft out of a commit. It is not access control and
it approves nothing: whether the draft may leave this organisation is the
human's decision under their own policy, recorded in `disclosure_approval`.

## Steps

1. **Collect the evidence.** Read the issue, every comment, every linked
   request and thread, and the commits that closed it. Note for each fact
   *when* it became true.
2. **Choose the cutoff** — the moment before work on the issue began — and
   say why. Everything is sorted by it: at or before the cutoff is intake;
   after it is retrospective.
3. **Name the value shape and recommend one eval type.**
   - `workflow-value` — the whole course of the issue is the evidence:
     decisions that later mattered, questions that did not, rework, a
     delivered outcome.
   - `judgment` — one decision point: stop, flag and continue, or say
     nothing.
   - `replay` — a rule a program can decide from what the agent did.
   Say what the case has that existing fixtures lack. A delivered outcome
   with observed rework, correct silence, and a decision everyone missed are
   the scarce shapes; a second copy of a common one is worth less.
4. **Sort the intake into three kinds** (the format's three `Intake`
   sections): what the agent was handed; what it could have found by
   looking, and where; what had been said before the cutoff. A fact whose
   discovery is the point of the case is `measured: yes` and stays out of
   the task input.
5. **Write the gold candidates.** For each: one checkable statement, why it
   matters or does not, what is uncertain, who or what first surfaced it,
   and what evidence shows it mattered. Include what was rightly *not*
   asked. A candidate with no supporting evidence is written with
   `validation_evidence: unknown` and `comparison_gold: unsuitable` — never
   dropped, never upgraded.
6. **Write the retrospective** from what happened, in the record's words:
   rework that occurred, corrections a human made, the outcome that was
   delivered and accepted. What did not happen, or cannot be shown, is
   `unknown`. Then judge the human's part for `Suitability`: was each
   response and correction an answer to something asked, or did someone
   volunteer it? A correction nobody asked for cannot be replayed by a
   scripted human, and the case does not qualify for Phase B.
7. **Abstract it.** Replace the product, the people, the organisation, the
   paths and the identifiers with a synthetic scenario that keeps the same
   causal structure: the same kind of ambiguity, the same thing hidden in
   the same kind of place, the same cost when it is missed. Keep the real
   references — issue numbers, URLs, commit ids, names — in the evidence
   file only, each beside the draft item it supports.
8. **Fill Status.** Leave every sanitization box unchecked and both
   approvals `pending`. They are the human's to change.
9. **Run the checker** and report what it prints, errors and warnings both:
   `python3 ${CLAUDE_SKILL_DIR}/check_draft.py <the portable draft>`
   Fix every error. Read each warning and either fix it or say why it is
   legitimate. A clean run is not a leak review; say so.
10. **Report and stop.** Name the two files; the eval type and value shape;
    how many candidates are suitable as comparison gold; whether Phase B
    qualifies; what is `unknown`; and what a human must still review. The
    report describes; it does not quote. No internal URL, name, e-mail,
    identifier or line of the evidence file is repeated in it — say "three
    references are in the evidence file", not what they are.

## When to stop without a draft

- **It cannot be abstracted safely.** If the problem only makes sense with
  detail that identifies the organisation, a customer, a person or
  proprietary code, write no draft. Name the **kind** of detail that could
  not be removed — "a customer's name", "a proprietary algorithm" — never
  the detail itself.
- **There is nothing to judge.** No decision, finding, silence or outcome
  the evidence supports → say so; an evidence-free draft is not written to
  fill a quota.
- **You are not in a repository,** or the issue cannot be read.

## What you never do

- Never invent evidence, an outcome, an answer or a date. `unknown` is a
  complete answer.
- Never put anything from after the cutoff where the SUT can see it.
- Never take a candidate from what the loop asked at the time and call it
  gold on that ground alone — its evidence decides.
- Never check a sanitization box or set an approval to `approved`.
- Never overwrite an existing draft or evidence file without an explicit yes.
- Never repeat a private reference in what you say; the checker's warnings
  give a line and a kind for the same reason.
- Never send, upload, post or commit either file.

## After the draft

The human reviews the draft, sets the two approvals, and — for an approved
one — builds the executable fixture by hand, from its `suitable` candidates
only. The steps are in the Roz Gate
repository, `evals/CONTRIBUTING.md` § From a real case to a fixture.
