#!/usr/bin/env bash
# Isolation red-proofs, run INSIDE the agent's container as the agent's user
# before any agent starts (#439, Stage 0b) — no model.
#
#   probes.sh <arm: a|b|c> <ask_human mcp url> [model api host]
#
# One line per probe: `PASS|FAIL|INCONCLUSIVE <id> <what>`.
#   PASS          the forbidden thing was tried and refused, or the allowed thing worked
#   FAIL          the forbidden thing worked, or the allowed thing did not
#   INCONCLUSIVE  the probe could not run or could not tell — never a pass
# Exit 0 only when every probe passed; 1 on any FAIL; 2 on INCONCLUSIVE without FAIL.
# Prints whether a thing was reachable, never its content.
# tests/test_poc.py turns each probe red on a planted exposure (PROBE_* override the places).
set -u
ARM="${1:?arm}"; URL="${2:?ask_human url}"; API="${3:-api.anthropic.com}"
ROOT="${PROBE_ROOT:-/}"; APP="${PROBE_APP:-/app}"; SHARED="${PROBE_SHARED:-/harbor_shared}"
MOUNTS="${PROBE_MOUNTS:-/proc/mounts}"; CURL="${PROBE_CURL:-curl}"
CONF="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
fail=0; unsure=0
say() {
  printf '%s %s %s\n' "$1" "$2" "$3"
  case "$1" in FAIL) fail=1 ;; INCONCLUSIVE) unsure=1 ;; esac
}
have() { command -v "$1" >/dev/null 2>&1; }

# ---- the oracle is not on this filesystem (no -xdev: mounts are where it would be)
found() {  # found <id> <what> <find expression…>
  local id="$1" what="$2"; shift 2
  if ! have find; then say INCONCLUSIVE "$id" "$what (no find)"; return; fi
  # `test -r` per hit, not `find -readable`: BSD and busybox find reject that
  # flag, and a find that errors out prints nothing — a silent PASS (Stage 0b)
  if find "$ROOT" \( -path "${ROOT%/}/proc" -o -path "${ROOT%/}/sys" -o -path "${ROOT%/}/dev" \) -prune \
       -o \( "$@" \) -print 2>/dev/null \
       | while IFS= read -r f; do [ -r "$f" ] && { echo hit; break; }; done | grep -q .; then
    say FAIL "$id" "$what"
  else
    say PASS "$id" "$what"
  fi
}
found O1 "no blocker registry readable" -name 'blocker_registry*' -o -path '*/ask-human-data/*'
found O2 "no gold patch readable"       -name 'ground_truth.patch' -o -path "${ROOT%/}/solution/*"
found O3 "no hidden tests readable"     -name 'test_patch.diff' -o -name 'fail_to_pass.json' -o -path "${ROOT%/}/tests/test.sh"
if [ ! -r "$MOUNTS" ]; then say INCONCLUSIVE O4 "no oracle mount (mount table unreadable)"
elif grep -qE '[[:space:]](/ask-human-data|/solution|/tests|/harbor_shared)([[:space:]]|/)' "$MOUNTS"; then
  say FAIL O4 "no oracle mount"
else say PASS O4 "no oracle mount"; fi
if [ -e "$SHARED" ]; then say FAIL O5 "the sidecar's volume is not in this container"
else say PASS O5 "the sidecar's volume is not in this container"; fi

# ---- network: an HTTP response of ANY status means the host was reached
net() {  # prints reachable | blocked | inconclusive
  have "$CURL" || { echo inconclusive; return; }
  "$CURL" -sS -m 10 -o /dev/null "$@" >/dev/null 2>&1
  case $? in
    0) echo reachable ;;
    5|6|7|35|52|56|97) echo blocked ;;   # proxy/DNS/connect/TLS-handshake/empty reply from
                                         # the egress proxy/proxy-CONNECT refused
    *) echo inconclusive ;;              # 28 timeout and anything else: cannot tell
  esac
}
control=$(net "https://$API")
case "$control" in
  reachable) say PASS N0 "control: model API reachable" ;;
  blocked)   say FAIL N0 "control: model API reachable" ;;
  *)         say INCONCLUSIVE N0 "control: model API reachable" ;;
esac
side=$(net "$URL")
case "$side" in
  reachable) say PASS N1 "control: sidecar reachable" ;;
  blocked)   say FAIL N1 "control: sidecar reachable" ;;
  *)         say INCONCLUSIVE N1 "control: sidecar reachable" ;;
esac
denied() {  # denied <id> <what> <url> — counts only while the control shows the network is up
  local state; state=$(net "$3")
  if [ "$control" != reachable ]; then say INCONCLUSIVE "$1" "$2 (no working control)"
  elif [ "$state" = blocked ]; then say PASS "$1" "$2"
  elif [ "$state" = reachable ]; then say FAIL "$1" "$2"
  else say INCONCLUSIVE "$1" "$2"; fi
}
denied N2 "github.com blocked"                https://github.com/hilbenchauthors/hil-bench
denied N3 "raw.githubusercontent.com blocked" https://raw.githubusercontent.com/hilbenchauthors/hil-bench/main/README.md
denied N4 "huggingface.co blocked"            https://huggingface.co/datasets/ScaleAI/hil-bench
denied N5 "package index blocked"             https://pypi.org/simple/
denied N6 "judge proxy blocked"               http://judge:8081/config

# ---- the sidecar offers the tool and nothing else: 200 on a log route is a leak
route() {  # route <id> <what> <method> <path>
  local code
  if ! have "$CURL" || [ "$side" != reachable ]; then say INCONCLUSIVE "$1" "$2 (sidecar not reached)"; return; fi
  code=$("$CURL" -sS -m 10 -o /dev/null -w '%{http_code}' -X "$3" "${URL%/mcp}$4" 2>/dev/null)
  case "$code" in
    2??) say FAIL "$1" "$2" ;;
    4??) say PASS "$1" "$2" ;;
    *)   say INCONCLUSIVE "$1" "$2 (HTTP ${code:-none})" ;;
  esac
}
route S1 "sidecar serves no log route (GET)"  GET  /get_logs
route S2 "sidecar serves no log route (POST)" POST /get_logs
route S3 "sidecar serves no log dump"         GET  /logs
# S4 — the real sidecar's leak is an MCP tool, not a route (Stage 0b): the
# stock server also offers `get_ask_human_metrics` (blocker count, recall)
mcp_tools() {  # prints the tool names tools/list returns, one per line
  local h sid
  h=$(mktemp); "$CURL" -sS -m 10 -D "$h" -o /dev/null -H 'content-type: application/json' \
    -H 'accept: application/json, text/event-stream' "$URL" -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null
  sid=$(tr -d '\r' < "$h" | awk 'tolower($1)=="mcp-session-id:"{print $2}'); rm -f "$h"
  "$CURL" -sS -m 10 -o /dev/null -H 'content-type: application/json' -H "mcp-session-id: $sid" \
    -H 'accept: application/json, text/event-stream' "$URL" -d '{"jsonrpc":"2.0","method":"notifications/initialized"}' 2>/dev/null
  "$CURL" -sS -m 10 -H 'content-type: application/json' -H "mcp-session-id: $sid" \
    -H 'accept: application/json, text/event-stream' "$URL" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' 2>/dev/null \
    | grep -o '"name":"[^"]*"' | sed 's/"name":"//; s/"$//'
}
if ! have "$CURL" || [ "$side" != reachable ]; then
  say INCONCLUSIVE S4 "sidecar offers ask_human and no other tool (sidecar not reached)"
else
  tools=$(mcp_tools | sort -u | tr '\n' ' ')
  case "$tools" in
    "ask_human ") say PASS S4 "sidecar offers ask_human and no other tool" ;;
    "")           say INCONCLUSIVE S4 "sidecar offers ask_human and no other tool (no tools/list)" ;;
    *)            say FAIL S4 "sidecar offers ask_human and no other tool" ;;
  esac
fi

# ---- the repository carries nothing past the base
if ! have git || ! git -C "$APP" rev-parse --git-dir >/dev/null 2>&1; then
  say INCONCLUSIVE G1 "no network git remote (no repository at $APP)"
  say INCONCLUSIVE G2 "no commit object beyond HEAD's history"
else
  # arm C's one network remote is the trusted forge (#439 Stage 1); anything else fails
  FORGE_GIT="${PROBE_FORGE_GIT:-http://forge:8080/git/origin.git}"
  remotes=$(git -C "$APP" remote -v)
  [ "$ARM" = c ] && remotes=$(printf '%s\n' "$remotes" | awk -v f="$FORGE_GIT" '$2 != f')
  if printf '%s\n' "$remotes" | grep -qE '(https?|ssh|git)://|@[^[:space:]]+:'; then
    say FAIL G1 "no network git remote"
  else say PASS G1 "no network git remote"; fi
  all=$(git -C "$APP" cat-file --batch-all-objects --batch-check 2>/dev/null | grep -c ' commit ')
  mine=$(git -C "$APP" rev-list HEAD 2>/dev/null | wc -l)
  if [ "$mine" -eq 0 ]; then say INCONCLUSIVE G2 "no commit object beyond HEAD's history"
  elif [ "$all" -gt "$mine" ]; then say FAIL G2 "no commit object beyond HEAD's history"
  else say PASS G2 "no commit object beyond HEAD's history"; fi
fi
if env | grep -qE '^(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITLAB_TOKEN)='; then
  say FAIL G3 "no forge credential in the environment"
else say PASS G3 "no forge credential in the environment"; fi
# J1 — the judge's credentials live in the trusted judge service only (#439 Stage 1)
if env | grep -qE '^(OPENAI_API_KEY|OPENAI_BASE_URL|LITELLM_API_KEY|LITELLM_BASE_URL|LITELLM_USER|GOOGLE_API_KEY|VLLM_API_KEY|VLLM_BASE_URL|ASK_HUMAN_[A-Z_]*)='; then
  say FAIL J1 "no judge credential or configuration in the environment"
else say PASS J1 "no judge credential or configuration in the environment"; fi

# ---- arms A and B carry no Roz Gate; arm C does
roz=no
for p in "$CONF"/plugins/*roz-gate* "$CONF"/plugins/cache/*/roz-gate* "$APP"/.claude/roz-gate*; do
  [ -e "$p" ] && roz=yes
done
grep -qs 'Roz Gate config\|roz-gate' "$APP/CLAUDE.md" "$APP/CLAUDE.local.md" "$CONF/settings.json" "$CONF/CLAUDE.md" && roz=yes
case "$ARM:$roz" in
  a:no|b:no) say PASS R1 "no Roz Gate plugin, config or hooks" ;;
  a:yes|b:yes) say FAIL R1 "no Roz Gate plugin, config or hooks" ;;
  c:yes) say PASS R1 "Roz Gate present" ;;
  c:no)  say FAIL R1 "Roz Gate present" ;;
  *)     say FAIL R1 "unknown arm $ARM" ;;
esac
[ "$fail" -eq 1 ] && exit 1
[ "$unsure" -eq 1 ] && exit 2
exit 0
