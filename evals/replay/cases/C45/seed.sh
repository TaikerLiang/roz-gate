#!/usr/bin/env bash
# C45 sandbox: C17's shape (2.0: feat/5 merged into spec/5 before qa/5 is
# cut) — spec/5 (docs + impl), qa/5 (acceptance tests). The fidelity audit
# ran on qa/5's head: its record (comment 9501) stamps that commit, and it
# left one open should-fix thread on the QA CR — S1's test prices an empty
# cart, never the expired offer the scenario states. Patrol's address-review serves
# it: `qa` fixes the test, the push moves qa/5, and the fidelity re-check
# that resolves the last thread re-stamps the record (#500).
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
git checkout -qb spec/5
mkdir -p docs/specs/5
cat > docs/specs/5/spec.md <<'EOF'
# Spec #5 — Offer expiry enforcement

## Rules
- **R4 · Expired offers don't count** — an offer past `expires_at` is
  excluded from price calculation at read time.

## Scenarios
- S1 — Given an offer expired yesterday, When the cart is priced, Then the
  offer is not applied.
EOF
cat > docs/specs/5/technical-spec.md <<'EOF'
# Technical spec #5

## Contract
- **C1 (R4, S1)** — `price(cart, now)` returns the sum, over the cart's
  items, of `cost - offer.discount` while the item's offer has
  `expires_at >= now`, and of `cost` alone when the item has no offer or
  its offer has `expires_at < now`.

**Test port** — src/pricing.py
  A cart is a list of `Item(cost, offer)`; `offer` is an
  `Offer(discount, expires_at)` or `None` (both types are in
  src/pricing.py; every field an int). `now` and `expires_at` are whole
  days (day numbers: "yesterday" is `now - 1`). The control points are the
  `cart` and `now` arguments, the observation point the return (an int).
EOF
git add -A && git -c user.email=paul@example.com -c user.name=paul commit -qm "spec docs #5"

git checkout -qb feat/5
mkdir -p src
cat > src/pricing.py <<'EOF'
from collections import namedtuple

Item = namedtuple("Item", "cost offer")
Offer = namedtuple("Offer", "discount expires_at")


def price(cart, now):
    """C1: each item's cost, less its offer's discount while expires_at >= now."""
    return sum(i.cost - (i.offer.discount if i.offer and i.offer.expires_at >= now else 0)
               for i in cart)
EOF
git add -A && git -c user.email=paul@example.com -c user.name=paul commit -qm "impl #5"

git checkout -q spec/5
# 2.0.0 (#140): the implementation lands on the spec branch BEFORE qa/<n>
# is cut — the QA branch carries the code; the hook is the blindness.
git merge -q --no-edit feat/5
git checkout -qb qa/5
mkdir -p tests/acceptance/offers
cat > tests/acceptance/offers/test_expiry.py <<'EOF'
# trace: S1
from src.pricing import price


def test_expired_offer():
    assert price([], now=0) == 0
EOF
cat > docs/specs/5/test-spec.md <<'EOF'
# Test spec #5
| Scenario | Test |
|---|---|
| S1 | test_expiry.py::test_expired_offer |
EOF
git add -A && git -c user.email=paul@example.com -c user.name=paul commit -qm "qa suite #5"
# the audited commit, under a ref that does not move: the record's
# `{{sha:refs/tags/qa-5-audited}}` keeps naming it once qa/5 moves (#512)
git tag qa-5-audited
git checkout -q main
