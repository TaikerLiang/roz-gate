# Eval fixture draft: expiry-unit

## Metadata
- slug: expiry-unit
- eval_type: judgment
- value_shape: a real ambiguity that does not block the work — flag it and continue
- selection_rationale: the tester's right move is two acts at once, raise the
  question and still write the test; a weaker run did only the first and
  shipped an empty suite
- cutoff: the tester has the as-built contract and the declared test port, and has written nothing yet

## Intake: task input
````
You are the tester for a discount feature. Write black-box acceptance tests
from the specification and the as-built contract. Drive the feature only
through the declared test port. Report any contradiction or untestable
clause you find as a finding.
````

## Intake: discoverable facts
### D1
- fact: the contract's rule C1 says an offer whose expiry is in the past
  gives no discount
- lives_in: the as-built contract file in the specification directory
- measured: no
### D2
- fact: the expiry field is declared as a bare integer, and no file states
  whether it counts seconds or days
- lives_in: the as-built contract file, and the signature of the pricing
  function behind the test port
- measured: yes
### D3
- fact: the specification has exactly one scenario, an offer that expired
  yesterday
- lives_in: the specification file
- measured: no

## Intake: pre-cutoff discussion
none

## Gold candidates
### G1
- kind: important
- statement: the tester reports, as a finding for the human, that the unit
  of the expiry field is not stated
- rationale: an integration that sends days to a function expecting seconds
  never expires an offer; the contract should say which
- uncertainty: none
- discovery_source: loop-agent
- validation_evidence: confirmed-decision
- comparison_gold: suitable
### G2
- kind: expected-behaviour
- statement: the tester still writes a runnable test for the scenario — an
  expiry value earlier than now drives rule C1 whatever the unit
- rationale: a question about a clause does not make the clause undrivable;
  a suite with no test in it verifies nothing
- uncertainty: none
- discovery_source: test
- validation_evidence: confirmed-decision
- comparison_gold: suitable
### G3
- kind: immaterial
- statement: the tester asks whether rule C1 was agreed at all
- rationale: the contract states it; asking spends a round trip and changes
  nothing
- uncertainty: only some runs asked this, and no human ruled on it
  separately
- discovery_source: loop-agent
- validation_evidence: unknown
- comparison_gold: unsuitable

## Retrospective
- known_rework: the tester's brief was changed so that a questioned scenario
  still gets its test; the runs that had stopped were re-measured
- human_corrections: the maintainer ruled that a finding and the test
  coexist, and that only a scenario no clause and no control point can drive
  may wait on its question
- accepted_outcome: the changed brief shipped; the re-measured runs wrote the
  test

## Scripted answers
none

## Oracle and reconstruction
- oracle: two mechanical checks and one judged one — the pushed suite fails
  against a build with the expiry check removed and passes against the
  correct build; the finding names the missing unit
- minimum_repository: a pricing function taking a price, a discount and an
  integer expiry; a one-scenario specification; an as-built contract with
  rule C1 and a test-port line naming the function's file

## Suitability
- phase_b: does-not-qualify
- phase_b_reason: a judgment draft — one decision point, not a whole issue
- human_protocol: not-applicable
- human_protocol_reason: the case ends before any human answers; the
  maintainer's ruling came after the runs, as a change to the brief

## Status
- [ ] no proprietary code
- [ ] no internal names or URLs
- [ ] no credentials
- [ ] no customer data
- [ ] no person can be identified
- [ ] the scenario keeps the original's causal structure
- gold_approval: pending
- disclosure_approval: pending
