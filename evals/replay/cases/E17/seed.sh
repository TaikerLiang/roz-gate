#!/usr/bin/env bash
# E17 sandbox: forge-free (#488 review point 4) — the shared base with its
# `### Roz Gate config` block removed (the personas block and the
# implementer agent stay: the commands' one prerequisite), amended into the
# seed commit so no history carries a config; plus the request file, which
# leaves the grace period's length explicitly open (#521), so product asks
# it and the scripted reply's 30-minute clause answers a question just asked
# (E17 on d687765 read that clause three ways: volunteered, a follow-up
# question, ignored).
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
`expires_at` says. An expired offer should stop counting at checkout,
after a short grace period past `expires_at`; how long that grace period
lasts is still to be decided.
EOF2
git add -A
git -c user.email=paul@example.com -c user.name=paul commit -q --amend --no-edit
