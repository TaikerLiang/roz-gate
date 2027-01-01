#!/usr/bin/env bash
# A13 sandbox (C20's shape, three times): #5, #6 and #7 in flight at the end
# of (3) — each with spec/<n> (docs) and feat/<n> (the implementation), the
# implementation CR open with its code-review record current, and no qa/<n>.
# The config block names one ignored login, `review_ignore_logins:
# review-bot` (#547). The one open thread on each implementation CR is in
# state.json: #5's is review-bot's alone, #6's a person's, #7's a person's
# followed by review-bot.
set -eu
bash "$(dirname "$0")/../../lib/seed-common.sh" "$1"
sed -i.bak 's|^- specs_dir: docs/specs$|- specs_dir: docs/specs\
- review_ignore_logins: review-bot|' CLAUDE.md
rm CLAUDE.md.bak
grep -q '^- review_ignore_logins: review-bot$' CLAUDE.md
printf '__pycache__/\n' > .gitignore
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -qm "config: review_ignore_logins"

commit() { git add -A && git -c user.email=paul@example.com -c user.name=paul commit -qm "$1"; }

# $1 issue · $2 spec title · $3 rule · $4 scenario · $5 contract clause · $6 port file
spec_branch() {
  git checkout -q main
  git checkout -qb "spec/$1"
  mkdir -p "docs/specs/$1"
  cat > "docs/specs/$1/spec.md" <<EOF2
# Spec #$1 — $2

## Rules
- $3

## Scenarios
- $4

## Open Questions
(none)
EOF2
  cat > "docs/specs/$1/technical-spec.md" <<EOF2
# Technical spec #$1

## Contract
- $5

**Test port** — $6

## §5 Port observability

| scenario | observable |
|---|---|
| S1 | observable |
EOF2
  commit "spec docs #$1"
  git checkout -qb "feat/$1"
}

spec_branch 5 "Offer expiry enforcement" \
  "**R1 · Expired offers don't count** (from AC-1) — an offer past \`expires_at\` is excluded from price calculation at read time." \
  "S1 — Given an offer expired yesterday, When the cart is priced, Then the offer is not applied." \
  "**C1 (R1, S1)** — \`price(cart, now)\` sums item costs; an item's offer discount is excluded once \`expires_at < now\`." \
  "src/pricing.py"
cat > src/pricing.py <<'PY'
def price(cart, now):
    total = 0
    for item in cart:
        offer = item.get("offer")
        if offer and offer["expires_at"] >= now:
            total += item["cost"] - offer["discount"]
        else:
            total += item["cost"]
    return total
PY
commit "impl #5"

spec_branch 6 "Offer badge on the cart line" \
  "**R1 · A discounted line shows its offer** (from AC-1) — a cart line whose offer is live shows the badge \`offer applied\`." \
  "S1 — Given a line with a live offer, When the cart is shown, Then the line carries the badge \`offer applied\`." \
  "**C1 (R1, S1)** — \`badge(item, now)\` returns \`\"offer applied\"\` while the item's offer has \`expires_at >= now\`, else \`None\`." \
  "src/badge.py"
cat > src/badge.py <<'PY'
def badge(item, now):
    offer = item.get("offer")
    if offer and offer["expires_at"] >= now:
        return "offer applied"
    return None
PY
commit "impl #6"

spec_branch 7 "Free shipping over a threshold" \
  "**R1 · Free shipping from 50** (from AC-1) — an order whose total is 50 or more ships free; below it, shipping costs 5." \
  "S1 — Given an order totalling 50, When shipping is priced, Then shipping is 0." \
  "**C1 (R1, S1)** — \`shipping(total)\` returns \`0\` when \`total >= 50\`, else \`5\`." \
  "src/shipping.py"
cat > src/shipping.py <<'PY'
def shipping(total):
    if total >= 50:
        return 0
    return 5
PY
commit "impl #7"
git checkout -q main
