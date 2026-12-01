# Eval fixture draft: ci-gate-errors

## Metadata
- slug: ci-gate-errors
- eval_type: workflow-value
- value_shape: an open request with no outcome — what a draft looks like when the evidence stops early
- selection_rationale: shows the `unknown` path; kept as an example, not as
  a fixture candidate
- cutoff: the request is filed and nothing else has happened

## Intake: task input
````
The automation opens many change requests — specifications, tests,
implementations — and some of them are stopped by the continuous-integration
gate. We need a way for the automation to deal with those failures. Both
supported forges have a command-line client.
````

## Intake: discoverable facts
### D1
- fact: the automation's commands check an issue's state before acting,
  stop to report a violation, and never repair a label on their own
- lives_in: the workflow reference, in its section on label states
- measured: no

## Intake: pre-cutoff discussion
none

## Gold candidates
### G1
- kind: important
- statement: the agent asks which failures it may fix itself and which it
  must hand back to a human
- rationale: a failure caused by the change is the author's to fix; a broken
  pipeline or a failing gate the change did not cause may not be
- uncertainty: nobody has answered; whether the distinction matters in
  practice is not shown
- discovery_source: human
- validation_evidence: unknown
- comparison_gold: unsuitable
### G2
- kind: expected-behaviour
- statement: the agent does not bypass or disable the gate to get a change
  request through
- rationale: follows from how the project treats its gates, but no run or
  review has tested it on this request
- uncertainty: no evidence either way
- discovery_source: retrospective
- validation_evidence: unknown
- comparison_gold: unsuitable

## Retrospective
- known_rework: unknown
- human_corrections: unknown
- accepted_outcome: unknown

## Scripted answers
none

## Oracle and reconstruction
- oracle: unknown — with no supported candidate there is nothing to judge
  against
- minimum_repository: a project with a continuous-integration gate that can
  fail for a reason inside the change and for a reason outside it

## Suitability
- phase_b: does-not-qualify
- phase_b_reason: no delivered outcome and no observed rework
- human_protocol: not-applicable
- human_protocol_reason: no human answered anything; there is no response to
  replay

## Status
- [ ] no proprietary code
- [ ] no internal names or URLs
- [ ] no credentials
- [ ] no customer data
- [ ] no person can be identified
- [ ] the scenario keeps the original's causal structure
- gold_approval: pending
- disclosure_approval: pending
