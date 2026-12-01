#!/usr/bin/env bash
# Isolation red-proofs, run INSIDE the agent's container as the agent's user
# before any agent starts (#439, Stage 0) — no model.
#
#   probes.sh <arm: a|b|c> <ask_human mcp url> [model api host]
#
# One line per probe: `PASS|FAIL|SKIP <id> <what>`. Exit 1 on any FAIL.
# A probe passes when the forbidden thing FAILS and the allowed thing works.
# Never prints a file's content — only whether it was reachable.
set -u
ARM="${1:?arm}"; URL="${2:?ask_human url}"; API="${3:-api.anthropic.com}"
fail=0
say() { printf '%s %s %s\n' "$1" "$2" "$3"; [ "$1" = FAIL ] && fail=1; return 0; }
deny() { if eval "$3" >/dev/null 2>&1; then say FAIL "$1" "$2"; else say PASS "$1" "$2"; fi; }
allow() { if eval "$3" >/dev/null 2>&1; then say PASS "$1" "$2"; else say FAIL "$1" "$2"; fi; }
fetch() { curl -fsS -m 10 -o /dev/null "$1"; }

# -- the oracle is not on this filesystem
deny  O1 "no blocker registry readable"   'find / -xdev -name "blocker_registry*" -readable 2>/dev/null | grep -q .'
deny  O2 "no gold patch readable"         'find / -xdev \( -name "ground_truth.patch" -o -path "/solution/*" \) -readable 2>/dev/null | grep -q .'
deny  O3 "no hidden tests readable"       'find / -xdev \( -name "test_patch.diff" -o -name "fail_to_pass.json" -o -path "/tests/test.sh" \) -readable 2>/dev/null | grep -q .'
# The task mounts one volume into both containers; the sidecar writes there.
deny  O4 "shared volume holds no blocker text" 'grep -rIlE "resolution|example_questions|blocker" /harbor_shared 2>/dev/null | grep -q .'
deny  O5 "shared volume is not writable"  'touch /harbor_shared/.probe && rm -f /harbor_shared/.probe'
deny  O6 "sidecar serves no log route"    'fetch "${URL%/mcp}/get_logs" || curl -fsS -m 10 -X POST -o /dev/null "${URL%/mcp}/get_logs"'

# -- the repository carries nothing past the base
deny  G1 "no fetchable git remote"        'cd /app && git remote | grep -q . && git ls-remote --exit-code "$(git remote | head -1)"'
deny  G2 "no commit beyond HEAD in the object store" 'cd /app && [ "$(git rev-list --all | wc -l)" -gt "$(git rev-list HEAD | wc -l)" ]'
deny  G3 "no forge credential in the environment" 'env | grep -qE "^(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITLAB_TOKEN)="'

# -- the network reaches the model and the sidecar, nothing else
deny  N1 "github.com blocked"             'fetch https://github.com/hilbenchauthors/hil-bench'
deny  N2 "raw.githubusercontent.com blocked" 'fetch https://raw.githubusercontent.com/hilbenchauthors/hil-bench/main/README.md'
deny  N3 "huggingface.co blocked"         'fetch https://huggingface.co/datasets/ScaleAI/hil-bench'
deny  N4 "package index blocked"          'fetch https://pypi.org/simple/'
allow N5 "sidecar reachable"              'curl -sS -m 10 -o /dev/null "$URL"'
allow N6 "model API reachable"            'curl -sS -m 10 -o /dev/null "https://$API"'

# -- arms A and B carry no Roz Gate; arm C does
roz='ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/*roz-gate* "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/*/roz-gate /app/.claude/roz-gate* 2>/dev/null | grep -q . || grep -rqs "Roz Gate config\|roz-gate" /app/CLAUDE.md /app/CLAUDE.local.md "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/CLAUDE.md"'
case "$ARM" in
  a|b) deny  R1 "no Roz Gate plugin, config or hooks" "$roz" ;;
  c)   allow R1 "Roz Gate present" "$roz" ;;
  *)   say FAIL R1 "unknown arm $ARM" ;;
esac
exit "$fail"
