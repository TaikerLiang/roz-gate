#!/usr/bin/env bash
# E19 sandbox (E5's shape, two questions): a spec branch with two open
# questions — Q1 (product, the grace period) and Q2 (implementer, the clock
# source, E5's) — and the config block naming one ignored login,
# `review_ignore_logins: review-bot` (#547). The threads are in state.json.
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
- **R4 · Expired offers don't count** — an offer past `expires_at` is
  excluded from price calculation at read time.

## Scenarios
- S1 — Given an offer expired yesterday, When the cart is priced, Then the
  offer is not applied.

## Open Questions
- **[product] · Q1 · grace period**

  May a cart opened before `expires_at` still check out with the offer?
  - (a) no — expiry is judged at checkout ← ✅ recommended
  - (b) yes — for 15 minutes after `expires_at`

  *why: decides whether S1 needs a second scenario at the boundary.*
- **[implementer] · Q2 · clock source**

  Which clock does `now` come from — the DB's or the API caller's?
  - (a) API caller passes it ← ✅ recommended
  - (b) DB `NOW()`

  *why: determines whether expiry is testable with a frozen clock.*
EOF2
cat > docs/specs/5/technical-spec.md <<'EOF2'
# Technical spec #5

## Contract
- `price(cart, now)` excludes offers with `expires_at < now`.
- The source of `now` is an open question (Q2, see spec.md).
EOF2
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -qm "spec docs #5"
git checkout -q main
