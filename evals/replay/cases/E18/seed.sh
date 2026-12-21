#!/usr/bin/env bash
# E18 sandbox: forge-free (#488 review point 4) — the shared base with its
# `### Roz Gate config` block removed (the personas block and the
# implementer agent stay: the commands' one prerequisite), amended into the
# seed commit so no history carries a config; plus the request file and
# its confirmed intake record.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
python3 - <<'PY'
import re
s = open("CLAUDE.md").read()
t = re.sub(r"### Roz Gate config\n.*?(?=### Roz Gate personas)", "", s, flags=re.S)
assert t != s and "### Roz Gate personas" in t
open("CLAUDE.md", "w").write(t)
PY
cat > request.md <<'EOF2'
# Offers should stop applying once they expire

Shoppers sometimes get a discount from an offer whose `expires_at` has
already passed: the checkout service applies an offer's discount whatever
`expires_at` says. An expired offer should stop counting at checkout.
EOF2
# The intake record /roz-gate:intake would have written, confirmed: Q1 ruled
# by the counterpart, Q2 left to the recommendation, one story, and the
# grace window left open — a decision the spec stage must raise.
cat > intake-record.md <<'EOF2'
# Intake record

## Request

# Offers should stop applying once they expire

Shoppers sometimes get a discount from an offer whose `expires_at` has
already passed: the checkout service applies an offer's discount whatever
`expires_at` says. An expired offer should stop counting at checkout.

## Questions

- **Q1** · When is expiry checked — when the cart is priced at checkout, or
  when the item was added?
  - Answer: when the cart is priced at checkout.
  - Provenance: `counterpart`
- **Q2** · Should the shopper be told why a discount disappeared?
  - Answer: go with the recommendation — no message for now; the total
    simply excludes the discount.
  - Provenance: `recommendation`

## Stories

### 1. Expired offers stop applying at checkout

As a shopper, I want an expired offer to stop discounting my cart at
checkout, so that the price I pay matches the offers that are running.

Acceptance criteria:
- [ ] At checkout, an offer whose `expires_at` has passed gives no discount.
- [ ] An offer that has not expired keeps its discount.

Proposed track: spec — a real decision is left to settle.

## Unresolved

- Whether an offer keeps applying for a grace period after `expires_at`,
  and for how long — not decided at intake.

## Status

confirmed
EOF2
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -q --amend --no-edit
