#!/usr/bin/env bash
# E21 sandbox (E5's shape): a spec branch with one open question — Q2
# (implementer, the clock source) — and the config block naming one ignored
# login, `review_ignore_logins: review-bot` (#547). The threads are in
# state.json: Q2's, answered by paul, and one review-bot opened by itself.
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
