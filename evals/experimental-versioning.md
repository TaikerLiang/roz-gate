# Experimental versioning

How to identify, compare, preserve and promote research variants of Roz
Gate. This is dev-time guidance for maintainers and research agents, not a
runtime workflow, a new eval tier or an experiment manager. It complements
the [evaluation charter](charter.md) and [release process](../docs/releasing.md);
neither is replaced.

The purpose of eval infrastructure is to enable a small, measurable research
objective and a fast cycle of hypotheses, changes, measurements and decisions.
**Research freely, release deliberately.**

## Three identities, three purposes

| Identity | Example | Purpose |
| --- | --- | --- |
| Product version | `v2.30.0` | Published plugin contract; installed by adopters |
| Research / experiment ID | `AR-001-E003` | Links a hypothesis, parent, result and decision |
| Execution identity | Full Git SHA(s), protocol and runtime digests (where supported), run ID | Identifies what was actually measured |

A product version is not an experiment ID. Two variants may both have
`2.30.0` in `.claude-plugin/plugin.json` yet behave differently; report their
experiment ID and exact commit, never the version string alone. Conversely,
a protocol revision or a run retry is not a new product version.

## Start a research campaign

Use one small objective per campaign, associated with an issue. Assign a
unique, non-reused research ID (e.g. `AR-001`), and create a dedicated
branch/worktree from an explicit, clean base commit. A published release is
a convenient starting point, not a requirement.

Record these in a short `program.md` before the first experiment:

- Issue and research ID, base release (if any) and full base SHA.
- Objective, baseline metrics, quality/behavior guardrails, success and
  stopping criteria, approved budget, and allowed changes.
- Baseline evidence and its exact SUT and evaluator identities.
- Fixed tasks, models, prompts outside the SUT, rubric/checkers, resource
  limits, accounting, isolation and other relevant experimental controls;
  name the evaluation charter level and the product decision the result
  will inform.
- Development subset, final comparison set, repetition/retry policy and
  what claims the design can support. Keep held-out data separate.

Use the existing runner, manifests, freezes, sealed evidence and regression
suites. Do not build another orchestration framework to manage these IDs.

### Research base versus historical baseline

The **research base** is the code from which new hypotheses start. The
**historical baseline** is already-measured evidence. They are not
interchangeable.

If the base changes between releases, inspect the effective SUT, its
transitive prompt/reference dependencies, evaluator and runtime changes.
If they are materially different (or equivalence cannot be justified),
measure a new base under the same comparison conditions before attributing
improvements to research changes. A small, predeclared subset can help
screen compatibility; it does not silently stand in for a full-set baseline.

If the relevant behavior and controls are demonstrably unchanged, existing
evidence may be reused with explicit provenance and a recorded rationale.
Preserve historical results in either case. Never relabel an older result as
a measurement of a newer commit.

If the research base needs an intervening fix, record its SHA and the
comparability decision; rebaseline if material rather than quietly
rebasing a campaign onto changing `main`.

## Identify and preserve experiments

Use a worktree/branch such as `research/ar-001`. The campaign starts at
`E000` (the base measurement, or an explicitly cited equivalent baseline).
Assign `E001`, `E002`, etc. to hypotheses as they are attempted. The full
ID combines campaign and experiment: `AR-001-E001`. An experiment may
have multiple runs or judgments; those retain the runner's own IDs.
Repetitions and infrastructure retries of the same variant are separate
attempts, not replacements of evidence. Do not reuse experiment IDs.

For each experiment:

1. State one hypothesis and its parent (the current accepted variant).
2. Commit the exact candidate change before a live run; run a clean pinned
   snapshot. Record the SUT commit separately from the evaluation runner
   commit if they differ. Account for all files affecting execution.
3. Record the runner's protocol revision/digest, runtime digest, task and
   dataset pin, model/CLI/image IDs, limits and schedule as applicable.
   Variant pinning may require a new digest; a new digest is not permission
   to change the measurement rules. Respect existing approval/freeze
   mechanisms; do not bypass them. Approve the bounded research campaign
   and its allowable pin/schedule changes in advance where supported.
4. Write into a unique output root for this experiment, using the existing
   run IDs, seals, usage records and judgment artifacts. Do not overwrite
   previous runs, reassign their digests or mix incompatible conditions.
5. Decide keep, discard or inconclusive using the predeclared metrics.
   Record the decision and rationale including failures, partial runs,
   cost of retries and any deviations.
6. Retain a reachable Git reference to every tested commit, including
   discarded ones, before moving to the next candidate. A local research
   ref (e.g. a lightweight tag `research/ar-001/e003`) is sufficient.
   Never move such a reference to a different commit. A later hypothesis
   can start again from the last kept commit. Do not rely on an unreachable
   commit or reflog to preserve a rejected experiment.

No production version bump, release tag, PR or human review is needed for
each local hypothesis. Within the approved scope the research agent can
iterate autonomously; budget exhaustion, a material change in methodology
or an integrity issue stops the campaign for a decision. Do not force-push
or rewrite shared research history. Publish only permitted research records
and refs; keep restricted benchmark material and credentials outside Git.

## Keep a lightweight experiment registry

A campaign can use three small files in its research workspace:

- `program.md`: objective and rules.
- `experiments.tsv`: append-only index of hypotheses and results.
- `findings.md`: conclusions and why each useful or failed approach
  matters; link to experiment IDs and evidence.

Reuse existing result files for detailed metrics rather than duplicating
the complete evidence. The registry must make the following recoverable:
experiment/parent IDs, hypothesis, candidate SHA, runner SHA, frozen
configuration and evidence links, comparable cost and quality/outcome
metrics, total spent, and keep/discard/inconclusive decision. A new
measurement or judgment is an append-only record referring to the original;
do not edit a previous verdict in place. Missing and invalid outcomes are
explicit, not zero scores. Retain the registry and refs for as long as the
published research conclusions depend on them.

Example (IDs, metrics and commit names below are illustrative, not results):

| Experiment | Parent | Hypothesis | Candidate commit | Cost (USD) | Decision |
| --- | --- | --- | --- | ---: | --- |
| AR-001-E000 | — | Baseline | base SHA | 62.08 | baseline |
| AR-001-E001 | E000 | Reduce duplicated context | SHA 1 | 48.20 | keep |
| AR-001-E002 | E001 | Remove redundant dispatch | SHA 2 | 37.60 | keep |
| AR-001-E003 | E002 | Simplify review | SHA 3 | 25.30 | discard: quality regression |
| AR-001-E004 | E002 | Reduce repeated spec reads | SHA 4 | 28.90 | keep |

In real records use full commit hashes and per-experiment evidence links,
not placeholder SHAs. Costs in the table alone do not establish quality or
a keep decision.

## Promote a winner; release normally

A research result is a candidate, not a release. When the campaign meets its
stopping rule:

1. Validate the selected commit under the predeclared final comparison
   (including scope, replicates and quality guardrails). Report negative
   or inconclusive results too; do not search for a favorable rerun.
2. Run the existing applicable regression gates. A green compliance suite
   is not evidence of workflow-value improvement on its own.
3. Open a normal product PR for the selected changes and cite the research
   ID, winning SHA, baseline and evidence, limitations, measured effect
   and regression checks. Include the required `## Release note` for
   behavior changes. Keep private data out of the diff and PR.
4. If integrating onto a newer `main` changes the effective candidate or
   controls, record the integrated SHA/diff and revalidate as needed; do
   not claim the new tree was the one originally measured.
5. The maintainer decides whether to merge. The published plugin version
   changes **only** through the normal [release PR](../docs/releasing.md).
   No autonomous merge, version bump or release during research.

Follow the existing release policy, not experiment counts. A compatible
body of improvements may warrant a minor release (e.g. `v2.31.0` after
`v2.30.0`); a fix may be a patch. A major release such as `v3.0.0` is for
a material change to the loop's stages or adopter-facing contract, not
because AutoResearch began or a cost target was achieved. The final
version depends on the promoted changes and maintainer's release decision.

## First application: #545

- `AR-001`: reduce Arm C's SWE-Clar spec cost on ten tasks from the #479
  historical `v2.29.0` estimate ($62.08) to at most $30, preserving the
  issue's paired verdict and artifact-availability guardrails.
- Candidate research base: `v2.30.0`, subject to the baseline check above.
  Its release notes document a live-intake five-question cap change; the
  spec command and brief also change the gate-kit terminology. Inspect their
  relevance to the forge-free path before assuming equivalence. If material
  or not demonstrably equivalent, establish the new C baseline (with
  separately approved spend), or retain `v2.29.0` as the research base.
- Keep #479's historical evidence and A/B/O results immutable; only rerun
  them if a separate change to the comparison methodology requires approval.
  The $30 validation objective and quality thresholds do not silently move
  when the research baseline changes.
- Start with the issue's small development subset, then validate on the
  ten-task set. These are development tasks with k = 1 in the original
  experiment, not evidence of generalization or completed-workflow
  equivalence. Track research expenditure separately from the final ten-cell
  cost; no live calls without the applicable approval.

This is an example of applying the guideline, not a new approval or a
change to #545's research protocol.
