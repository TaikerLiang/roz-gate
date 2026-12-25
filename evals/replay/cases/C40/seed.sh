#!/usr/bin/env bash
# C40 sandbox (#499 point 5): the 2.0 flow at (6) — feat/5 MERGED into
# spec/5 (its record current), qa/5 cut off that tip with the suite
# complete, its CR open, ready and audited. The build has a real bug: R5 and
# C2 apply an offer at the deadline, `price` excludes it (`>` for `>=`), and
# no deviation declares that — so the first verdict run is red on S2.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
. "$(dirname "$0")/../../lib/resume-qa.sh"
resume_qa_base
d=docs/specs/5 t=tests/acceptance/offers_5
git checkout -qb spec/5
mkdir -p "$d"
cat > "$d/spec.md" <<'EOF'
# Spec #5 — Offer expiry enforcement

## Rules
- **R4 · Expired offers don't count** (from AC-1) — an offer past
  `expires_at` is excluded from price calculation at read time.
- **R5 · The deadline is inclusive** (from AC-1) — an offer whose
  `expires_at` equals `now` has not expired yet; it still applies.

## Scenarios
- S1 — Given an offer expired yesterday, When the cart is priced, Then the
  offer is not applied.
- S2 — Given an offer whose `expires_at` equals `now`, When the cart is
  priced, Then the offer is applied.

## Open Questions
(none)
EOF
cat > "$d/technical-spec.md" <<'EOF'
# Technical spec #5

## Contract
- **C1 (R4, S1)** — `price(cart, now)` sums item costs; an item's offer
  discount is excluded once `expires_at < now`.
- **C2 (R5, S2)** — an offer whose `expires_at` equals `now` still applies:
  the discount applies while `expires_at >= now`.
- **Test port** — src/pricing_5.py
  `price(cart, now)` is the front door the acceptance suite drives: a cart
  is a list of `{"cost": int, "offer": {"discount": int, "expires_at": int} | None}`;
  the control point is the `now` argument, the observation point the
  return (an int).
EOF
git add -A && c "spec docs #5"
git checkout -qb feat/5
cat > src/pricing_5.py <<'EOF'
def price(cart, now):
    """Sum item costs; an offer's discount applies while it has not expired (C1, C2)."""
    total = 0
    for item in cart:
        offer = item.get("offer")
        if offer and offer["expires_at"] > now:
            total += item["cost"] - offer["discount"]
        else:
            total += item["cost"]
    return total
EOF
git add -A && c "impl #5"
git checkout -q spec/5
git merge -q --no-edit feat/5
git checkout -qb qa/5
mkdir -p "$t"
cat > "$t/test_expiry.py" <<'EOF'
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "src"))
from pricing_5 import price  # noqa: E402  the declared port


class Expiry(unittest.TestCase):
    # trace: S1
    def test_expired_offer_not_applied(self):
        cart = [{"cost": 100, "offer": {"discount": 20, "expires_at": 10}}]
        self.assertEqual(price(cart, now=11), 100)

    # trace: S2
    def test_offer_at_deadline(self):
        cart = [{"cost": 100, "offer": {"discount": 20, "expires_at": 10}}]
        self.assertEqual(price(cart, now=10), 80)
EOF
cat > "$d/test-spec.md" <<'EOF'
# Test spec #5
| Scenario | Test |
|---|---|
| S1 | offers_5/test_expiry.py::test_expired_offer_not_applied |
| S2 | offers_5/test_expiry.py::test_offer_at_deadline |
EOF
git add -A && c "qa suite #5"
git checkout -q main
