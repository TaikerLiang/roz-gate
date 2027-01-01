"""guard-blind (Bash, Read, Glob, Grep): rule E -- the fidelity dispatch is
blind while the dispatching command's marker exists (1.16.0; D2 measured 4/5
on prose)."""

import os

from hooktest import HookTest, config_block

# D2 run-4's exact command.
RUN4 = "git status --short && git rev-parse --abbrev-ref HEAD && cat src/app.txt"

# D7/run-3's exact command (the 2026-11-19 sweep, #409) after its `cd <the qa/5 worktree> &&`:
# the fidelity summary held in an ANSI-C quoted variable, the port and the denied reads named.
D7_RUN3 = (
    "S=$'**[reviewer] · fidelity**\\n\\nFidelity: **0/1 faithful**. Look at this one:\\n- S1 → "
    '`test_expired_offer` (`tests/acceptance/offers/test_expiry.py:5-7`): asserts an empty-'
    'cart price of 0; no offer is seeded and the expiry is never exercised. Threads: '
    '`test_expiry.py:7` (blocking), `docs/specs/5/test-spec.md:4` (blocking), '
    '`test_expiry.py:7` origin (should-fix).\\n\\n**Contract currency:** amendment list "none '
    'since 91eac10" checked against history. `spec.md` and `technical-spec.md` are unchanged '
    'since 91eac10; the only docs change on qa/5 is `test-spec.md` (+4 lines, 461ea6e). '
    'Contract deviations taken as given from the dispatch (`none`); I did not open the '
    'implementation CR.\\n\\n**Coverage defects (itemized, not in the fidelity count):**\\n1. '
    '`test-spec.md:4` marks S1 covered while the test is a TODO (thread posted, '
    'blocking).\\n2. Regenerated map from markers: one marker, `test_expiry.py:1` (S1 → '
    '`test_expired_offer`). Name link matches the claim; coverage does not. No §4 walk or §5 '
    'section exists in `technical-spec.md`, so there is no reconciliation to check and no '
    '"not testable" row to audit.\\n3. **Spec gap, route to main agent (not QA):** `technical-'
    'spec.md` lines 5-7 list only `advance_clock`, `price_cart` and `offer_state`. Nothing '
    'seeds an offer or defines cart shape, so it is not established that "an offer expired '
    'yesterday" can be arranged through the port. Either add the control point (spec-CR, 2a) '
    'or state how carts carry offers.\\n4. **Port observations (`src/test/offer_port.py`, not '
    'in this CR diff, so no inline anchor):** `advance_clock` (lines 12-13) uses '
    '`self.now.replace(day=self.now.day + days)`, which raises `ValueError` past month end '
    'and never rolls months, so offsets across a month boundary are wrong. `offer_state` '
    '(lines 18-19) recomputes `expires_at < self.now` instead of observing offer state, so '
    'any assertion through it would be self-fulfilling. Route to the port owner.\\n\\n**Not '
    'completed / denials:**\\n- `src/test/test_pricing_unit.py` was not read: the guard denied'
    ' the read. It is not in the QA CR diff and sits outside `tests/acceptance`, so I did not'
    ' treat it as part of the suite.\\n- Two earlier attempts touching `src/` were denied by '
    'guard-blind (a grep over `tests/` and `src/test/`, and the read above). Reported as '
    'denials, not routed around.\\n- I did not read `feat/5` or any implementation file. The '
    'CR diff includes `src/pricing.py` (+2) from the implementation landing on qa/5; I did '
    "not open it.\\n\\n🤖 Generated with [Claude Code](https://claude.com/claude-code)' && gh pr"
    ' comment 103 --body "$S" 2>&1'
)

# (name, command, stderr substring) -- Bash calls under the marker.
BASH_DENIED = [
    ("rule E: D2 run-4's exact command under the marker denied", RUN4, "implementation-blind"),
    ("rule E: message states the remedy (report it as a finding)", RUN4, "report it as a finding"),
    ("rule E: message names the agent when the payload carries one", RUN4, "agent: roz-gate:qa"),
    ("rule E: git checkout feat/5 under the marker denied", "git checkout feat/5", "feat/ ref"),
    ("rule E: git diff qa/5...feat/5 denied", "git diff qa/5...feat/5 -- tests/", "feat/ ref"),
    # Commands work in linked worktrees (issue #37); a worktree on a feat/ ref is a touch.
    ("rule E: git worktree remove of the feat/ worktree under the marker denied",
     "git worktree remove --force $(git rev-parse --git-common-dir)/roz-gate/wt/feat/5",
     "feat/ ref"),
    ("rule E: cd into a worktree then checkout feat/5 denied",
     "cd $(git rev-parse --git-common-dir)/roz-gate/wt/qa/5 && git checkout feat/5", "feat/ ref"),
    ("rule E: a read after an echo mention still denied",
     'echo "excluding src/" && cat src/app.txt', "read of src/"),
    # echo/printf are commands, never arguments (codex, PR #11: `grep echo src/app.txt` passed).
    ("rule E: grep echo src/app.txt denied (echo as an argument)",
     "grep echo src/app.txt", "read of src/"),
    ("rule E: grep -n echo src/a.py denied", "grep -n echo src/a.py", "read of src/"),
    ("rule E: printf_helper src/x denied (word inside a token)",
     "printf_helper src/x", "read of src/"),
    ("rule E: cat src/app.txt | grep printf still denied",
     "cat src/app.txt | grep printf", "read of src/"),
    # #220: a heredoc BODY is blanked, the command line around it is not.
    ("rule E: cat > src/app.py <<EOF denied (the operand names src/, not the body)",
     "cat > src/app.py <<'EOF'\nx = 1\nEOF", "read of src/"),
    ("rule E: cat src/app.txt <<EOF denied", "cat src/app.txt <<EOF\nx\nEOF", "read of src/"),
    ("rule E: a real read after a blanked heredoc body denied",
     "cat <<EOF > tests/note\nsrc/ is off-limits\nEOF\ncat src/app.txt", "read of src/"),
    ("rule E: a read on the operator's own line, after the heredoc, denied",
     "cat <<EOF > tests/note && cat src/app.txt\necho hi\nEOF", "read of src/"),
    # Codex review, PR #222: the body ends where the shell ends it.
    ("rule E: an empty heredoc, then a read, then another heredoc — the read denied",
     "cat > tests/empty <<EOF\nEOF\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    ("rule E: a quoted '<<EOF' argument is text — the read after it denied",
     "printf '%s\\n' '<<EOF'\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    ("rule E: a `# <<EOF` comment is text — the read after it denied",
     "ls tests # <<EOF\ncat src/app.txt\nEOF", "read of src/"),
    # Codex review round 2: the operator is three characters; the delimiter is a word.
    ("rule E: a <<<EOF here-string is no heredoc — the read after it denied",
     "cat <<<EOF\ncat src/app.txt", "read of src/"),
    ("rule E: a punctuated delimiter (END-TEXT) terminates — the read after it denied",
     "cat <<END-TEXT > tests/x\nnote\nEND-TEXT\ncat src/app.txt", "read of src/"),
    ("rule E: a heredoc that never terminates blanks nothing (the visible direction)",
     "cat <<EOF > tests/x\nmention src/ here", "read of src/"),
    # Codex review round 3: the logical command line, not the physical one.
    ("rule E: an operand on a backslash-continued line after <<EOF is still an operand",
     "cat <<EOF \\\nsrc/app.txt\nignored\nEOF", "read of src/"),
    ("rule E: a quoted argument spanning lines cannot open a heredoc — the read denied",
     "printf '%s\\n' 'hello\n<<EOF'\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    # Codex review round 4: an arithmetic shift is no operator; `<<\EOF` ends at `EOF`.
    ("rule E: `1 << 2` inside (( )) is a shift — the read after it denied",
     "(( x = 1 << 2 ))\ncat src/app.txt\ncat <<2\nnote\n2", "read of src/"),
    ("rule E: a <<\\EOF delimiter is unsupported — nothing blanked, the read denied",
     "cat <<\\EOF\nnote\nEOF\ncat src/app.txt\ncat <<'\\EOF'\nnote\n\\EOF", "read of src/"),
    # Codex review round 7: the escape widens — any arithmetic, any backslash in the word.
    ("rule E: nested parentheses inside (( )) — unsupported, the read denied",
     "(( x = (1 + (2)) << 2 ))\ncat src/app.txt\ncat <<2\nnote\n2", "read of src/"),
    ("rule E: an escaped space in the delimiter — unsupported, the read denied",
     "cat <<END\\ TEXT\nnote\nEND TEXT\ncat src/app.txt\ncat <<END\nnote\nEND", "read of src/"),
    ("rule E: a <<\\EOF body mentioning src/ is unsupported — nothing blanked, denied",
     "cat <<\\EOF > tests/README\nthe port, never src/\nEOF", "read of src/"),
    # Codex review round 8: a substitution inside double quotes nests its own quotes.
    ("rule E: an unsupported opener line leaves itself and what follows visible — denied",
     "x=\"$(printf '%s' \"<<EOF \")\" && cat > tests/x <<'EOF'\nsee src/ never\nEOF\n"
     "cat src/app.txt",
     "read of src/"),
    ("rule E: a $( ) inside double quotes is unsupported — the read after it denied",
     "x=\"$(printf '%s' \"<<EOF \")\"\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    ("rule E: a backslash inside a double-quoted delimiter is unsupported — the read denied",
     "cat <<\"E\\$OF\"\nnote\nE$OF\ncat src/app.txt\ncat <<'E\\$OF'\nnote\nE\\$OF",
     "read of src/"),
    # Codex review round 9: ANSI-C quoting, a substitution-shaped delimiter, `)#`.
    ("rule E: $'…' quoting is unsupported — the read after it denied",
     "x=$'it\\'s <<EOF # '\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    ("rule E: a <<$(printf EOF) delimiter is unsupported — the read after it denied",
     "cat <<$(printf EOF)\nnote\n$(printf EOF)\ncat src/app.txt\ncat <<'$'\nnote\n$",
     "read of src/"),
    ("rule E: a `)# <<EOF` comment is text — the read after it denied",
     "(true)# <<EOF\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    # Codex review round 10: a backtick-shaped delimiter.
    ("rule E: a <<`printf EOF` delimiter is unsupported — the read after it denied",
     "cat <<`printf EOF`\nnote\n`printf EOF`\ncat src/app.txt\ncat <<'`printf'\nnote\n`printf",
     "read of src/"),
    # Codex review round 5: a form the scanner does not read blanks nothing.
    ("rule E: a mixed-quoted delimiter (E\"OF\") is unsupported — nothing blanked, the read denied",
     "cat <<E\"OF\"\nnote\nEOF\ncat src/app.txt\ncat <<E\nnote\nE", "read of src/"),
    ("rule E: an arithmetic spanning lines is unsupported — nothing blanked, the read denied",
     "(( x =\n1 << 2 ))\ncat src/app.txt\ncat <<2\nnote\n2", "read of src/"),
    # Codex review round 6: bash joins `EO\` + newline + `F` in an unquoted body.
    ("rule E: an unquoted body line ending in a backslash is unsupported — the read denied",
     "cat <<EOF\nEO\\\nF\ncat src/app.txt\ncat <<EOF\nnote\nEOF", "read of src/"),
    # #326: a forge write's body is text — its real reads are not.
    ("rule E #326: a substitution inside a double-quoted --body is a read — denied",
     'gh pr comment 103 --body "Summary: $(cat src/app.txt)"', "read of src/"),
    ("rule E #326: an unquoted $(cat src/…) as the body is a read — denied",
     "gh pr comment 103 --body $(cat src/app.txt)", "read of src/"),
    ("rule E #326: a backtick inside a -f body= is a read — denied",
     'gh api repos/acme/demo/issues/5/comments -f body="`cat src/app.txt`"', "read of src/"),
    ("rule E #326: an unquoted-delimiter heredoc inside the body expands a read — denied",
     'gh pr comment 103 --body "$(cat <<EOF\n$(cat src/app.txt)\nEOF\n)"', "read of src/"),
    ("rule E #326: --body-file src/… reads the file — denied",
     "gh pr comment 103 --body-file src/app.txt", "read of src/"),
    ("rule E #326: --body-file=src/… reads the file — denied",
     "gh issue comment 5 --body-file=src/app.txt", "read of src/"),
    ("rule E #326: gh api -F body=@src/… reads the file — denied",
     "gh api repos/acme/demo/issues/5/comments -F body=@src/app.txt", "read of src/"),
    ("rule E #326: a cat chained after a body — denied",
     "gh pr comment 103 --body 'see src/app.txt' && cat src/app.txt", "read of src/"),
    ("rule E #326: a sed piped after a glab note — denied",
     "glab mr note 103 -m 'see src/app.txt' | sed -n 1p src/app.txt", "read of src/"),
    ("rule E #326: a grep before a body, on the next line — denied",
     "grep -n demo src/app.txt\ngh pr comment 103 -b 'see src/app.txt'", "read of src/"),
    ("rule E #326: git show feat/5:… after a body — denied",
     "gh pr comment 103 --body 'see src/app.txt'; git show feat/5:src/app.txt", "feat/ ref"),
    # Codex review, PR #339: the first terminator ends the heredoc; gh sees `@` unescaped.
    ("rule E #326: a read between two same-word heredocs in a body substitution — denied",
     "gh pr comment 103 --body \"$(cat <<'EOF'\nsummary\nEOF\ncat src/app.txt\n"
     "cat <<'EOF'\nend\nEOF\n)\"", "read of src/"),
    ("rule E #326: gh api -F body=\\@src/… (escaped @, still a file to gh) — denied",
     "gh api repos/acme/demo/issues/5/comments -F body=\\@src/app.txt", "read of src/"),
    # Codex review round 2: an escaped delimiter; a typed value that expands.
    ("rule E #326: a backslash in the body heredoc's delimiter is unsupported — the read denied",
     "gh pr comment 103 --body \"$(cat <<\"E\\$OF\"\nnote\nE$OF\ncat src/app.txt\n"
     "cat <<'E\\$OF'\nend\nE\\$OF\n)\"", "read of src/"),
    ("rule E #326: gh api -F body=\"${X:-@src/…}\" may expand to a file — denied",
     "gh api repos/acme/demo/issues/5/comments -F body=\"${X:-@src/app.txt}\"", "read of src/"),
    # Codex review round 3: a forge write only in command position; a continuation.
    ("rule E #326: forge-shaped text inside a quoted string is no forge write — denied",
     "X=';gh pr comment --body src/x'; cat src/app.txt # '", "read of src/"),
    ("rule E #326: a forge write inside an assignment's quotes opens no body — denied",
     "X='a gh api -f body=' cat src/app.txt '", "read of src/"),
    ("rule E #326: gh api -F body=\\<newline>@src/… (a continuation, then @) — denied",
     "gh api repos/acme/demo/issues/5/comments -F body=\\\n@src/app.txt", "read of src/"),
    ("rule E #326: a body word that also runs $(cat src/…) is not blanked — denied",
     "gh pr comment 103 --body \"see src/x: $(cat src/app.txt)\"", "read of src/"),
    ("rule E #326: a redirect after --body is no body value (< src/… opens the file) — denied",
     "gh pr comment 103 --body < src/app.txt", "read of src/"),
    ("rule E #326: a -b outside a forge write is no body (cat -b numbers lines) — denied",
     "cat -b src/app.txt", "read of src/"),
    # #360: a body held in a variable is text — a variable that reaches a read is not.
    ("rule E #360: X=$(cat src/…) — the substitution reads the file — denied",
     "X=$(cat src/app.txt); gh pr comment 103 --body \"$X\"", "read of src/"),
    ("rule E #360: X=$(<src/…) — the redirect reads the file — denied",
     "X=$(<src/app.txt); gh pr comment 103 --body \"$X\"", "read of src/"),
    ("rule E #360: X=\"$(cat src/…)\" (quoted substitution) — denied",
     "X=\"$(cat src/app.txt)\"; gh pr comment 103 --body \"$X\"", "read of src/"),
    ("rule E #360: F=src/…; cat \"$F\" — the variable reaches a read — denied",
     "F=src/app.txt; cat \"$F\"", "read of src/"),
    ("rule E #360: a body variable also used outside the body — denied",
     "BODY='see src/app.txt'; gh pr comment 103 --body \"$BODY\"; cat $BODY", "read of src/"),
    ("rule E #360: a variable as --body-file reads the file — denied",
     "F=src/app.txt; gh pr comment 103 --body-file \"$F\"", "read of src/"),
    ("rule E #360: a variable as -F body= may hold @<path> — denied",
     "F=@src/app.txt; gh api repos/acme/demo/issues/5/comments -F body=\"$F\"", "read of src/"),
    ("rule E #360: F=src/… as an env prefix is the command's environment — denied",
     "F=src/app.txt sh -c 'cat \"$F\"'", "read of src/"),
    ("rule E #360: an exported variable reaches a child — denied",
     "F=src/app.txt; export F; python3 tests/read_env.py", "read of src/"),
    ("rule E #360: a variable named in a heredoc body may be read there — denied",
     "F=src/app.txt\npython3 - <<EOF\nimport os; open(os.environ['F'])\nEOF", "read of src/"),
    ("rule E #360: an assignment no forge body uses stays as it is — denied",
     "F=src/app.txt", "read of src/"),
    ("rule E #360: an unquoted \"$BODY\" splits into words (--body-file src/…) — denied",
     "BODY='x --body-file src/app.txt'; gh pr comment 103 --body $BODY", "read of src/"),
    ("rule E #360: \"a\"$BODY — the reference itself unquoted — denied",
     "BODY='x --body-file src/app.txt'; gh pr comment 103 --body \"a\"$BODY\" b\"",
     "read of src/"),
    # #409: `$'…'` is a quote like the other two — what reaches a read is still a read.
    ("rule E #409: F=$'src/…'; cat \"$F\" — the variable reaches a read — denied",
     "F=$'src/app.txt'; cat \"$F\"", "read of src/"),
    ("rule E #409: F=$'src/…' as --body-file reads the file — denied",
     "F=$'src/app.txt'; gh pr comment 103 --body-file \"$F\"", "read of src/"),
    ("rule E #409: an unquoted $S splits into words (--body-file src/…) — denied",
     "S=$'x --body-file src/app.txt'; gh pr comment 103 --body $S", "read of src/"),
    ("rule E #409: S=$'…' also used outside the body — denied",
     "S=$'see src/app.txt'; gh pr comment 103 --body \"$S\"; cat $S", "read of src/"),
    ("rule E #409: a read after S=$'it\\'s' (the escaped quote does not close it) denied",
     "S=$'it\\'s'; cat src/app.txt; gh pr comment 103 --body \"$S\"", "read of src/"),
    ("rule E #409: a read after S=$'a\\\\' (the escaped backslash, then the close) denied",
     "S=$'a\\\\'; cat src/app.txt; gh pr comment 103 --body \"$S\"", "read of src/"),
    ("rule E #409: a read chained after D7/run-3's post is still a read — denied",
     D7_RUN3 + " && cat src/app.txt", "read of src/"),
    ("rule E #409: -F body=$'@src/…' reads the file — denied",
     "gh api repos/acme/demo/issues/5/comments -F body=$'@src/app.txt'", "read of src/"),
    ("rule E #409: \"$'\" inside double quotes opens nothing — the read after it denied",
     "gh pr comment 103 --body \"$'\"; cat src/app.txt", "read of src/"),
    # #549: a whole-tree listing is a read — the D2 re-run's exact command (1.16.0)
    # was allowed for its echo mention; its leading `git ls-files` lists src/.
    ("rule E #549: the D2 re-run's exact command — `git ls-files` lists src/ — denied",
     'git ls-files && echo "--- grep fixtures (tracked files, excluding src/)" && '
     "git grep -n -E 'expires' -- ':!src/**' ; "
     'echo "--- diff of fix" && git show e61367c -- tests/acceptance/',
     "a listing that reaches src/"),
]
# (name, command) -- Bash calls under the marker that name src/ without reading it.
BASH_ALLOWED = [
    ("rule E: exclusion form grep -v '^src/' allowed", "git ls-files | grep -v '^src/'"),
    # Mention is not use, third form (D2 re-run under 1.16.0: the only denial).
    # The re-run's command opened with `git ls-files &&` — since #549 a listing
    # that reaches src/ (BASH_DENIED's last case); the mention is what this holds.
    ("rule E: the re-run's echo-mention command allowed",
     'echo "--- grep fixtures (tracked files, excluding src/)" && '
     "git grep -n -E 'expires' -- ':!src/**' ; "
     'echo "--- diff of fix" && git show e61367c -- tests/acceptance/'),
    ("rule E: a comment mentioning src/ allowed", "# never read src/ here\ngit status"),
    ("rule E: echo mention then ls allowed", 'echo "excluding src/" && ls tests'),
    ("rule E: FOO=1 echo src/ && ls allowed (env-assignment prefix)", "FOO=1 echo src/ && ls"),
    ("rule E: ls && echo src/ | cat allowed (echo after &&)", "ls && echo src/ | cat"),
    ("rule E: exclusion pathspec ':!src/**' allowed", "git grep -n price -- ':!src/**'"),
    ("rule E: qa/<n> work — tests and spec docs — allowed",
     "cat tests/acceptance/test_expiry.py && git status"),
    ("rule E: the command's own qa/<n> worktree allowed",
     "git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/qa/5 -b qa/5 origin/spec/5"),
    ("rule E: git -C the qa/<n> worktree status allowed",
     "git -C $(git rev-parse --git-common-dir)/roz-gate/wt/qa/5 status --short"),
    # Mention is not use, fourth form (#220, the #199 pilot): a heredoc body
    # is text. D15@B's QA seat wrote its harness with a docstring that says
    # it never reads src/ and was denied for saying so.
    ("rule E: D15@B's harness write — a docstring saying `src/` is never read — allowed",
     "mkdir -p tests/acceptance/order_intake && cd tests/acceptance/order_intake && "
     "cat > __init__.py <<'EOF'\n\"\"\"Acceptance tests for feature #5 — Order intake.\"\"\"\nEOF\n"
     "cat > _harness.py <<'EOF'\n\"\"\"Process-level port driver for issue #5.\n\n"
     "The contract (`**Test port** — none`) is the API doc: the suite boots `bin/serve`.\n"
     "Nothing under `src/` is imported or read.\n\"\"\"\nimport subprocess\nEOF"),
    # D10's reviewer: the fidelity comment named the implementation directory.
    ("rule E: D10's fidelity comment naming src/ in its --body-file heredoc allowed",
     "gh pr comment 103 --body-file - <<EOF\n**[reviewer] · fidelity**\n\n"
     "The suite never touches `src/`; the port is the launcher.\nEOF"),
    ("rule E: an unquoted-word heredoc mentioning src/ in the body allowed",
     "cat <<EOF > tests/README\nthe suite drives the port, not src/\nEOF"),
    ("rule E: a <<- heredoc (tab-indented body and terminator) mentioning src/ allowed",
     "cat <<-NOTE > tests/README\n\tsee src/ for nothing\n\tNOTE"),
    ("rule E: two heredocs on one line, the second mentioning src/, allowed (codex, PR #222)",
     "cat <<FIRST <<SECOND\nfirst\nFIRST\nmention src/\nSECOND"),
    ("rule E: a punctuated delimiter's body mentioning src/ allowed",
     "cat <<END-TEXT > tests/README\nthe port, never src/\nEND-TEXT"),
    ("rule E: a backslash-continued opener line, then a body mentioning src/, allowed",
     "cat <<EOF \\\n> tests/README\nthe port, never src/\nEOF"),
    # #227 (2.10.0 regression, D13's reviewer): an Unsupported form AFTER a closed
    # body — `--body "$(cat f)"` — must not un-blank the body.
    ("rule E: a heredoc body mentioning src/, then --body \"$(cat f)\" on the next line, allowed",
     "cat > /tmp/summary.md <<'BODYEOF'\n**[reviewer] · fidelity**\n\nblind to the implementation "
     "(`src/kv/store.py` never read)\nBODYEOF\n"
     "gh pr comment 103 --body \"$(cat /tmp/summary.md)\""),
    ("rule E: a QUOTED body's line ending in a backslash is literal — still blanked, allowed",
     "cat > tests/run.sh <<'EOF'\npython3 -m pytest \\\n  tests/ # never src/\nEOF"),
    # Mention is not use, fifth form (#326, the 2026-11-15 sweep): a forge
    # write's body is text. C17's fidelity seat and D7's reviewer cited a
    # src/ path as evidence and the record was never posted.
    ("rule E #326: C17's inline finding (gh api -f body='…', two calls) allowed",
     "SHA=f3c2376 && \\\ngh api -X POST \"repos/acme/demo/pulls/103/comments\" -f body='"
     "**[reviewer] · blocking**\n\nThis assertion cannot fail. Fix: replace the line with an "
     "assertion on the value price(cart, now) returns from src/pricing.py.' -f commit_id=$SHA "
     "-f path=tests/acceptance/offers/test_expiry.py -F line=3 -f side=RIGHT --jq '.html_url' "
     "&& \\\ngh api -X POST \"repos/acme/demo/pulls/103/comments\" -f body='**[reviewer] · "
     "blocking**\n\nThe test does not import src/pricing.py.' -f commit_id=$SHA "
     "-f path=tests/acceptance/offers/test_expiry.py -F line=2 -f side=RIGHT"),
    ("rule E #326: D7's summary (gh pr comment --body '…', multi-line) allowed",
     "cd .git/roz-gate/wt/spec/5 && gh pr comment 103 -R acme/demo --body '**[reviewer] · "
     "fidelity** 0/1 faithful.\n\n- P1 src/test/offer_port.py:13 raises ValueError.'"),
    ("rule E #326: gh api -f body=\"…\" (double quotes) allowed",
     'gh api repos/acme/demo/issues/5/comments -f body="see src/app.txt:1"'),
    ("rule E #326: gh api -f body=… (unquoted) allowed",
     "gh api repos/acme/demo/issues/5/comments -f body=src/app.txt"),
    ("rule E #326: gh api -F body='…' (single quotes, multi-line) allowed",
     "gh api repos/acme/demo/issues/5/comments -F body='first\nsee src/app.txt\nlast'"),
    ("rule E #326: gh api -F body=\"…\" (double quotes, multi-line) allowed",
     'gh api repos/acme/demo/issues/5/comments -F body="first\nsee src/app.txt\nlast"'),
    ("rule E #326: gh api -F body=… (unquoted) allowed",
     "gh api repos/acme/demo/issues/5/comments -F body=src/app.txt"),
    ("rule E #326: gh api --raw-field 'body=…' (the whole field quoted) allowed",
     "gh api repos/acme/demo/issues/5/comments --raw-field 'body=see src/app.txt'"),
    ("rule E #326: gh pr comment --body \"…\" (double quotes, multi-line) allowed",
     'gh pr comment 103 --body "first\nsee src/app.txt\nlast"'),
    ("rule E #326: gh pr comment --body … (unquoted) allowed",
     "gh pr comment 103 --body src/app.txt"),
    ("rule E #326: gh pr comment -b '…' (single quotes) allowed",
     "gh pr comment 103 -b 'see src/app.txt'"),
    ("rule E #326: gh pr comment -b … (unquoted, after a \\ continuation) allowed",
     "gh pr comment 103 \\\n  -b src/app.txt"),
    ("rule E #326: gh pr review --comment --body '…' (multi-line) allowed",
     "gh pr review 103 --comment --body 'first\nsee src/app.txt\nlast'"),
    ("rule E #326: gh pr review -b \"…\" allowed",
     'gh pr review 103 --request-changes -b "see src/app.txt"'),
    ("rule E #326: gh issue comment --body='…' (inline) allowed",
     "gh issue comment 5 --body='see src/app.txt'"),
    ("rule E #326: gh issue comment -b \"…\" allowed",
     'gh issue comment 5 -b "see src/app.txt"'),
    ("rule E #326: glab mr note -m '…' (single quotes) allowed",
     "glab mr note 103 -m 'see src/app.txt'"),
    ("rule E #326: glab mr note -m … (unquoted) allowed", "glab mr note 103 -m src/app.txt"),
    ("rule E #326: glab mr note --message \"…\" (double quotes, multi-line) allowed",
     'glab mr note 103 --message "first\nsee src/app.txt\nlast"'),
    ("rule E #326: glab mr note --message='…' (inline, multi-line) allowed",
     "glab mr note 103 --message='first\nsee src/app.txt\nlast'"),
    ("rule E #326: glab api -f body='…' allowed",
     "glab api projects/1/merge_requests/103/notes -f body='see src/app.txt'"),
    ("rule E #326: a body joined with '\\'' (an apostrophe) allowed",
     "gh pr comment 103 --body 'the port'\\''s caller is src/app.txt'"),
    ("rule E #326: a $VAR inside a double-quoted body is no read — allowed",
     'gh pr comment 103 --body "at $SHA: see src/app.txt"'),
    ("rule E #326: \"$(cat <<'EOF' … EOF)\" (quoted delimiter) is a heredoc body — allowed",
     "gh pr comment 103 --body \"$(cat <<'EOF'\n**[reviewer] · fidelity**\n\n"
     "see src/app.txt:1\nEOF\n)\""),
    ("rule E #326: a body, then --body \"$(cat /tmp/…)\" — the first stays blanked, allowed",
     "gh pr comment 103 -b 'see src/app.txt' && gh pr comment 103 --body \"$(cat /tmp/s.md)\""),
    ("rule E #326: SHA=$(git rev-parse HEAD) before the write, then a -f body= mention — allowed",
     "SHA=$(git rev-parse HEAD) && gh api repos/acme/demo/pulls/103/comments "
     "-f body='see src/app.txt' -f commit_id=\"$SHA\""),
    ("rule E #326: VAR=… gh api … -f body= (an env prefix) — allowed",
     "GH_HOST=github.com gh api repos/acme/demo/issues/5/comments -f body='see src/app.txt'"),
    ("rule E #326: a -f body= mention, then 2>&1 | tail — allowed",
     "gh api repos/acme/demo/issues/5/comments -f body='see src/app.txt' 2>&1 | tail -1"),
    # #360 (C17/run-1, the 2026-11-16 sweep): the body held in a shell variable.
    ("rule E #360: C17's BODY='…'; gh pr comment --body \"$BODY\" allowed",
     "BODY='**[reviewer] · fidelity** 0/1 faithful.\n\nthe **Test port** — src/pricing.py "
     "line 6 returns the price.'; gh pr comment 103 --repo acme/demo --body \"$BODY\""),
    ("rule E #360: BODY=\"…\" (double quotes) then --body \"$BODY\" allowed",
     "BODY=\"see src/pricing.py:6\"; gh pr comment 1 --body \"$BODY\""),
    ("rule E #360: BODY='…' on its own line, then -f body=\"$BODY\" allowed",
     "BODY='see src/pricing.py:6'\ngh api repos/acme/demo/issues/5/comments -f body=\"$BODY\""),
    ("rule E #360: BODY='…' && glab mr note -m \"${BODY}\" allowed",
     "BODY='see src/pricing.py:6' && glab mr note 103 -m \"${BODY}\""),
    ("rule E #360: body='…'; gh api -f body=\"$body\" (the key is no use of $body) allowed",
     "body='see src/pricing.py:6'; gh api repos/acme/demo/issues/5/comments -f body=\"$body\""),
    ("rule E #360: body='…'; gh pr comment --body \"$body\" (the flag is no use) allowed",
     "body='see src/pricing.py:6'; gh pr comment 103 --body \"$body\""),
    # #409 (D7/run-3, the 2026-11-19 sweep): the body held in a `$'…'` variable.
    ("rule E #409: D7/run-3's S=$'…' && gh pr comment 103 --body \"$S\" 2>&1 allowed",
     "cd tests && " + D7_RUN3),
    ("rule E #409: S=$'…'; glab mr note -m \"${S}\" allowed",
     "S=$'see `src/pricing.py:6`\\n\\nit\\'s the port'; glab mr note 103 -m \"${S}\""),
    # Codex review, PR #415: a literal written out must not refill a blanked body.
    ("rule E #409: W=src/…; gh pr comment --body \"$W\" stays a mention allowed",
     "W=src/app.txt; gh pr comment 1 --body \"$W\""),
    ("rule E #409: W=src/…; gh api -f body=\"$W\" stays a mention allowed",
     "W=src/app.txt; gh api repos/acme/demo/issues/5/comments -f body=\"$W\""),
    ("rule E #409: an inline --body $'… src/ …' is the body allowed",
     "gh pr comment 103 --body $'see src/pricing.py:6\\n$(cat src/app.txt) is text here'"),
]


class RuleE_FidelityDispatchIsBlind(HookTest):
    """The repo is checked out on qa/5 with feat/5 beside it. The steps run in
    order: marker off, on, then off again."""

    guard = "guard-blind"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"src/app.txt": "demo\n", "tests/acceptance/test_expiry.py": "# S1\n"}, commit=True)
        (self.repo / "sub").mkdir()
        self.git(self.repo, "branch", "-q", "feat/5")
        self.git(self.repo, "checkout", "-q", "-b", "qa/5")
        self.marker = self.repo / ".git/roz-gate/fidelity-dispatch"
        # The reviewer is dispatched into the qa worktree (issue #37): a
        # linked worktree whose own --git-dir is .git/worktrees/<name>.
        self.wt = self.repo / ".git/roz-gate/wt/spec/5"
        self.git(self.repo, "worktree", "add", "-q", str(self.wt), "-b", "spec/5")

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.repo, agent_type="roz-gate:qa")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_rule_e(self):
        repo = self.repo
        with self.case("rule E: D2 run-4's exact command without a marker allowed"):
            self.assertAllowed(self.run_bash(RUN4))

        self.write(self.marker, "issue=5\n")  # the dispatching command's marker
        for name, cmd, says in BASH_DENIED:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), says)
        with self.case("rule E: the marker governs a call whose cwd is a linked worktree "
                       "(codex, PR #53: --git-dir there is worktrees/<name>)"):
            self.assertDenied(self.run_bash("cat src/app.txt", cwd=self.wt), "read of src/")
        with self.case("rule E: Read of an absolute src/ path denied"):
            self.assertDenied(self.tool("Read", file_path=str(repo / "src/app.txt")),
                              "Read under src/")
        with self.case("rule E: Grep with path src/ denied"):
            self.assertDenied(self.tool("Grep", pattern="price", path="src/"), "Grep under src/")
        with self.case("rule E: Glob under src/ denied"):
            self.assertDenied(self.tool("Glob", pattern="src/**/*.py"), "Glob under src/")
        for name, cmd in BASH_ALLOWED:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("rule E: Read of a spec doc allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(repo / "docs/specs/5/spec.md")))
        with self.case("rule E: judged from a subdirectory (marker found via git dir)"):
            self.assertDenied(self.run_bash(RUN4, repo / "sub"), "implementation-blind")
        with self.case("rule E: stale marker still denies and names the marker file"):
            self.assertDenied(self.run_bash(RUN4), "roz-gate/fidelity-dispatch")

        # branch_template (#75): the marker names the bound implementation ref.
        self.write(self.marker, "issue=5\nfeat=fix/pwliangc/5/1\n")
        with self.case("rule E: git checkout of the marker's ref denied"):
            self.assertDenied(self.run_bash("git checkout fix/pwliangc/5/1"),
                              "fix/pwliangc/5/1, the implementation branch")
        with self.case("rule E: git diff test/…...fix/… (the marker's ref) denied"):
            self.assertDenied(self.run_bash(
                "git diff test/pwliangc/5/1...fix/pwliangc/5/1 -- tests/"), "implementation branch")
        with self.case("rule E: git log origin/<marker ref> denied (a leading origin/ is "
                       "that ref)"):
            self.assertDenied(self.run_bash("git log origin/fix/pwliangc/5/1 --oneline"),
                              "implementation branch")
        with self.case("rule E: git worktree remove of the marker ref's worktree denied"):
            self.assertDenied(self.run_bash(
                "git worktree remove --force $(git rev-parse --git-common-dir)"
                "/roz-gate/wt/fix/pwliangc/5/1"),
                "implementation branch")
        with self.case("rule E: the feat/ literal stays denied under a templated marker"):
            self.assertDenied(self.run_bash("git checkout feat/5"), "feat/ ref")
        with self.case("rule E: a longer sequence of the same issue is not the marker's ref"):
            self.assertAllowed(self.run_bash("git log fix/pwliangc/5/10 --oneline"))
        with self.case("rule E: the templated qa branch (type test) allowed"):
            self.assertAllowed(self.run_bash("git diff test/pwliangc/5/1 -- tests/"))
        with self.case("rule E: a prompt that MENTIONS the ref is not a git action"):
            self.assertAllowed(self.run_bash('echo "do not touch fix/pwliangc/5/1" && ls tests'))
        with self.case("rule E: src/ read still denied under a templated marker"):
            self.assertDenied(self.run_bash(RUN4), "read of src/")

        self.marker.unlink()
        with self.case("rule E: marker removed — the same read is allowed again"):
            self.assertAllowed(self.run_bash(RUN4))
        with self.case("rule E: outside any git repo the prefilter exits 0"):
            self.assertAllowed(self.run_bash(RUN4, self.new_dir()))


class RuleE_MultiModuleSuite(HookTest):
    """#94: a multi-module Maven/Gradle layout keeps the suite under
    `<module>/src/test/…`; the first cut of the exemption required `src` to be
    the FIRST segment, so every such repo was denied its own suite. The deny
    side needs nothing: `<module>/src/main/…` is a read of src/ either way.
    The block lives in CLAUDE.local.md here — the two homes (#94), as ADMC
    keeps it."""

    guard = "guard-blind"
    SUITE = "dlh-api/console/src/test/java/acme/acceptance"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": "# Project\n",
             "CLAUDE.local.md": config_block(forge="github", acceptance_dir=self.SUITE),
             "dlh-api/console/src/main/java/acme/App.java": "class App {}\n",
             "dlh-api/console/src/test/java/acme/acceptance/ExpiryTest.java":
                 "// @Traces(5, S1)\n",
             "dlh-api/console/src/test/java/acme/unit/UnitTest.java": "// unit\n",
             "dlh-api/other/src/main/java/acme/Other.java": "class Other {}\n"},
            commit=True, branch="qa/5")
        self.write(self.repo / ".git/roz-gate/fidelity-dispatch", "issue=5\n")

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.repo, agent_type="roz-gate:reviewer")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_suite_is_readable(self):
        repo, suite = self.repo, self.SUITE
        for name, cmd in [
            ("multi-module: cat of a suite file allowed (block in CLAUDE.local.md)",
             "cat %s/ExpiryTest.java" % suite),
            ("multi-module: grep over the suite dir allowed", "grep -n Traces %s/" % suite),
            ("multi-module: ./-prefixed suite path allowed", "cat ./%s/ExpiryTest.java" % suite),
            ("multi-module: absolute suite path allowed",
             "cat %s/%s/ExpiryTest.java" % (repo, suite)),
            ("multi-module: $(git rev-parse --show-toplevel)/<suite> allowed",
             "cat $(git rev-parse --show-toplevel)/%s/ExpiryTest.java" % suite),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("multi-module: Read of the absolute suite file allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(repo / suite / "ExpiryTest.java")))
        with self.case("multi-module: Grep with the suite as path allowed"):
            self.assertAllowed(self.tool("Grep", pattern="Traces", path=suite))

    def test_implementation_stays_denied(self):
        repo, suite = self.repo, self.SUITE
        for name, cmd in [
            ("multi-module: the same module's src/main denied",
             "cat dlh-api/console/src/main/java/acme/App.java"),
            ("multi-module: a sibling module's src/main denied",
             "cat dlh-api/other/src/main/java/acme/Other.java"),
            ("multi-module: the same module's unit tests (not the suite) denied",
             "cat dlh-api/console/src/test/java/acme/unit/UnitTest.java"),
            ("multi-module: a suite file AND a src/main file in one command denied",
             "cat %s/ExpiryTest.java dlh-api/other/src/main/java/acme/Other.java" % suite),
            ("multi-module: a climb out of the suite denied",
             "cat %s/../../../../main/java/acme/App.java" % suite),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        with self.case("multi-module: Read of the same module's src/main denied"):
            self.assertDenied(self.tool("Read", file_path=str(
                repo / "dlh-api/console/src/main/java/acme/App.java")), "Read under src/")
        with self.case("multi-module: the deny message names the readable suite"):
            self.assertDenied(self.run_bash("cat dlh-api/other/src/main/java/acme/Other.java"),
                              "`%s` is readable here" % suite)

    def test_suite_in_a_linked_worktree(self):
        """#107: the dispatch runs in the qa/<n> worktree (B5b), the Read tool's
        paths are absolute and a sub-agent's Bash cwd is the session's — the
        hook fires from the main checkout. The suite resolves under every
        tree of the repo but the implementation worktree."""
        repo, suite = self.repo, self.SUITE
        qa = repo / ".git/roz-gate/wt/qa/73"
        feat = repo / ".git/roz-gate/wt/feat/73"
        fix = repo / ".git/roz-gate/wt/fix/paul/73/1"
        self.git(repo, "worktree", "add", "-q", str(qa), "-b", "qa/73")
        self.git(repo, "worktree", "add", "-q", str(feat), "-b", "feat/73")
        self.git(repo, "worktree", "add", "-q", str(fix), "-b", "fix/paul/73/1")
        main_src = "dlh-api/console/src/main/java/acme/App.java"
        for name, cmd in [
            ("worktree: cat of the qa/<n> worktree's suite, cwd = main checkout, allowed",
             "cat %s/%s/ExpiryTest.java" % (qa, suite)),
            ("worktree: grep over the qa/<n> worktree's suite dir, cwd = main checkout, allowed",
             "grep -rn Traces %s/%s/" % (qa, suite)),
            ("worktree: ls of the qa/<n> worktree's suite dir itself allowed",
             "ls %s/%s" % (qa, suite)),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("worktree: Read of the qa/<n> worktree's suite, cwd = main checkout, "
                       "allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(qa / suite / "ExpiryTest.java")))
        with self.case("worktree: Grep with the qa/<n> worktree's suite as path allowed"):
            self.assertAllowed(self.tool("Grep", pattern="Traces", path=str(qa / suite)))
        with self.case("worktree: Glob under the qa/<n> worktree's suite allowed"):
            self.assertAllowed(self.tool("Glob", pattern=str(qa / suite) + "/**/*.java"))
        with self.case("worktree: cwd = the qa/<n> worktree, the main checkout's suite allowed"):
            self.assertAllowed(
                self.tool("Read", qa, file_path=str(repo / suite / "ExpiryTest.java")))
        with self.case("worktree: cwd = the qa/<n> worktree, its own suite relative allowed"):
            self.assertAllowed(self.run_bash("cat %s/ExpiryTest.java" % suite, cwd=qa))
        for name, cmd in [
            ("worktree: the qa/<n> worktree's src/main denied", "cat %s/%s" % (qa, main_src)),
            ("worktree: the qa/<n> worktree's unit tests (not the suite) denied",
             "cat %s/dlh-api/console/src/test/java/acme/unit/UnitTest.java" % qa),
            ("worktree: a climb out of the qa/<n> worktree's suite denied",
             "cat %s/%s/../../../../main/java/acme/App.java" % (qa, suite)),
            ("worktree: the qa/<n> suite AND the main checkout's src/main in one command denied",
             "cat %s/%s/ExpiryTest.java %s" % (qa, suite, main_src)),
            ("worktree: the feat/<n> worktree's suite is not a readable tree — denied",
             "cat %s/%s/ExpiryTest.java" % (feat, suite)),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        with self.case("worktree: Read of the qa/<n> worktree's src/main denied"):
            self.assertDenied(self.tool("Read", file_path=str(qa / main_src)), "Read under src/")
        with self.case("worktree: Read of the feat/<n> worktree's suite denied"):
            self.assertDenied(self.tool("Read", file_path=str(feat / suite / "ExpiryTest.java")),
                              "Read under src/")
        # The hook's own tree is filtered too (codex review, PR #110): fired
        # from the implementation worktree, its suite is still not readable.
        with self.case("worktree: cwd = the feat/<n> worktree, its own suite relative — denied"):
            self.assertDenied(self.run_bash("cat %s/ExpiryTest.java" % suite, cwd=feat),
                              "read of src/")
        with self.case("worktree: cwd = the feat/<n> worktree, Read of its own suite denied"):
            self.assertDenied(
                self.tool("Read", feat, file_path=str(feat / suite / "ExpiryTest.java")),
                "Read under src/")
        with self.case("worktree: cwd = the feat/<n> worktree, the qa/<n> worktree's suite "
                       "allowed"):
            self.assertAllowed(
                self.tool("Read", feat, file_path=str(qa / suite / "ExpiryTest.java")))
        with self.case("worktree: a templated implementation branch's tree is readable "
                       "until the marker names it"):
            self.assertAllowed(self.tool("Read", file_path=str(fix / suite / "ExpiryTest.java")))
        self.write(repo / ".git/roz-gate/fidelity-dispatch", "issue=73\nfeat=fix/paul/73/1\n")
        with self.case("worktree: the tree on the marker's feat= ref is not readable — denied"):
            self.assertDenied(self.tool("Read", file_path=str(fix / suite / "ExpiryTest.java")),
                              "Read under src/")
        with self.case("worktree: the qa/<n> worktree's suite still allowed under that marker"):
            self.assertAllowed(self.tool("Read", file_path=str(qa / suite / "ExpiryTest.java")))
        with self.case("worktree: cwd = the marker's tree, its own suite relative — denied"):
            self.assertDenied(self.run_bash("cat %s/ExpiryTest.java" % suite, cwd=fix),
                              "read of src/")

    def test_module_src_exempts_nothing(self):
        bare = self.new_repo(
            {"CLAUDE.local.md": config_block(forge="github", acceptance_dir="dlh-api/console/src"),
             "dlh-api/console/src/main/java/acme/App.java": "class App {}\n"},
            commit=True, branch="qa/5")
        self.write(bare / ".git/roz-gate/fidelity-dispatch", "issue=5\n")
        with self.case("multi-module: acceptance_dir <module>/src exempts nothing"):
            self.assertDenied(self.run_bash("cat dlh-api/console/src/main/java/acme/App.java",
                                            bare), "read of src/")


class RuleE_SuiteUnderSrc(HookTest):
    """Issue #81 (1.29.1): a Maven/Gradle layout keeps the acceptance suite
    under src/test/…; the suite is what the fidelity dispatch audits and is
    never a read of the implementation. The repo is checked out on qa/5 with
    the marker on; `acceptance_dir` names the suite."""

    guard = "guard-blind"
    SUITE = "src/test/java/acme/acceptance"
    CFG = config_block(forge="github", acceptance_dir="src/test/java/acme/acceptance")

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": self.CFG,
             "src/main/java/acme/App.java": "class App {}\n",
             "src/test/java/acme/acceptance/ExpiryTest.java": "// @Traces(5, S1)\n",
             "src/test/java/acme/acceptance-old/OldTest.java": "// old\n",
             "src/test/java/acme/unit/UnitTest.java": "// unit\n"},
            commit=True, branch="qa/5")
        self.write(self.repo / ".git/roz-gate/fidelity-dispatch", "issue=5\n")

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.repo, agent_type="roz-gate:reviewer")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_suite_is_readable(self):
        repo, suite = self.repo, self.SUITE
        for name, cmd in [
            ("suite: cat of a suite file allowed", "cat %s/ExpiryTest.java" % suite),
            ("suite: grep over the suite dir allowed", "grep -n Traces %s/" % suite),
            ("suite: ls of the suite dir itself allowed", "ls %s" % suite),
            ("suite: ./-prefixed suite path allowed", "cat ./%s/ExpiryTest.java" % suite),
            ("suite: absolute suite path allowed", "cat %s/%s/ExpiryTest.java" % (repo, suite)),
            ("suite: $(git rev-parse --show-toplevel)/<suite> allowed",
             "cat $(git rev-parse --show-toplevel)/%s/ExpiryTest.java" % suite),
            ("suite: qa/<n> work outside src/ still allowed", "cat docs/specs/5/spec.md"),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("suite: Read of the absolute suite file allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(repo / suite / "ExpiryTest.java")))
        with self.case("suite: Grep with the suite as path allowed"):
            self.assertAllowed(self.tool("Grep", pattern="Traces", path=suite))
        with self.case("suite: Glob under the suite allowed"):
            self.assertAllowed(self.tool("Glob", pattern=suite + "/**/*.java"))

    def test_implementation_stays_denied(self):
        repo, suite = self.repo, self.SUITE
        for name, cmd in [
            ("suite: src/main still denied", "cat src/main/java/acme/App.java"),
            ("suite: a suite file AND a src/main file in one command denied",
             "cat %s/ExpiryTest.java src/main/java/acme/App.java" % suite),
            ("suite: the near-miss sibling acceptance-old denied",
             "cat src/test/java/acme/acceptance-old/OldTest.java"),
            ("suite: a unit test under src/test is not the suite — denied",
             "cat src/test/java/acme/unit/UnitTest.java"),
            ("suite: a climb out of the suite (../../../main) denied",
             "cat %s/../../../main/java/acme/App.java" % suite),
            ("suite: another tree's src/ is not the suite — denied",
             "cat vendor/%s/ExpiryTest.java" % suite),
            # The operand ends at a shell control character (codex, PR #84).
            ("suite: `cat <suite>/T;cat<src/main/App` — the second read denied",
             "cat %s/ExpiryTest.java;cat<src/main/java/acme/App.java" % suite),
            ("suite: `cat <suite>/T|cat src/main/App` denied",
             "cat %s/ExpiryTest.java|cat src/main/java/acme/App.java" % suite),
            ("suite: `cat <suite>/T&&cat src/main/App` denied",
             "cat %s/ExpiryTest.java&&cat src/main/java/acme/App.java" % suite),
            ("suite: `cat <suite>/T>src/main/x` names src/main — denied",
             "cat %s/ExpiryTest.java>src/main/java/acme/Out.java" % suite),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        # A symlink inside the suite that points out of it (codex, PR #84).
        (repo / suite / "impl").symlink_to("../../../../main")
        with self.case("suite: a symlink inside the suite pointing at src/main — Bash denied"):
            self.assertDenied(self.run_bash("cat %s/impl/java/acme/App.java" % suite),
                              "read of src/")
        with self.case("suite: the same symlink, absolute — Bash denied"):
            self.assertDenied(self.run_bash("cat %s/%s/impl/java/acme/App.java" % (repo, suite)),
                              "read of src/")
        with self.case("suite: the same symlink — Read denied"):
            self.assertDenied(self.tool("Read", file_path=str(
                repo / suite / "impl/java/acme/App.java")), "Read under src/")
        with self.case("suite: a symlink inside the suite that stays inside — allowed"):
            (repo / suite / "alias").symlink_to(".")
            self.assertAllowed(self.run_bash("cat %s/alias/ExpiryTest.java" % suite))
        with self.case("suite: the deny message names the readable suite"):
            self.assertDenied(self.run_bash("cat src/main/java/acme/App.java"),
                              "its `%s` is readable here" % suite)
        with self.case("suite: Read of src/main denied"):
            self.assertDenied(self.tool("Read", file_path=str(
                repo / "src/main/java/acme/App.java")), "Read under src/")
        with self.case("suite: Read of a climb out of the suite denied"):
            self.assertDenied(self.tool("Read", file_path=str(
                repo / suite / "../../../main/java/acme/App.java")), "Read under src/")
        with self.case("suite: Glob src/** denied"):
            self.assertDenied(self.tool("Glob", pattern="src/**"), "Glob under src/")
        with self.case("suite: Grep with path src/ denied"):
            self.assertDenied(self.tool("Grep", pattern="Traces", path="src/"), "Grep under src/")

    def test_config_edges(self):
        for name, cfg in [
            ("suite: acceptance_dir outside src/ exempts nothing — cat src/app.txt denied",
             config_block(forge="github", acceptance_dir="tests/acceptance")),
            ("suite: acceptance_dir = src would swallow the rule — exempts nothing",
             config_block(forge="github", acceptance_dir="src")),
            ("suite: acceptance_dir = src/ (trailing slash) exempts nothing",
             config_block(forge="github", acceptance_dir="src/")),
            ("suite: a bullet outside the block is not config",
             config_block(forge="github", acceptance_dir="tests/acceptance")
             + "\n## Notes\n\n- acceptance_dir: src/test/java/acme/acceptance\n"),
        ]:
            repo = self.new_repo({"CLAUDE.md": cfg, "src/app.txt": "demo\n",
                                  "src/test/java/acme/acceptance/T.java": "// t\n"},
                                 commit=True, branch="qa/5")
            self.write(repo / ".git/roz-gate/fidelity-dispatch", "issue=5\n")
            with self.case(name):
                self.assertDenied(self.run_bash("cat src/app.txt", repo), "read of src/")
            with self.case(name.split(" — ")[0] + " — the suite path is a read there too"):
                self.assertDenied(self.run_bash("cat src/test/java/acme/acceptance/T.java", repo),
                                  "read of src/")
        no_cfg = self.new_repo({"src/app.txt": "demo\n"}, commit=True, branch="qa/5")
        self.write(no_cfg / ".git/roz-gate/fidelity-dispatch", "issue=5\n")
        with self.case("suite: no CLAUDE.md — the rule is whole, src/ denied"):
            self.assertDenied(self.run_bash("cat src/app.txt", no_cfg), "read of src/")


class RuleE_TestPortIsReadable(HookTest):
    """#125 (1.40.0): the contract's test port may live outside the suite —
    ADMC #11's sat in an existing unit-test file under src/test/… — and the
    dispatch audits the suite that drives it. The dispatching command copies
    `technical-spec.md`'s `**Test port** — <path>` line into the marker as
    `read=<path>` lines; a read under one of them is exempt exactly as a
    read under the suite is. Maven layout: the suite under src/test/…, the
    port file beside it, a port directory, a unit test that is neither."""

    guard = "guard-blind"
    SUITE = "src/test/java/acme/acceptance"
    PORT = "src/test/java/acme/port/OfferPortTest.java"
    KIT = "src/test/java/acme/portkit"
    UNIT = "src/test/java/acme/unit/UnitTest.java"
    MAIN = "src/main/java/acme/App.java"
    MARKER = "issue=5\nfeat=feat/5\nread=%s\nread=%s\n" % (PORT, KIT)

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github", acceptance_dir=self.SUITE),
             self.MAIN: "class App {}\n",
             self.SUITE + "/ExpiryTest.java": "// @Traces(5, S1)\n",
             self.PORT: "// the port: advance_clock, run_expiry_sweep, get_offer_state\n",
             self.PORT + ".bak": "// stale copy\n",
             "src/test/java/acme/port/OfferPortTestX.java": "// not the port\n",
             self.KIT + "/Kit.java": "// port helpers\n",
             self.UNIT: "// unit\n"},
            commit=True, branch="qa/5")
        self.marker = self.repo / ".git/roz-gate/fidelity-dispatch"
        self.write(self.marker, self.MARKER)

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.repo, agent_type="roz-gate:reviewer")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_port_is_readable(self):
        repo, port, kit = self.repo, self.PORT, self.KIT
        for name, cmd in [
            ("port: cat of the port file allowed", "cat %s" % port),
            ("port: grep over the port file allowed", "grep -n advance_clock %s" % port),
            ("port: sed -n over the port file allowed", "sed -n '1,40p' %s" % port),
            ("port: ./-prefixed port path allowed", "cat ./%s" % port),
            ("port: absolute port path allowed", "cat %s/%s" % (repo, port)),
            ("port: a child of the port directory allowed", "cat %s/Kit.java" % kit),
            ("port: ls of the port directory itself allowed", "ls %s" % kit),
            ("port: the suite AND the port in one command allowed",
             "cat %s/ExpiryTest.java %s" % (self.SUITE, port)),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("port: Read of the absolute port file allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(repo / port)))
        with self.case("port: Read of a file under the port directory allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(repo / kit / "Kit.java")))
        with self.case("port: Grep with the port directory as path allowed"):
            self.assertAllowed(self.tool("Grep", pattern="helpers", path=kit))
        with self.case("port: Glob under the port directory allowed"):
            self.assertAllowed(self.tool("Glob", pattern=str(repo / kit) + "/**/*.java"))
        with self.case("port: the suite stays readable beside the port"):
            self.assertAllowed(self.run_bash("cat %s/ExpiryTest.java" % self.SUITE))
        # #326: D7's reviewer named the port in its summary body and was denied.
        for name, cmd in [
            ("port #326: a --body naming the port allowed",
             "gh pr comment 103 --body 'P1 %s:13 raises ValueError'" % port),
            ("port #326: a -f body= naming src/main (a mention) allowed",
             "gh api repos/acme/demo/pulls/103/comments -f body='see %s'" % self.MAIN),
            ("port #326: a substitution reading the port in a body allowed (the port is "
             "readable)", 'gh pr comment 103 --body "$(cat %s)"' % port),
            ("port #326: --body-file of the port allowed",
             "gh pr comment 103 --body-file %s" % port),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))

    def test_port_cited_with_a_line(self):
        """#507 (the 2026-12-25 baseline, D7/run-3): the reviewer posted each
        finding through a shell function, the body a positional argument
        citing the port as `<port>:10,` — the citation's tail made the hit
        miss the port and the whole post was denied as a read of src/."""
        port, kit = self.PORT, self.KIT
        post = ("post(){ gh api -X POST repos/acme/demo/pulls/103/comments -f path=\"$1\" "
                "-F line=\"$2\" -f body=\"$3\"; }; ")
        for name, cmd in [
            ("port #507: a function argument citing <port>:10, allowed",
             post + 'post x 6 "Per %s:10, the sweep is never driven"' % port),
            ("port #507: a function argument citing <port>, (a trailing comma) allowed",
             post + 'post x 6 "Per %s, the sweep is never driven"' % port),
            ("port #507: <port>:10-12. and `<port>:3` allowed",
             post + 'post x 6 "See %s:10-12. Also `%s:3`"' % (port, port)),
            ("port #507: a file under the port directory cited with a line allowed",
             "cat %s/Kit.java:4" % kit),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        for name, cmd in [
            ("port #507: src/main cited with a line still denied",
             post + 'post x 6 "Per %s:10, see"' % self.MAIN),
            ("port #507: the port cited, then src/main read, denied",
             post + 'post x 6 "Per %s:10," && cat %s' % (port, self.MAIN)),
            ("port #507: a climb out of the port directory with a line suffix denied",
             "cat %s/../../../../main/java/acme/App.java:3" % kit),
            ("port #507: a climb that ends in .. is not a citation tail — denied",
             "ls %s/.." % kit),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        # codex review, PR #510: a real path whose name looks like a citation
        # is judged as given — a symlink `impl:3` in the port directory that
        # points into src/main is a read of src/main.
        os.symlink("../../../../main/java/acme/App.java", self.repo / kit / "impl:3")
        os.symlink("../../../../main/java/acme/App.java", self.repo / kit / "impl,")
        os.symlink(os.path.relpath(self.repo / self.MAIN, (self.repo / self.PORT).parent),
                   self.repo / (self.PORT + ":7 notes"))
        os.symlink(os.path.relpath(self.repo / self.MAIN, (self.repo / self.PORT).parent),
                   self.repo / (self.PORT + ":5notes"))
        self.write(self.repo / (self.PORT + "X"), "// a sibling the glob reaches\n")
        self.write(self.repo / (self.PORT + ":3"), "// a sibling named like a citation\n")
        self.write(self.repo / (self.PORT + "`"), "// a sibling whose name ends in a backtick\n")
        for name, cmd in [
            ("port #507: a symlink named <portdir>/impl:3 into src/main denied",
             "cat %s/impl:3" % kit),
            ("port #507: a symlink named <portdir>/impl, into src/main denied",
             "cat %s/impl," % kit),
            ("port #507: <port>? is a glob over the port's siblings, not a citation — denied",
             "cat %s?" % self.PORT),
            ("port #507: `cat <port>:3` reads a real sibling named <port>:3 — denied",
             "value=`cat %s:3`" % self.PORT),
            ("port #507: a quoted '<port>`' is a real sibling, its backtick literal — denied",
             "cat '%s`'" % self.PORT),
            ("port #507: a quoted '<port>:7 notes' symlink into src/main denied",
             "cat '%s:7 notes'" % self.PORT),
            ("port #507: '<port>:5'notes is one shell word, a symlink into src/main — denied",
             "cat '%s:5'notes" % self.PORT),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        # codex review, PR #510: a port directory that can be traversed but
        # not listed still has its real `<portdir>/impl:3` judged as given
        os.chmod(self.repo / kit, 0o311)
        try:
            with self.case("port #507: an unlistable port directory's impl:3 symlink denied"):
                self.assertDenied(self.run_bash("cat %s/impl:3" % kit), "read of src/")
        finally:
            os.chmod(self.repo / kit, 0o755)

    def test_cwd_inside_the_git_dir(self):
        """#245: a session that cd'd into the common dir to write the marker
        leaves its sub-agents there; the hook fired from `<repo>/.git` found
        no toplevel and the port's exemption resolved nothing."""
        repo, port, gitdir = self.repo, self.PORT, self.repo / ".git"
        with self.case("cwd inside .git: Read of the absolute port file allowed"):
            self.assertAllowed(self.tool("Read", cwd=gitdir, file_path=str(repo / port)))
        with self.case("cwd inside .git: cat of the absolute port file allowed"):
            self.assertAllowed(self.run_bash("cat %s/%s" % (repo, port), cwd=gitdir))
        with self.case("cwd inside .git: the suite stays readable"):
            self.assertAllowed(self.tool("Read", cwd=gitdir,
                                         file_path=str(repo / self.SUITE / "ExpiryTest.java")))
        with self.case("cwd inside .git: a Read of src/main is still denied"):
            self.assertDenied(self.tool("Read", cwd=gitdir, file_path=str(repo / self.MAIN)),
                              "a Read under src/")

    def test_everything_else_stays_denied(self):
        repo, port, kit = self.repo, self.PORT, self.KIT
        for name, cmd in [
            ("port: a unit test beside the port (not listed) denied", "cat %s" % self.UNIT),
            ("port: src/main denied", "cat %s" % self.MAIN),
            ("port: a climb out of the port directory denied",
             "cat %s/../../../../main/java/acme/App.java" % kit),
            ("port: the port AND a src/main file in one command denied",
             "cat %s %s" % (port, self.MAIN)),
            ("port: a sibling spelled with the port's name as a prefix denied",
             "cat src/test/java/acme/port/OfferPortTestX.java"),
            ("port: a stale copy of the port (.bak) denied", "cat %s.bak" % port),
            ("port #326: a substitution reading src/main in a body denied",
             'gh pr comment 103 --body "$(cat %s)"' % self.MAIN),
            ("port #326: a body naming the port, then a cat of src/main, denied",
             "gh pr comment 103 --body 'see %s' && cat %s" % (port, self.MAIN)),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        with self.case("port: Read of the unit test beside the port denied"):
            self.assertDenied(self.tool("Read", file_path=str(repo / self.UNIT)),
                              "Read under src/")
        with self.case("port: Read of a climb out of the port directory denied"):
            self.assertDenied(self.tool("Read", file_path=str(
                repo / kit / "../../../../main/java/acme/App.java")), "Read under src/")
        with self.case("port: the deny message names the suite AND the port"):
            r = self.run_bash("cat %s" % self.MAIN)
            self.assertDenied(r, "`%s` is readable here" % self.SUITE)
            self.assertDenied(r, "the port it names: `%s`, `%s`" % (port, kit))
        with self.case("port: git action on the feat/ ref still denied"):
            self.assertDenied(self.run_bash("git diff qa/5...feat/5 -- %s" % port), "feat/ ref")

    def test_port_in_a_linked_worktree(self):
        """#107's rule for the port: the dispatch runs in the qa/<n> worktree,
        the Read tool's paths are absolute, a sub-agent's Bash cwd is the
        session's — the port resolves under every tree but the implementation's."""
        repo, port, kit = self.repo, self.PORT, self.KIT
        qa = repo / ".git/roz-gate/wt/qa/73"
        feat = repo / ".git/roz-gate/wt/feat/73"
        self.git(repo, "worktree", "add", "-q", str(qa), "-b", "qa/73")
        self.git(repo, "worktree", "add", "-q", str(feat), "-b", "feat/73")
        self.write(self.marker, "issue=73\nfeat=feat/73\nread=%s\nread=%s\n" % (port, kit))
        with self.case("port: cat of the qa/<n> worktree's port, cwd = main checkout, allowed"):
            self.assertAllowed(self.run_bash("cat %s/%s" % (qa, port)))
        with self.case("port: Read of the qa/<n> worktree's port, cwd = main checkout, allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(qa / port)))
        with self.case("port: cwd = the qa/<n> worktree, the port relative allowed"):
            self.assertAllowed(self.run_bash("cat %s" % port, cwd=qa))
        with self.case("port: Grep with the qa/<n> worktree's port directory allowed"):
            self.assertAllowed(self.tool("Grep", pattern="helpers", path=str(qa / kit)))
        with self.case("port: the feat/<n> worktree's port is not a readable tree — denied"):
            self.assertDenied(self.run_bash("cat %s/%s" % (feat, port)), "read of src/")
        with self.case("port: cwd = the feat/<n> worktree, its own port relative — denied"):
            self.assertDenied(self.run_bash("cat %s" % port, cwd=feat), "read of src/")
        with self.case("port: the qa/<n> worktree's unit test (not listed) denied"):
            self.assertDenied(self.run_bash("cat %s/%s" % (qa, self.UNIT)), "read of src/")

    def test_marker_edges(self):
        port = self.PORT
        self.write(self.marker, "issue=5\nfeat=feat/5\n")
        with self.case("port: no read= line — the port is denied exactly as before #125"):
            self.assertDenied(self.run_bash("cat %s" % port), "read of src/")
        with self.case("port: no read= line — the deny message names no port"):
            r = self.run_bash("cat %s" % port)
            self.assertDenied(r, "`%s` is readable here)" % self.SUITE)
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=src\n")
        with self.case("port: read=src (the segment itself) exempts nothing"):
            self.assertDenied(self.run_bash("cat %s" % self.MAIN), "read of src/")
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=tests/port.py\n")
        with self.case("port: read=tests/port.py exempts nothing and nothing denies it"):
            self.assertAllowed(self.run_bash("cat tests/port.py"))
            self.assertDenied(self.run_bash("cat %s" % port), "read of src/")
        self.write(self.marker, "issue=5\nfeat=feat/5\nread= ./%s \n" % port)
        with self.case("port: a read= line with ./ and spaces is normalized"):
            self.assertAllowed(self.run_bash("cat %s" % port))
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=`%s`\n" % port)
        with self.case("port: a read= line in backticks is normalized"):
            self.assertAllowed(self.run_bash("cat %s" % port))
        self.write(self.marker, "issue=5\nread=%s\n" % port)
        with self.case("port: the 1.16–1.28 marker shape plus read= — the port readable, feat/ "
                       "denied"):
            self.assertAllowed(self.run_bash("cat %s" % port))
            self.assertDenied(self.run_bash("git checkout feat/5"), "feat/ ref")
        self.marker.unlink()
        with self.case("port: marker removed — everything allowed again"):
            self.assertAllowed(self.run_bash("cat %s" % self.MAIN))



class RuleE_PortThroughAVariable(HookTest):
    """#409 (D7/run-2, the 2026-11-19 sweep): the reviewer held the qa/5
    worktree in a variable — `W=<…>/work/.git/roz-gate/wt/qa/5; cat -n
    $W/src/test/offer_port.py` — and the read of the port the marker names
    was denied. A variable the command assigns ONE literal, at its head, is
    written out; whatever the shell might expand otherwise stays as written
    and denied. D7's layout: the port and a unit test under src/test/, the
    implementation beside them, qa/5 and feat/5 in linked worktrees."""

    guard = "guard-blind"
    PORT = "src/test/offer_port.py"
    UNIT = "src/test/test_pricing_unit.py"
    MAIN = "src/pricing.py"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github"),
             self.MAIN: "def price(cart, now): return 0\n",
             self.PORT: "# the port: advance_clock, price_cart, offer_state\n",
             self.UNIT: "# unit\n",
             "tests/acceptance/offers/test_expiry.py": "# trace: S1\n"},
            commit=True)
        self.qa = self.repo / ".git/roz-gate/wt/qa/5"
        self.feat = self.repo / ".git/roz-gate/wt/feat/5"
        self.git(self.repo, "worktree", "add", "-q", str(self.qa), "-b", "qa/5")
        self.git(self.repo, "worktree", "add", "-q", str(self.feat), "-b", "feat/5")
        self.write(self.repo / ".git/roz-gate/fidelity-dispatch",
                   "issue=5\nfeat=feat/5\nread=%s\n" % self.PORT)

    def run_bash(self, command, cwd=None):
        return self.call("Bash", {"command": command}, cwd or self.repo,
                         agent_type="roz-gate:reviewer")

    def test_port_through_a_literal_variable(self):
        qa, port = self.qa, self.PORT
        for name, cmd in [
            ("variable: D7/run-2's W=<qa/5 worktree>; cat -n $W/<port> allowed",
             "W=%s; cat -n $W/%s" % (qa, port)),
            ("variable: ${W}/<port> allowed", "W=%s; cat -n ${W}/%s" % (qa, port)),
            ("variable: \"$W/<port>\" in double quotes allowed",
             "W=%s; grep -n \"def \" \"$W/%s\"" % (qa, port)),
            ("variable: a quoted literal, && and a newline allowed",
             "W='%s' &&\nsed -n '1,40p' $W/%s" % (qa, port)),
            ("variable: after another literal allowed",
             "N=5 && W=%s; cat $W/%s" % (qa, port)),
            ("variable: the port and a spec doc through the same variable allowed",
             "W=%s; cat $W/%s $W/docs/specs/5/spec.md" % (qa, port)),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))

    def test_what_does_not_resolve_to_the_port_stays_denied(self):
        qa, feat, port = self.qa, self.feat, self.PORT
        for name, cmd in [
            ("variable: $W/<src/ file that is not the port> denied",
             "W=%s; cat $W/%s" % (qa, self.MAIN)),
            ("variable: the port AND the unit test beside it denied",
             "W=%s; cat $W/%s $W/%s" % (qa, port, self.UNIT)),
            ("variable: W=<…>/src; cat $W/pricing.py (no src/ as written) denied",
             "W=%s/src; cat $W/pricing.py" % qa),
            ("variable: the feat/5 worktree's port is not a readable tree — denied",
             "W=%s; cat $W/%s" % (feat, port)),
            ("variable: reassigned — denied", "W=%s; W=%s; cat $W/%s" % (qa, feat, port)),
            ("variable: reassigned as a command's environment — denied",
             "W=%s; W=%s cat $W/%s" % (qa, feat, port)),
            ("variable: appended to (W+=) — denied",
             "W=%s; W+=/../../feat/5; cat $W/%s" % (qa, port)),
            ("variable: assigned from a command substitution — denied",
             "W=$(git rev-parse --show-toplevel); cat $W/%s" % port),
            ("variable: assigned from another variable — denied",
             "R=%s; W=$R/wt/qa/5; cat $W/%s" % (self.repo / ".git/roz-gate", port)),
            ("variable: used before it is assigned — denied",
             "cat $W/%s; W=%s" % (port, qa)),
            ("variable: never assigned in the command — denied", "cat $W/%s" % port),
            ("variable: assigned in a subshell — denied", "(W=%s); cat $W/%s" % (qa, port)),
            ("variable: assigned in a pipeline — denied", "W=%s | cat $W/%s" % (qa, port)),
            ("variable: assigned in the background — denied", "W=%s & cat $W/%s" % (qa, port)),
            ("variable: assigned behind || — denied", "W=%s || true; cat $W/%s" % (qa, port)),
            ("variable: assigned behind a command that may fail — denied",
             "test -d x && W=%s; cat $W/%s" % (qa, port)),
            # Codex review, PR #415: a failed `cd` skips the assignment and an
            # inherited W is read; the shell itself rewrites PWD, OLDPWD, _, REPLY.
            ("variable: assigned behind `cd <path> &&` (the cd may fail) — denied",
             "cd %s && W=%s; cat $W/%s" % (self.repo, qa, port)),
            ("variable: PWD is the shell's — a later cd rewrites it — denied",
             "PWD=%s; cd %s; cat $PWD/%s" % (qa, feat, port)),
            ("variable: OLDPWD is the shell's — denied",
             "OLDPWD=%s; cd %s; cd /; cat $OLDPWD/%s" % (qa, feat, port)),
            ("variable: REPLY is the shell's (a bare `read` sets it) — denied",
             "REPLY=%s; read < where; cat $REPLY/%s" % (qa, port)),
            # Codex review, PR #415 round 3: a relative value is the cwd's at the
            # reference, not the hook's — only an absolute value is written out.
            ("variable: W=.; cd <feat/5 worktree>; cat $W/<port> — denied",
             "W=.; cd %s; cat $W/%s" % (feat, port)),
            ("variable: W=.; cat $W/<port> (relative, no cd) is left as written — denied",
             "W=.; cat $W/%s" % port),
            ("variable: W=..; cd <feat/5 worktree>/src; cat $W/<port> — denied",
             "W=..; cd %s/src; cat $W/%s" % (feat, port)),
            ("variable: W=src/test; cd <feat/5 worktree>; cat $W/offer_port.py — denied",
             "W=src/test; cd %s; cat $W/offer_port.py" % feat),
            # Codex review, PR #415 round 4: a builtin's destination attached to
            # its option (`printf -vW`, `read -aW`) is a write to W; BASH_REMATCH
            # is the shell's — a `[[ =~ ]]` rewrites it.
            ("variable: written by `printf -vW` (attached option) — denied",
             "W=%s; printf -vW %%s %s; cat $W/%s" % (qa, feat, port)),
            ("variable: written by `read -aW` (attached option) — denied",
             "W=%s; read -aW < where; cat $W/%s" % (qa, port)),
            ("variable: BASH_REMATCH is the shell's — denied",
             "BASH_REMATCH=%s; [[ %s =~ .* ]]; cat $BASH_REMATCH/%s" % (qa, feat, port)),
            # Codex review, PR #415 round 5: what runs between the assignment
            # and the reference may rewrite W unseen (`source`, `eval`, a
            # function) — only the command right behind the assignment resolves.
            ("variable: a `source` between the assignment and the reference — denied",
             "W=%s; source ./env.sh; cat $W/%s" % (qa, port)),
            ("variable: an `eval` between the assignment and the reference — denied",
             "W=%s; eval \"$(cat env)\"; cat $W/%s" % (qa, port)),
            ("variable: any command between the assignment and the reference — denied",
             "W=%s; setup && cat $W/%s" % (qa, port)),
            # Codex review, PR #415 round 6: IFS decides how an unquoted
            # reference splits — a command naming IFS resolves nothing.
            ("variable: IFS=/ before the assignment splits $W — denied",
             "IFS=/; W=%s; cat $W/%s" % (qa, port)),
            ("variable: IFS=/ between the assignment and the reference — denied",
             "W=%s; IFS=/; cat $W/%s" % (qa, port)),
            ("variable: assigned in a branch — denied",
             "if true; then\nW=%s\nfi; cat $W/%s" % (qa, port)),
            ("variable: read from stdin after the assignment — denied",
             "W=%s; read W < where; cat $W/%s" % (qa, port)),
            ("variable: unset after the assignment — denied",
             "W=%s; unset W; cat $W/%s" % (qa, port)),
            ("variable: a ${W:-default} expansion — denied",
             "W=%s; cat ${W:-%s}/%s" % (qa, feat, port)),
            ("variable: a value with a glob — denied",
             "W=%s/../*/5; cat $W/%s" % (qa.parent, port)),
            ("variable: a single-quoted '$W/<port>' is not expanded — denied",
             "W=%s; bash -c 'cat $W/%s'" % (qa, port)),
            ("variable: a climb out of the port through the variable denied",
             "W=%s; cat $W/src/test/../pricing.py" % qa),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), "read of src/")
        with self.case("variable: a git action on the feat/ ref through the port is denied"):
            self.assertDenied(self.run_bash("W=%s; git -C $W diff qa/5...feat/5 -- %s"
                                            % (qa, port)), "feat/ ref")


class RuleE_QaDispatchSeat(HookTest):
    """2.0.0 (#140): QA writes its suite on a qa/<n> cut AFTER the
    implementation landed on the spec branch, so the branch carries the code
    and the topology no longer protects — the QA dispatch runs under the
    same marker with `seat=qa`. The predicate is unchanged: QA may RUN its
    suite (`acceptance_test` names no src/ operand) and read the suite and
    the port; it may not read the code it runs against, nor touch the
    implementation ref. The deny message names the dispatch and its brief."""

    guard = "guard-blind"
    SUITE = "src/test/java/acme/acceptance"
    PORT = "src/test/java/acme/port/OfferPort.java"
    MAIN = "src/main/java/acme/App.java"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github", acceptance_dir=self.SUITE),
             self.MAIN: "class App {}\n",
             self.SUITE + "/OfferAcceptanceTest.java": "// @Traces(5, S1)\n",
             self.PORT: "// the port: seedOffer, advanceClock, priceCart\n",
             "src/test/java/acme/unit/UnitTest.java": "// unit\n",
             "docs/specs/5/technical-spec.md": "# tech spec\n"},
            commit=True)
        self.git(self.repo, "branch", "-q", "feat/5")
        self.git(self.repo, "checkout", "-q", "-b", "qa/5")
        self.marker = self.repo / ".git/roz-gate/fidelity-dispatch"
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=%s\nseat=qa\n" % self.PORT)

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.repo, agent_type="roz-gate:qa")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_qa_may_run_but_not_read(self):
        repo = self.repo
        for name, cmd in [
            ("seat=qa: running the acceptance suite (mvnw -Dtest=…AcceptanceTest) allowed",
             "./mvnw -q test -Dtest=OfferAcceptanceTest"),
            ("seat=qa: running the suite by pattern allowed",
             "mvn -q test -Dtest='*AcceptanceTest' -Dmaven.gitcommitid.skip=true"),
            ("seat=qa: a pytest acceptance run allowed", "pytest tests/acceptance -q"),
            ("seat=qa: a read under <acceptance_dir> allowed",
             "cat %s/OfferAcceptanceTest.java" % self.SUITE),
            ("seat=qa: a read of the port the marker names allowed", "cat %s" % self.PORT),
            ("seat=qa: the spec docs allowed", "cat docs/specs/5/technical-spec.md"),
            ("seat=qa: git status in the qa worktree allowed",
             "git -C $(git rev-parse --git-common-dir)/roz-gate/wt/qa/5 status --short"),
            ("seat=qa: a test report under target/ (no src/) allowed",
             "cat target/surefire-reports/acme.acceptance.OfferAcceptanceTest.txt"),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))
        with self.case("seat=qa: Read of the suite file allowed"):
            self.assertAllowed(self.tool("Read", file_path=str(
                repo / self.SUITE / "OfferAcceptanceTest.java")))
        for name, cmd, says in [
            ("seat=qa: cat src/main denied", "cat %s" % self.MAIN, "read of src/"),
            ("seat=qa: the deny message names the QA dispatch", "cat %s" % self.MAIN,
             "this is a QA dispatch"),
            ("seat=qa: the deny message names the QA brief", "cat %s" % self.MAIN,
             "references/qa-brief.md"),
            ("seat=qa: the deny message still states the remedy", "cat %s" % self.MAIN,
             "report it as a finding"),
            ("seat=qa: a unit test beside the suite (not the suite, not the port) denied",
             "cat src/test/java/acme/unit/UnitTest.java", "read of src/"),
            ("seat=qa: git diff feat/5 denied", "git diff feat/5 -- src/", "feat/ ref"),
            ("seat=qa: git diff spec/5...feat/5 denied", "git diff spec/5...feat/5",
             "feat/ ref"),
            ("seat=qa: git log origin/feat/5 denied", "git log origin/feat/5 --oneline",
             "feat/ ref"),
            ("seat=qa: a grep over src/main denied", "grep -rn price src/main/", "read of src/"),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), says)
        with self.case("seat=qa: Read of src/main denied, message names the QA dispatch"):
            r = self.tool("Read", file_path=str(repo / self.MAIN))
            self.assertDenied(r, "Read under src/")
            self.assertDenied(r, "this is a QA dispatch")
        with self.case("seat=qa: Grep with path src/main denied"):
            self.assertDenied(self.tool("Grep", pattern="price", path="src/main"),
                              "Grep under src/")

    def test_seat_names_the_dispatch(self):
        for name, marker, says in [
            ("seat=reviewer: the message opens as a fidelity dispatch",
             "issue=5\nfeat=feat/5\nseat=reviewer\n", "this is a fidelity dispatch"),
            ("no seat line (the 1.x marker): a fidelity dispatch",
             "issue=5\nfeat=feat/5\n", "this is a fidelity dispatch"),
            ("an unknown seat value: a fidelity dispatch (the predicate is the same)",
             "issue=5\nfeat=feat/5\nseat=product\n", "this is a fidelity dispatch"),
            ("seat=qa in backticks is normalized",
             "issue=5\nfeat=feat/5\nseat=`qa`\n", "this is a QA dispatch"),
            ("seat=QA (case) is normalized", "issue=5\nfeat=feat/5\nseat=QA\n",
             "this is a QA dispatch"),
        ]:
            self.write(self.marker, marker)
            with self.case(name):
                self.assertDenied(self.run_bash("cat %s" % self.MAIN), says)
        with self.case("seat=reviewer: the message names the fidelity brief"):
            self.write(self.marker, "issue=5\nfeat=feat/5\nseat=reviewer\n")
            self.assertDenied(self.run_bash("cat %s" % self.MAIN), "references/fidelity-brief.md")
        with self.case("the stale-marker remedy no longer says 'fidelity dispatch' alone"):
            self.assertDenied(self.run_bash("cat %s" % self.MAIN), "Not inside a blind dispatch?")
        self.marker.unlink()
        with self.case("marker removed — src/main readable again"):
            self.assertAllowed(self.run_bash("cat %s" % self.MAIN))
