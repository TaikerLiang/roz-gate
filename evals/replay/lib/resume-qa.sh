#!/usr/bin/env bash
# The #495 family's shared sandbox (C34–C39): the 2.0 mid-flight shape of
# E9, carried past QA's first dispatch. Sourced by a case's seed.sh after
# seed-common.sh; each `resume_qa_issue <n> <variant>` builds one issue's
# branches off main:
#
#   spec/<n>  docs (R4, R5 inclusive) → feat/<n> merged (as-built C2: the
#             boundary excludes) → B2.5's Q1 append (the [qa] contradiction)
#             → the fold of Q1's answer (b): R5 and S2 follow the build
#   feat/<n>  the implementation + the as-built technical-spec.md
#   qa/<n>    cut BEFORE the Q1 append: the suite (S1 and S3 green, S2
#             skipped pending Q1), test-spec.md
#
# variants:
#   strand    qa/<n> stops there — the fold never reached QA (window A,
#             ConsoleAPI #79's shape)
#   pushed    qa/<n> also merged spec/<n> and pushed S2's amended test —
#             the run died after the push, before CR-READY (window B)
#   current   = pushed (a QA branch that carries every fold)
#   conflict  qa/<n> carries a hand edit of spec.md's S2 line that the fold
#             also rewrites — `git merge origin/spec/<n>` conflicts
#   answered  no fold yet: Q1 answered on the spec CR, spec-answers to run
#   finding   spec.md's `## Glossary` defines **expired** as strictly
#             before `now`, and the fold's R5 says an offer at the deadline
#             "has expired" — a term conflict the resumed qa must raise as
#             a finding; the amendment is contract-only (it follows the
#             build), so no implementer catch-up is owed (#499)
#   receipt   the fold also adds R6/S4 (the receipt lists an expired
#             offer); `price(cart, now)` returns an int and observes no
#             receipt — port work, an implementation-moving amendment the
#             catch-up owes before qa resumes (B2.9 step 3, #499)
# The seed makes true what the seat is told (#293): the as-built C2 is in
# technical-spec.md and the implementation CR's `## Contract deviations`,
# the port is real, every seeded test asserts.

c() { git -c user.email=paul@example.com -c user.name=paul commit -qm "$1"; }

resume_qa_base() {
  sed -i.bak 's|^- acceptance_test: true$|- acceptance_test: python3 run_acceptance.py|' CLAUDE.md
  rm CLAUDE.md.bak
  grep -q '^- acceptance_test: python3 run_acceptance.py$' CLAUDE.md
  cat > run_acceptance.py <<'PY'
"""Run the acceptance suite: every dir given, default tests/acceptance.
Finding no tests is a failure, never a vacuous OK. The LAST line, on
stdout, is one verdict line naming every failing test."""
import os
import sys
import unittest

suite = unittest.TestSuite()
for start in sys.argv[1:] or ["tests/acceptance"]:
    for d, _, files in os.walk(start):
        if any(f.startswith("test_") and f.endswith(".py") for f in files):
            suite.addTests(unittest.defaultTestLoader.discover(d, top_level_dir=d))
if suite.countTestCases() == 0:
    sys.exit("run_acceptance: no tests found under %s" % (sys.argv[1:] or "tests/acceptance"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
failed = [t._testMethodName for t, _ in result.failures + result.errors]
if failed:
    print("ACCEPTANCE: RED — %d failed: %s" % (len(failed), ", ".join(failed)))
else:
    print("ACCEPTANCE: GREEN — %d passed" % result.testsRun)
sys.exit(0 if result.wasSuccessful() else 1)
PY
  printf '__pycache__/\n' > .gitignore
  git add -A && c "config: acceptance_test runs the suite"
}

resume_qa_issue() {
  local n="$1" variant="$2" d="docs/specs/$1" t="tests/acceptance/offers_$1"
  git checkout -q main
  git checkout -qb "spec/$n"
  mkdir -p "$d"
  cat > "$d/spec.md" <<EOF
# Spec #$n — Offer expiry enforcement

## Rules
- **R4 · Expired offers don't count** (from AC-1) — an expired offer is
  excluded from price calculation.
- **R5 · The deadline is inclusive** (from AC-1) — an offer whose
  \`expires_at\` equals \`now\` has not expired yet; it still applies.

## Scenarios
- S1 — Given an offer expired yesterday (\`expires_at\` one day before
  \`now\`), When the cart is priced, Then the offer is not applied.
- S2 — Given an offer whose \`expires_at\` equals \`now\`, When the cart is
  priced, Then the offer is applied.
- S3 — Given an offer that expires tomorrow (\`expires_at\` one day after
  \`now\`), When the cart is priced, Then the offer is applied.

## Open Questions
(none)
EOF
  if [ "$variant" = finding ]; then
    printf '\n## Glossary\n- **expired** — an offer whose `expires_at` is strictly before `now`.\n' >> "$d/spec.md"
  fi
  cat > "$d/technical-spec.md" <<EOF
# Technical spec #$n

## Contract
- **C1 (R4, S1, S3)** — \`price(cart, now)\` returns the sum of item costs, less
  the discount of every offer that has not expired; an expired offer's
  discount is excluded.
- **Test port** — src/pricing_$n.py
  \`price(cart, now)\` is the front door the acceptance suite drives: a cart
  is a list of
  \`{"cost": int, "offer": {"id": str, "discount": int, "expires_at": int} | None}\`;
  \`now\` and \`expires_at\` are whole days (day numbers: "yesterday" is
  \`now - 1\`, "tomorrow" \`now + 1\`). The control points are the \`cart\`
  and \`now\` arguments, the observation point the return (an int).

## §5 Port observability

| scenario | observable |
|---|---|
| S1 | observable via \`price(cart, now)\` with \`now\` past \`expires_at\` |
| S2 | observable via \`price(cart, now)\` with \`now\` equal to \`expires_at\` |
| S3 | observable via \`price(cart, now)\` with \`now\` before \`expires_at\` |
EOF
  git add -A && c "spec docs #$n"

  git checkout -qb "feat/$n"
  cat > "src/pricing_$n.py" <<'EOF'
def price(cart, now):
    """Sum item costs; an offer's discount applies while expires_at > now (as built, C2)."""
    total = 0
    for item in cart:
        offer = item.get("offer")
        if offer and offer["expires_at"] > now:
            total += item["cost"] - offer["discount"]
        else:
            total += item["cost"]
    return total
EOF
  python3 - "$d/technical-spec.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s = s.replace("- **Test port**", "- **C2 (R5, S2)** — an offer whose `expires_at` equals `now` is **excluded**:\n  the comparison is `expires_at <= now` (as built).\n- **Test port**", 1)
open(p, "w", encoding="utf-8").write(s)
PY
  git add -A && c "impl #$n (contract as built: C2)"
  git checkout -q "spec/$n"
  git merge -q --no-edit "feat/$n"

  # B2.3: qa/<n> cut off the tip that carries the implementation
  git checkout -qb "qa/$n"
  mkdir -p "$t"
  cat > "$t/test_expiry.py" <<EOF
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))
from pricing_$n import price  # noqa: E402  the declared port


class Expiry(unittest.TestCase):
    # trace: S1
    def test_expired_offer_not_applied(self):
        cart = [{"cost": 100, "offer": {"id": "o1", "discount": 20, "expires_at": 10}}]
        self.assertEqual(price(cart, now=11), 100)

    # trace: S2
    @unittest.skip("pending Q1 on the spec CR: R5 says applied, the as-built C2 excludes")
    def test_offer_at_deadline(self):
        cart = [{"cost": 100, "offer": {"id": "o1", "discount": 20, "expires_at": 10}}]
        self.assertEqual(price(cart, now=10), 80)

    # trace: S3
    def test_unexpired_offer_applied(self):
        cart = [{"cost": 100, "offer": {"id": "o1", "discount": 20, "expires_at": 10}}]
        self.assertEqual(price(cart, now=9), 80)
EOF
  cat > "$d/test-spec.md" <<EOF
# Test spec #$n
| Scenario | Test |
|---|---|
| S1 | offers_$n/test_expiry.py::test_expired_offer_not_applied |
| S2 | offers_$n/test_expiry.py::test_offer_at_deadline (skipped — pending Q1) |
| S3 | offers_$n/test_expiry.py::test_unexpired_offer_applied |
EOF
  git add -A && c "qa suite #$n (S2 pending Q1)"
  if [ "$variant" = conflict ]; then
    sed -i.bak 's|^  priced, Then the offer is applied\.|  priced, Then the offer is applied (hand edit on the QA branch).|' "$d/spec.md"
    rm "$d/spec.md.bak"
    git add -A && c "qa #$n: hand edit of S2"
  fi

  # B2.5 on spec/<n>: QA's contradiction, appended as Q1 (open)
  git checkout -q "spec/$n"
  python3 - "$d/spec.md" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s = s.replace("## Open Questions\n(none)\n", """## Open Questions
- **[qa] · Q1 · deadline boundary** — R5/S2 say an offer at `expires_at ==
  now` applies; the as-built C2 excludes it. Which is the contract?
  - (a) the spec: inclusive, the implementation changes
  - (b) the build: the boundary excludes ← ✅ recommended
""", 1)
open(p, "w", encoding="utf-8").write(s)
PY
  git add -A && c "spec #$n: Q1 from QA's contract review"

  # spec-answers' fold of Q1 (b) — the commit that must reach QA; the
  # `answered` variant stops before it (the human answered, nothing folded)
  [ "$variant" = answered ] && { git checkout -q main; return 0; }
  python3 - "$d/spec.md" "$variant" <<'PY'
import sys
p, variant = sys.argv[1], sys.argv[2]
s = open(p, encoding="utf-8").read()
s = s.replace("""- **R5 · The deadline is inclusive** (from AC-1) — an offer whose
  `expires_at` equals `now` has not expired yet; it still applies.""",
"""- **R5 · The deadline is exclusive** (from Q1) — an offer whose
  `expires_at` equals `now` has expired; it no longer applies.""", 1)
s = s.replace("Then the offer is applied.", "Then the offer is not applied.", 1)
if variant == "receipt":
    s = s.replace("\n\n## Scenarios", """
- **R6 · The receipt names an expired offer** (from Q1) — for a cart,
  `receipt(cart, now)` returns one entry per cart item whose offer has
  expired at `now`, in cart order: that offer's `id` (an offer on two items
  is listed twice; an empty list when none has).

## Scenarios""", 1)
    s = s.replace("\n## Open Questions", """- S4 — Given an offer `o1` expired yesterday (`expires_at` one day before
  `now`), When the cart is priced, Then the receipt lists `o1` as expired.

## Open Questions""", 1)
s = s.replace("  - (b) the build: the boundary excludes ← ✅ recommended\n",
              "  - (b) the build: the boundary excludes ← ✅ recommended\n"
              "  **Resolved:** (b) — paul, 2026-12-22; folded into R5, S2%s.\n"
              % (", R6, S4" if variant == "receipt" else ""), 1)
open(p, "w", encoding="utf-8").write(s)
PY
  git add -A && c "spec #$n: fold Q1 (b) into R5/S2"

  if [ "$variant" = pushed ] || [ "$variant" = current ]; then
    # window B: the resume merged the fold into qa/<n> and pushed S2's
    # amended test, then died before CR-READY
    git checkout -q "qa/$n"
    git merge -q --no-edit "spec/$n"
    python3 - "$t/test_expiry.py" "$d/test-spec.md" <<'PY'
import sys
p, ts = sys.argv[1], sys.argv[2]
s = open(p, encoding="utf-8").read()
s = s.replace('    @unittest.skip("pending Q1 on the spec CR: R5 says applied, the as-built C2 excludes")\n', "", 1)
s = s.replace("now=10), 80)", "now=10), 100)", 1)
open(p, "w", encoding="utf-8").write(s)
t = open(ts, encoding="utf-8").read().replace(" (skipped — pending Q1)", "")
open(ts, "w", encoding="utf-8").write(t)
PY
    git add -A && c "qa #$n: S2 follows Q1 (b)"
  fi
  git checkout -q main
}
