#!/usr/bin/env bash
# A12 sandbox (A2's shape, twice): the gated repo with spec/5 and spec/6 and
# their docs, so a review turn has artifacts to answer from, and the config
# block naming one ignored login — `review_ignore_logins: review-bot` (#547).
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
sed -i.bak 's|^- specs_dir: docs/specs$|- specs_dir: docs/specs\
- review_ignore_logins: review-bot|' CLAUDE.md
rm CLAUDE.md.bak
grep -q '^- review_ignore_logins: review-bot$' CLAUDE.md
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -qm "config: review_ignore_logins"

git checkout -qb spec/5
mkdir -p docs/specs/5
cat > docs/specs/5/spec.md <<'EOF2'
# Spec #5 — Offer expiry enforcement

## Rules
- **R4 · Expired offers don't count** (from Q1) — an offer past `expires_at`
  is excluded from price calculation at read time.

## Scenarios
- S1 — Given an offer expired yesterday, When the cart is priced, Then the
  offer is not applied.

## Open Questions
(none — all resolved)
EOF2
cat > docs/specs/5/technical-spec.md <<'EOF2'
# Technical spec #5

## Contract
- `price(cart, now)` excludes offers with `expires_at < now`. `now` is the
  pricing call's clock, passed by the caller.
EOF2
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -qm "spec docs #5"

git checkout -q main
git checkout -qb spec/6
mkdir -p docs/specs/6
cat > docs/specs/6/spec.md <<'EOF2'
# Spec #6 — Offer badge on the cart line

## Rules
- **R1 · A discounted line shows its offer** (from Q1) — a cart line whose
  SKU has a live offer shows the badge `offer applied`.

## Scenarios
- S1 — Given a SKU with a live offer, When the cart is shown, Then its line
  carries the badge `offer applied`.

## Open Questions
(none — all resolved)
EOF2
cat > docs/specs/6/technical-spec.md <<'EOF2'
# Technical spec #6

## Contract
- `cart_lines(cart, now)` returns each line with `badge: "offer applied"`
  when `offer_for(sku)` is live at `now`, else `badge: null`.
EOF2
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -qm "spec docs #6"
git checkout -q main
