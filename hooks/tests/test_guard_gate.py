"""guard-gate (Bash): rules A-D, F-K. See hooks/README.md for each rule's predicate.

A case table is (name, command) for allowed cases and (name, command,
stderr substring) for denied ones.
"""

import subprocess
from pathlib import Path

from hooktest import HookTest, config_block

SUMMARY_CMD = '''gh issue comment 54 --body "**[intake] · summary**

**Story** — As a user, I want ..."'''
GLAB_SUMMARY_CMD = '''glab issue note 7 --message "**[intake] · summary**

**Story** ..."'''


class FastPath(HookTest):
    """Unrelated commands never reach Python, and never touch the forge."""

    guard = "guard-gate"

    ALLOWED = [
        ("unrelated command passes prefilter", "ls -la && git status"),
        ("plain issue comment passes", 'gh issue comment 54 --body "thanks, will do"'),
    ]

    def test_allowed(self):
        for name, cmd in self.ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))

    def test_questions_batch_needs_no_api(self):
        with self.case("questions batch allowed (no API call)"):
            result = self.bash(r'''gh issue comment 54 --body "**[intake]**

3 questions — when it settles the assignee comments \`summary\`.

**Q1 · Scope** ..."''')
            self.assertAllowed(result)
        with self.case("questions batch made no API call"):
            self.assertEqual(self.api_calls(), [])


class RuleB_GateLabelsAreHumanOnly(HookTest):
    guard = "guard-gate"

    DENIED = [
        ("gate label add blocked (gh)",
         'gh issue edit 5 --add-label "status: ready-for-spec"', "gate labels"),
        ("gate label add blocked (gh, =form)",
         'gh issue edit 5 --add-label="status: ready-for-dev"', "gate labels"),
        ("gate label add blocked (glab)",
         'glab issue update 5 --label "status::ready-for-dev"', "gate labels"),
        ("untokenizable: adding a gate label is still denied",
         'gh issue edit 73 --add-label "status: ready-for-dev" && '
         "gh issue comment 73 --body-file - <<'EOF'\nDon't wait.\nEOF", "gate labels"),
        ("untokenizable: the =form is still denied",
         'gh issue edit 73 --add-label="ready-for-spec" && '
         "gh issue comment 73 --body-file - <<'EOF'\nDon't wait.\nEOF", "gate labels"),
        ("untokenizable: a \\-newline continuation before the value is still denied "
         "(codex, PR #100)",
         'gh issue edit 73 --add-label \\\n   "status: ready-for-dev" && '
         "gh issue comment 73 --body-file - <<'EOF'\nDon't wait.\nEOF", "gate labels"),
        ("untokenizable: a tab before the value is still denied",
         'gh issue edit 73 --add-label\t"status: ready-for-dev" && '
         "gh issue comment 73 --body-file - <<'EOF'\nDon't wait.\nEOF", "gate labels"),
        ("untokenizable: glab update --label is still denied",
         'glab issue update 73 --label "status::ready-for-dev" && '
         'glab issue note 73 --message "x" <<\'EOF\'\nDon\'t wait.\nEOF', "gate labels"),
    ]
    ALLOWED = [
        ("gate label remove allowed",
         'gh issue edit 5 --remove-label "status: ready-for-spec" --add-label "track: spec"'),
        ("glab list filter allowed",
         'glab issue list --label "status::ready-for-spec" --output json'),
        ("gh list filter allowed",
         'gh issue list --label "status: ready-for-spec" --json number'),
        ("label create allowed (init)",
         'gh label create "status: ready-for-spec" --color 0e8a16 --description "gate"'),
        # #94: an untokenizable command (an apostrophe in a heredoc body) used
        # to be judged on "both halves anywhere" — the STOP protocol's own swap
        # beside its comment was denied. The fallback judges the add value.
        ("untokenizable: the STOP swap + a heredoc body with an apostrophe allowed",
         'gh issue edit 73 --remove-label "status: ready-for-dev" --add-label "status: blocked" && '
         "gh issue comment 73 --body-file - <<'EOF'\n**[next-stage] · blocked**\n"
         "B5b didn't finish; the reviewer stopped.\n"
         "**To resume:** clear `status: blocked`, apply `status: ready-for-dev`.\nEOF"),
        ("untokenizable: a remedy text naming the gate label is not an add",
         'gh issue edit 73 --add-label "status: blocked" && '
         "gh issue comment 73 --body-file - <<'EOF'\n**[next-stage] · blocked**\n"
         "Don't re-apply ready-for-dev; swap blocked→in-spec-review.\n"
         "**To resume:** clear `status: blocked`, apply `status: in-spec-review`.\nEOF"),
    ]

    def test_denied(self):
        for name, cmd, says in self.DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), says)

    def test_allowed(self):
        for name, cmd in self.ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))


class RuleC_MarkerCommentNeverOpensWithAQuote(HookTest):
    """Static rule, no API. The B4 runaway: patrol reads a quote-opening agent
    comment as a human answer and the loop replies to itself."""

    guard = "guard-gate"

    DENIED = [
        ("quote-opening readback denied",
         '''gh pr comment 12 --body "> 你說的是要在讀取時就擋掉過期的 offer

**[review] · answer**

對,規則 R4 就是這個意思。"''', "marker on line one"),
        ("whitespace-led quote still denied", '''gh issue comment 54 --body "

   > the quoted claim
**[reviewer] · question** is this measured?"''', "open with its marker"),
        ("thread-reply via gh api denied (✅ marker)",
         '''gh api -X POST "repos/o/r/pulls/12/comments/9/replies" -f body="> the finding as stated

✅ [reviewer] resolved — fixed in abc123."''', "open with its marker"),
        ("glab message form denied", '''glab issue note 7 --message "> 原本的問題

**[qa] · addressed** covered by the new fixture."''', "open with its marker"),
        ("body-file heredoc parsed and denied", '''gh pr comment 12 --body-file - <<EOF
> the quoted claim

**[review] · answer**
EOF''', "open with its marker"),
        ("unjudgeable marker-carrying body-file fails closed",
         'printf "**[qa] · x**" | gh pr comment 12 --body-file -', "cannot judge"),
        ("ANSI-C quoted body denied",
         r"gh pr comment 12 --body $'> quoted\n\n**[review] · answer**'", "open with its marker"),
        ("glued --field=body= form denied",
         '''gh api -X POST "repos/o/r/pulls/12/comments/9/replies" --field=body="> the finding

✅ [reviewer] resolved — fixed."''', "open with its marker"),
    ]
    ALLOWED = [
        ("marker first, quote below — the remedy — allowed",
         '''gh pr comment 12 --body "**[review] · answer**

> 你說的是要在讀取時就擋掉過期的 offer

對,規則 R4 就是這個意思。"'''),
        ("quote-opening body with no marker allowed (scoping)",
         '''gh pr comment 12 --body "> just quoting a teammate

agreed, merging."'''),
        ("CR body may open with a quote (comments only)",
         '''gh pr create --title t --body "> quoting the spec intro
see **[R4]** below"'''),
    ]
    # Segment splitting (1.14.1): a compound line's api -F must never be read as
    # the comment segment's --body-file (the dogfooded false positive). Glued,
    # unspaced operators: codex review on PR #2 -- token equality alone missed
    # `x=y&&gh`, reproducing the very false positive the PR fixed.
    SEGMENTS_DENIED = [
        ("semicolon-joined quote-opening comment still denied",
         '''gh pr view 12; gh pr comment 12 --body "> quoted claim

**[qa] · addressed** done."''', "open with its marker"),
        ("glued semicolon quote-opening comment still denied",
         '''gh pr view 12;gh pr comment 12 --body "> quoted claim

**[qa] · addressed** done."''', "open with its marker"),
    ]
    SEGMENTS_ALLOWED = [
        ("compound api -F + marker comment allowed",
         'gh api graphql -f query="q" -F owner=acme -F repo=demo -F pr=101 && '
         'gh issue comment 5 --body "**[intake] · note** all three channels are clean."'),
        ("pipe segment does not leak flags across the boundary",
         'gh api "repos/o/r/pulls/12/comments" -F per_page=50 | head -5 && '
         'gh issue comment 5 --body "**[review] · answer** see thread."'),
        ("glued && operator: api -F + marker comment allowed",
         'gh api graphql -f query="q" -F owner=acme&&'
         'gh issue comment 5 --body "**[intake] · note** all clean."'),
        ("glued pipe does not leak flags across the boundary",
         'gh pr list --limit 50|head -3 && '
         'gh issue comment 5 --body "**[review] · answer** done."'),
    ]

    def test_denied(self):
        for name, cmd, says in self.DENIED + self.SEGMENTS_DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), says)

    def test_allowed(self):
        for name, cmd in self.ALLOWED + self.SEGMENTS_ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))

    def test_only_forge_writes_and_no_api(self):
        with self.case("non-forge command with marker+quote allowed (gh/glab only)"):
            self.assertAllowed(
                self.bash('git commit -m "> odd subject **[not a protocol write]**"'))
        with self.case("rule C made no API call"):
            self.assertEqual(self.api_calls(), [])

    def test_body_file_read_back(self):
        quoted = self.tmp / "body-quoted.md"
        quoted.write_text("> quoted claim\n\n**[review] · answer**\n")
        marker_first = self.tmp / "body-ok.md"
        marker_first.write_text("**[review] · answer**\n\n> quoted claim\n")
        with self.case("body-file read back and denied"):
            self.assertDenied(self.bash("gh pr comment 12 --body-file %s" % quoted),
                              "open with its marker")
        with self.case("body-file with marker-first body allowed"):
            self.assertAllowed(self.bash("gh pr comment 12 --body-file %s" % marker_first))


class RuleF_QuestionOptionsAreBullets(HookTest):
    """Static rule, no API. Issue #109: a (2a) thread wrote its options as
    prose; the forge renders consecutive lines as one paragraph, so the
    holder's phone showed one run-together sentence with nothing for `3a`
    to point at."""

    guard = "guard-gate"

    # The #109 thread body, verbatim.
    PROSE = """[em] · Q3 · Sort parameter semantics

The standard sort query param is accepted without error but has zero effect — WorkspaceActionLogRepoImpl hardcodes ORDER BY createdAt DESC, id DESC regardless of pageable.getSort() (same as the UserActionLogController/Repo sibling) — acceptable for this story, or does AC-6 require sort to actually work?

(a) Accept the no-op sort as consistent with existing convention; document as a known limitation, no code change this story. ← ✅ recommended (b) Extend WorkspaceActionLogRepoImpl to honor pageable.getSort(), expanding scope beyond "expose an endpoint over an existing service.\""""  # noqa: E501 — verbatim
    GOOD = """**[em] · Q3 · Sort parameter semantics**

Does AC-6 require `sort` to work, or is the no-op acceptable for this story?

- (a) Accept the no-op sort; document it as a known limitation. ← ✅ recommended
- (b) Honor `pageable.getSort()` — scope beyond "expose an endpoint".

*The sibling endpoint has the same no-op; (b) is a new feature.*"""

    DENIED = [
        ("#109's thread body verbatim — options as prose — denied",
         'gh api -X POST "repos/o/r/pulls/12/comments" -f body=\'%s\' -f commit_id=abc '
         '-f path=docs/specs/5/spec.md -F line=40 -f side=RIGHT' % PROSE.replace("'", "'\\''"),
         "Q3 has none"),
        ("options on consecutive bare lines (the forge joins them) denied",
         '''gh pr comment 12 --body "**[em] · Q3 · Sort parameter semantics**

Does AC-6 require sort to work?

(a) Accept the no-op sort. ← ✅ recommended
(b) Honor the sort parameter.

*why*"''', "Q3 has none"),
        ("a single option bullet is not a list — denied",
         '''gh pr comment 12 --body "**[em] · Q1 · lock strategy**

Row or table lock?

- (a) row lock ← ✅ recommended, (b) table lock

*Bounds contention.*"''', "Q1 has none"),
        ("intake batch: the second question without bullets — names it",
         r'''gh issue comment 5 --body "**[intake]** 2 questions — discuss below (\`1a 2b\` shorthand welcome).

**Q1 · Scope**

- (a) the endpoint only ← ✅ recommended
- (b) the endpoint and the export

*The export is its own story.*

**Q2 · Driver**

(a) cron ← ✅ recommended (b) webhook

*Cron exists already.*"''', "Q2 has none"),  # noqa: E501
        ("a story-level title is a question — denied",
         '''gh pr comment 12 --body "**[product] · Q2 · Export scope (story-level)**

Is the export part of this story?

(a) no ← ✅ recommended (b) yes

*why*"''', "Q2 has none"),
        ("a list-item title with prose options denied",
         '''gh pr comment 12 --body "- **[em] · Q1 · lock strategy**
  Row or table lock? (a) row ← ✅ recommended (b) table. *why*"''', "Q1 has none"),
        ("glab discussions form denied",
         '''glab api -X POST "projects/:id/merge_requests/7/discussions" -f body="**[em] · Q1 · lock strategy**

Row or table lock?

(a) row lock ← ✅ recommended (b) table lock

*why*" -f "position[position_type]=text"''', "Q1 has none"),  # noqa: E501
        # #521: an apostrophe in the heredoc body left shlex without tokens.
        ("untokenizable: a heredoc body with an apostrophe and prose options — denied (#521)",
         "gh pr comment 12 --body-file - <<'EOF'\n**[em] · Q1 · lock strategy**\n\n"
         "Row or table lock? The loop's choice.\n\n(a) row ← ✅ recommended (b) table\nEOF",
         "Q1 has none"),
        ("body-file heredoc parsed and denied", '''gh pr comment 12 --body-file - <<EOF
**[em] · Q1 · lock strategy**

Row or table lock?

(a) row lock ← ✅ recommended (b) table lock
EOF''', "Q1 has none"),
        ("ANSI-C quoted body denied",
         r"gh pr comment 12 --body $'**[em] · Q1 · lock strategy**\n\nRow or table?\n\n"
         r"(a) row ← ✅ recommended (b) table'", "Q1 has none"),
        # The label is free text (codex review, PR #112): punctuation in it
        # does not turn a question into a non-question.
        ("a label with a colon is still a question — denied",
         '''gh pr comment 12 --body "**[em] · Q1 · Scope: exports**

Is the export in?

(a) no ← ✅ recommended (b) yes"''', "Q1 has none"),
        ("a label with a parenthetical is still a question — denied",
         '''gh pr comment 12 --body "**[em] · Q1 · Sort (pagination)**

Does sort apply?

(a) no ← ✅ recommended (b) yes"''', "Q1 has none"),
        ("an unbolded label with a colon is still a question — denied",
         '''gh pr comment 12 --body "[em] · Q1 · Scope: exports

Is the export in?

(a) no ← ✅ recommended (b) yes"''', "Q1 has none"),
    ]
    ALLOWED = [
        ("the prescribed shape allowed", 'gh pr comment 12 --body "%s"' % GOOD),
        ("asterisk and numbered list markers allowed",
         '''gh pr comment 12 --body "**[em] · Q1 · lock strategy**

Row or table lock?

* (a) row lock ← ✅ recommended
* (b) table lock

**Q2 · Driver**

1. (a) cron ← ✅ recommended
2. (b) webhook"'''),
        ("option bullets with detail sub-bullets allowed",
         '''gh pr comment 12 --body "**[em] · Q1 · lock strategy**

- (a) row lock ← ✅ recommended
  - bounds contention
- (b) table lock"'''),
        ("a batch where every question has bullets allowed",
         '''gh issue comment 5 --body "**[intake]** 2 questions.

**Q1 · Scope**

- (a) the endpoint only ← ✅ recommended
- (b) both

**Q2 · Driver**

- (a) cron ← ✅ recommended
- (b) webhook"'''),
        ("a resolved item — the title shares its line — allowed",
         '''gh pr comment 12 --body "**[spec-answers] · folded**

**[em] · Q1 · lock strategy** — resolved.
**Resolved:** (a) row lock — paul. Folded into R4."'''),
        ("a bolded ruling line allowed",
         '''gh issue comment 5 --body "**[intake] · note**

**Q1 · Scope → (a)**
**Q2 · Driver → (b)**"'''),
        ("an unbolded resolved item allowed",
         '''gh pr comment 12 --body "[em] · Q1 · lock strategy — resolved.
**Resolved:** (a) row lock — paul."'''),
        ("text after the closing bold is not a title — allowed",
         '''gh pr comment 12 --body "**Q1 · Scope** — the holder's call, see the thread."'''),
        ("a rulings list — each title shares its line — allowed",
         '''gh issue comment 5 --body "**[intake] · note** rulings so far:

**Q1 · Scope** → (a)
**Q2 · Driver** → (b)"'''),
        ("an answer that mentions options allowed",
         '''gh api -X POST "repos/o/r/pulls/12/comments/9/replies" -f body="**[review] · answer**

(a) it is — see R4; (b) was never on the table."'''),
        ("untokenizable: a heredoc question with bullets and an apostrophe allowed (#521)",
         "gh pr comment 12 --body-file - <<'EOF'\n"
         + GOOD.replace("Does", "The loop's ask: does", 1) + "\nEOF"),
        ("a question-shaped CR body allowed (comments only)",
         '''gh pr create --title t --body "**[em] · Q1 · lock strategy**

(a) row (b) table"'''),
    ]

    def test_denied(self):
        for name, cmd, says in self.DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), says)

    def test_allowed(self):
        for name, cmd in self.ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))

    def test_only_forge_writes_and_no_api(self):
        with self.case("non-forge command carrying a prose question allowed (gh/glab only)"):
            self.assertAllowed(self.bash(
                'git commit -m "**[em] · Q3 · label** (a) row (b) table"'))
        with self.case("rule F made no API call"):
            self.assertEqual(self.api_calls(), [])

    def test_body_file_read_back(self):
        prose = self.tmp / "q-prose.md"
        prose.write_text(self.PROSE + "\n")
        good = self.tmp / "q-good.md"
        good.write_text(self.GOOD + "\n")
        with self.case("body-file read back and denied"):
            self.assertDenied(self.bash("gh pr comment 12 --body-file %s" % prose),
                              "Q3 has none")
        with self.case("body-file with the prescribed shape allowed"):
            self.assertAllowed(self.bash("gh pr comment 12 --body-file %s" % good))


class RuleG_StopCommentNamesItsResume(HookTest):
    """Static rule, no API. Issue #98 (ADMC #73): the STOP comment named no
    label move and no channel; the human left `blocked` on and answered as
    a top-level CR comment — neither heard."""

    guard = "guard-gate"

    STOP = """**[next-stage] · blocked**

Step A4 died: the push of `spec/5` was rejected (non-fast-forward).
Remote: `spec/5` exists at `abc1234`, no CR. Recommended: fetch, rebase the
worktree commit onto `origin/spec/5`, push again.

<details><summary>Evidence</summary>

    ! [rejected] spec/5 -> spec/5 (fetch first)

</details>"""
    RESUME = ("**To resume:** clear `status: blocked`, apply `status: ready-for-spec` — "
              "yourself, or tell the main agent; nothing to answer — run the remedy first.")
    GOOD = STOP.replace("<details>", RESUME + "\n\n<details>", 1)

    DENIED = [
        ("a STOP comment without the resume line — denied",
         'gh issue comment 5 --body "%s"' % STOP, "resume line"),
        ("glab form denied",
         'glab issue note 5 --message "%s"' % STOP, "resume line"),
        ("api form denied",
         "gh api -X POST repos/o/r/issues/5/comments -f body='%s'" % STOP, "resume line"),
        ("heredoc body-file denied",
         "gh issue comment 5 --body-file - <<'EOF'\n%s\nEOF" % STOP, "resume line"),
        ("ANSI-C quoted body denied",
         r"gh issue comment 5 --body $'**[integrate] · blocked**\n\nconflict in a.txt; "
         r"see below.'", "resume line"),
        ("the resume line in another segment is not in the body — denied",
         'gh issue comment 5 --body "%s" && echo "%s"' % (STOP, RESUME), "resume line"),
        ("the line without its bold opening is not the line — denied",
         'gh issue comment 5 --body "%s"' % STOP.replace(
             "<details>", "To resume: clear blocked, apply ready-for-spec.\n\n<details>", 1),
         "resume line"),
        # Codex review, PR #114: the line must CLOSE the must-read.
        ("the resume line only inside the folded evidence — denied",
         'gh issue comment 5 --body "%s"' % STOP.replace(
             "</details>", RESUME + "\n</details>", 1), "resume line"),
        ("the resume line followed by more must-read prose — denied",
         'gh issue comment 5 --body "%s"' % STOP.replace(
             "<details>", RESUME + "\n\nAlso: the worktree is gone.\n\n<details>", 1),
         "resume line"),
        # #521 (C37 r5): an apostrophe in a heredoc body left shlex without
        # tokens, and rules C, F and G skipped the command — fail closed now.
        ("untokenizable: a heredoc body with an apostrophe, the resume line after "
         "</details> — denied (#521)",
         "gh issue comment 5 --body-file - <<'EOF'\n%s\n%s\nEOF" % (
             STOP.replace("Remote:", "The loop's remote:", 1), RESUME), "resume line"),
        ("untokenizable: the same body through a file a heredoc writes — denied "
         "(#521, C37 r5's shape)",
         "cat > /nonexistent-521/blocked.md <<'EOF' && "
         "gh issue comment 5 --body-file /nonexistent-521/blocked.md\n%s\n%s\nEOF" % (
             STOP.replace("Remote:", "The loop's remote:", 1), RESUME), "resume line"),
        ("untokenizable: a well-formed body in a file the guard cannot read yet — denied, "
         "as when tokenized (#521)",
         "cat > /nonexistent-521/blocked.md <<'EOF' && "
         "gh issue comment 5 --body-file /nonexistent-521/blocked.md\n%s\nEOF" % (
             GOOD.replace("Remote:", "The loop's remote:", 1)), "cannot judge"),
        ("untokenizable: a marker in an inline body the guard cannot read — denied (#521)",
         "gh issue comment 5 --body $'**[next-stage] · blocked**\\n\\nthe loop\\'s "
         "push failed.'", "cannot be tokenized"),
    ]
    ALLOWED = [
        ("the prescribed shape allowed", 'gh issue comment 5 --body "%s"' % GOOD),
        ("glab prescribed shape allowed", 'glab issue note 5 --message "%s"' % GOOD),
        ("integrate's phase-less resume line allowed",
         '''gh issue comment 5 --body "**[integrate] · blocked**

Round 3 of 3 red: 3 harness issues in a row, all in AcceptanceSupport.

**To resume:** clear `status: blocked` — nothing else; patrol re-runs integrate."'''),
        ("`blocked` in prose with no STOP title allowed",
         '''gh pr comment 12 --body "**[review] · question** — the merge is blocked on a conflict in a.txt; which side wins?"'''),  # noqa: E501
        ("a title sharing its line is not the STOP title — allowed",
         '''gh issue comment 5 --body "**[next-stage] · blocked** — see the thread; nothing to resume."'''),  # noqa: E501
        ("no evidence block at all — the line last — allowed",
         'gh issue comment 5 --body "%s"' % (STOP.split("<details>", 1)[0] + RESUME)),
        ("untokenizable: a well-formed heredoc body with an apostrophe allowed (#521)",
         "gh issue comment 5 --body-file - <<'EOF'\n%s\nEOF" % GOOD.replace(
             "Remote:", "The loop's remote:", 1)),
        ("untokenizable: an unmarked comment allowed (#521)",
         "gh issue comment 5 --body-file - <<'EOF'\nthe loop's turn\nEOF"),
        ("untokenizable: a non-comment heredoc carrying the STOP title allowed (#521)",
         "cat > notes.md <<'EOF'\n%s\nthe loop's notes\nEOF" % STOP),
        ("the title quoted inside a sentence allowed",
         '''gh issue comment 5 --body "✅ [next-stage] resumed — the **[next-stage] · blocked** comment above is handled."'''),  # noqa: E501
    ]

    def test_denied(self):
        for name, cmd, says in self.DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), says)

    def test_allowed(self):
        for name, cmd in self.ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))

    def test_only_forge_writes_and_no_api(self):
        with self.case("non-forge command carrying the STOP title allowed (gh/glab only)"):
            self.assertAllowed(self.bash('git commit -m "**[next-stage] · blocked**"'))
        with self.case("rule G made no API call"):
            self.assertEqual(self.api_calls(), [])

    def test_body_file_read_back(self):
        stop = self.tmp / "stop.md"
        stop.write_text(self.STOP + "\n")
        good = self.tmp / "stop-good.md"
        good.write_text(self.GOOD + "\n")
        with self.case("body-file read back and denied"):
            self.assertDenied(self.bash("gh issue comment 5 --body-file %s" % stop),
                              "resume line")
        with self.case("body-file with the resume line allowed"):
            self.assertAllowed(self.bash("gh issue comment 5 --body-file %s" % good))


# The E2 fixture's exact technical-spec.md (the scripted double's output).
TS_WITH_SECTION = """# Technical spec #5

## Contract
- `price(cart, now)` excludes offers with `expires_at < now`.

## §9 Open questions
- **[implementer] · Qx · clock source**

  Which clock does `now` come from — the DB's or the API caller's?
"""
TS_MOVED = """# Technical spec #5

## Contract
- `price(cart, now)` excludes offers with `expires_at < now`.
  (open question on the clock source: spec.md Q9)
"""
TS_POINTER_ONLY = """# Technical spec #5

## §9 Open questions
- moved → spec.md Q9
"""
SPEC_MD = "# Spec #5\n\n## Open Questions\n- **[implementer] · Q9 · Clock source**\n"


class RuleD_OpenQuestionsHaveOneHome(HookTest):
    """A commit never carries an open-questions section in a technical-spec.md
    under specs_dir (1.15.0; E2 measured 0/5 on prose). The steps share one
    repo and run in order."""

    guard = "guard-gate"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github", specs_dir="docs/specs")})
        (self.repo / "sub").mkdir()
        self.ts = self.repo / "docs/specs/5/technical-spec.md"

    def stage(self, technical_spec):
        """Write technical-spec.md and spec.md, then stage everything."""
        self.write(self.ts, technical_spec)
        self.write(self.repo / "docs/specs/5/spec.md", SPEC_MD)
        self.git(self.repo, "add", "-A")

    def test_rule_d(self):
        repo = self.repo
        self.stage(TS_WITH_SECTION)
        with self.case("rule D: §9 section left in technical-spec.md denied"):
            self.assertDenied(self.bash('git commit -m "spec: #5 refinement"', repo),
                              "open-questions section")
        with self.case("rule D: message carries the remedy (move + delete, A6)"):
            self.assertDenied(self.bash('git commit -m "spec: #5 refinement"', repo),
                              "delete it here")
        with self.case("rule D: judged from a subdirectory"):
            self.assertDenied(self.bash("git commit -am x", repo / "sub"), "open-questions section")
        # The block's two homes (#94): specs_dir read from CLAUDE.local.md too.
        local = self.new_repo({"CLAUDE.md": "# Project\n",
                               "CLAUDE.local.md": config_block(forge="github",
                                                               specs_dir="docs/specs")})
        self.write(local / "docs/specs/5/technical-spec.md", TS_WITH_SECTION)
        self.write(local / "docs/specs/5/spec.md", SPEC_MD)
        self.git(local, "add", "-A")
        with self.case("rule D: block only in CLAUDE.local.md — §9 section still denied"):
            self.assertDenied(self.bash('git commit -m "spec: #5 refinement"', local),
                              "open-questions section")
        with self.case("rule D: compound line (cd && git commit) denied"):
            self.assertDenied(self.bash("git add -A && git -c user.name=t commit -m x", repo),
                              "open-questions section")
        with self.case("rule D: a comment body mentioning git commit is not a commit"):
            self.assertAllowed(self.bash(
                'gh pr comment 12 --body "**[review] · answer** run git commit after the fix"',
                repo))

        self.stage(TS_MOVED)
        with self.case("rule D: moved — pointer line under another heading — allowed"):
            self.assertAllowed(self.bash('git commit -m "spec: #5 refinement"', repo))

        self.stage(TS_POINTER_ONLY)
        with self.case("rule D: heading kept as pointer-only section still denied"):
            self.assertDenied(self.bash("git commit -m x", repo), "open-questions section")

        self.stage(TS_WITH_SECTION)
        self.write(self.ts, TS_MOVED)  # fixed in the working tree, not re-staged
        with self.case("rule D: fixed in the working tree but stale in the index denied"):
            self.assertDenied(self.bash("git commit -m x", repo), "git add")

        self.git(repo, "add", "-A")
        with self.case("rule D: spec.md's own Open Questions is the destination, not a hit"):
            self.assertAllowed(self.bash("git commit -m x", repo))

        self.write(self.ts, TS_WITH_SECTION)  # unstaged
        with self.case("rule D: unstaged working-tree section denied (commit -a would take it)"):
            self.assertDenied(self.bash("git commit -am x", repo), "working tree")

        self.git(repo, "checkout", "-q", "--", "docs/specs/5/technical-spec.md")
        self.write(repo / "notes/9/technical-spec.md", TS_WITH_SECTION)
        with self.case("rule D: a technical-spec.md outside specs_dir is not in scope"):
            self.assertAllowed(self.bash("git add -A && git commit -m x", repo))

    def test_judged_where_the_commit_runs(self):
        """#516 (E2 r3): the repository is the one a `git -C <dir>` or a
        preceding `cd <dir>` names, never the hook's own cwd."""
        repo = self.repo
        self.stage(TS_WITH_SECTION)
        clean = self.new_repo(
            {"CLAUDE.md": config_block(forge="github", specs_dir="docs/specs")})
        with self.case("rule D: git -C <repo> commit from another repo is judged in <repo>"):
            self.assertDenied(self.bash("git -C %s commit -m x" % repo, clean),
                              "open-questions section")
        with self.case("rule D: a variable set in the call names the -C dir (E2 r3)"):
            self.assertDenied(self.bash(
                'W=%s; git -C "$W" add -- docs && git -C "$W" commit -F - <<\'EOF\'\n'
                "spec: #5\nEOF\necho \"EXIT=$?\"" % repo, clean), "open-questions section")
        with self.case("rule D: cd <repo> && git commit from another repo is judged in <repo>"):
            self.assertDenied(self.bash("cd %s && git commit -m x" % repo, clean),
                              "open-questions section")
        # codex review, PR #517: a cd form the tracker does not model leaves the
        # place unknown — judged in the hook's cwd, never at the previous `cd`
        elsewhere = self.new_dir()
        for form in ("cd -", "cd -P %s" % elsewhere, "pushd %s" % repo, "popd", "cd"):
            with self.case("rule D: `cd <non-repo> && %s && git commit` is judged in the cwd"
                           % form.split(" /")[0]):
                self.assertDenied(self.bash("cd %s && %s && git commit -m x" % (elsewhere, form),
                                            repo), "open-questions section")
        # codex review, PR #517: a segment that may change a name the tracker
        # holds drops every tracked name — `$W` is then unknown, judged in the cwd
        for change in ("export W=%s" % repo, "unset W", "read W </dev/null",
                       "for W in %s; do :; done" % repo, "{ W=%s; }" % repo):
            with self.case("rule D: `W=<clean>; %s; git -C \"$W\" commit` is judged in the cwd"
                           % change.split(" ")[0]):
                self.assertDenied(self.bash('W=%s; %s; git -C "$W" commit -m x'
                                            % (clean, change), repo), "open-questions section")
        # codex review, PR #517: the cwd is always judged and the tracked places
        # only add to it, so no tracking slip lets less through than before #516
        with self.case("rule D: git -C <clean repo> from a repo with the section — the cwd "
                       "is still judged, denied"):
            self.assertDenied(self.bash("git -C %s commit -m x" % clean, repo),
                              "open-questions section")
        with self.case("rule D: `cd <missing> || git commit` from a guarded cwd denied"):
            self.assertDenied(self.bash("cd %s/missing || git commit -m x" % clean, repo),
                              "open-questions section")
        with self.case("rule D: chained `git -C <clean> -C <guarded> commit` denied"):
            self.assertDenied(self.bash("git -C %s -C %s commit -m x" % (clean, repo), clean),
                              "open-questions section")
        self.git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                 "--allow-empty", "-m", "init")
        self.git(repo, "worktree", "add", "-q", "-b", "spec/5",
                 str(repo / ".git/roz-gate/wt/spec/5"))
        self.stage(TS_MOVED)  # the main tree is clean; the worktree still has §9
        with self.case("rule D: a loop worktree named by its roz-gate/wt suffix is judged"):
            self.assertDenied(self.bash(
                'git -C "$(git rev-parse --git-common-dir)/roz-gate/wt/spec/5" commit -m x',
                repo / "sub"), "open-questions section")
        with self.case("rule D: E2 r3's shape from a clean cwd into a guarded worktree denied, "
                       "the worktree named"):
            self.assertDenied(self.bash(
                'W=%s; git -C "$W" add -- docs && git -C "$W" commit -F - <<\'EOF\'\n'
                "spec: #5\nEOF" % (repo / ".git/roz-gate/wt/spec/5"), clean),
                "roz-gate/wt/spec/5/docs/specs/5/technical-spec.md")
        # codex review, PR #517: a heredoc body is data — a `cd` line in a
        # commit message names no place
        with self.case("rule D: a `cd <guarded>` line in a commit-message heredoc is not a cd"):
            self.assertAllowed(self.bash(
                "git commit --allow-empty -F - <<'EOF'\nspec: #5\ncd %s\nEOF"
                % (repo / ".git/roz-gate/wt/spec/5"), clean))
        with self.case("rule D: git -C <repo> commit with the section moved is allowed"):
            self.assertAllowed(self.bash("git -C %s commit -m x" % repo, clean))

    def test_no_config_block(self):
        repo = self.new_repo(commit=True, branch="spec/1")
        self.write(repo / "docs/specs/1/technical-spec.md", TS_WITH_SECTION)
        self.git(repo, "add", "-A")
        with self.case("rule D: repo without a Roz Gate config block untouched"):
            self.assertAllowed(self.bash("git commit -m x", repo))


class RuleA_IntakeSummaryTrigger(HookTest):
    """An intake summary is posted only when the gate holder asked for it (or a
    gate label authorizes the finalize). Each case swaps the fake gh's issue
    JSON (tests/fx/)."""

    guard = "guard-gate"

    # (name, fixture, stderr substring or None for allowed)
    GITHUB = [
        ("summary without trigger blocked (#54 case)", "gh_no_trigger.json",
         "human decision point"),
        ("summary after gate holder's 'summary' allowed", "gh_summary.json", None),
        ("summary with gate label allowed (finalize)", "gh_gate_label.json", None),
        ("duplicate summary blocked", "gh_already.json", "already"),
        ("'summary' from non-gate-holder blocked", "gh_wrong_person.json", "gate holder"),
        # The summary-request line rule: corrections + summary in one comment.
        ("corrections + last-line summary allowed", "gh_corrections_lastline.json", None),
        ("first-line summary allowed", "gh_firstline.json", None),
        ("mid-text summary mention blocked", "gh_midline.json", "human decision point"),
        ("finalize regen after bystander chatter allowed", "gh_gate_label_bystander.json", None),
    ]

    def check(self, result, says):
        if says is None:
            self.assertAllowed(result)
        else:
            self.assertDenied(result, says)

    def test_github(self):
        for name, fx, says in self.GITHUB:
            with self.case(name), self.fixture(gh=fx):
                self.check(self.bash(SUMMARY_CMD), says)
        with self.case("unparseable issue ref blocked"):
            self.assertDenied(self.bash(
                'gh issue comment https://github.com/x/y/issues/54 '
                '--body "**[intake] · summary** ..."'), "adapter form")

    def test_api_failure_fails_closed(self):
        with self.case("API failure fails closed with retry wording"), self.fixture(fail=True):
            self.assertDenied(self.bash(SUMMARY_CMD), "NOT a protocol block")

    def test_bot_mode(self):
        """Bot mode (1.7.0): identity comes from the project's config block."""
        config = config_block(forge="github", agent_identity="bot", bot_login="roz-bot")
        repo = self.new_repo({"CLAUDE.md": "## Development Workflow (Roz Gate)\n\n" + config})
        (repo / "sub").mkdir()
        cases = [
            ("bot mode: bot-posted summary counts as already-posted",
             "gh_bot_already.json", repo, "already"),
            ("bot mode: human quoting the marker doesn't count",
             "gh_bot_human_quote.json", repo, None),
            ("bot mode: bot-authored unassigned issue denied",
             "gh_bot_orphan.json", repo, "no human gate holder"),
            ("bot mode: config found from a subdirectory",
             "gh_bot_human_quote.json", repo / "sub", None),
        ]
        for name, fx, cwd, says in cases:
            with self.case(name), self.fixture(gh=fx):
                self.check(self.bash(SUMMARY_CMD, cwd), says)
        # The block's two homes (#94): ADMC runs in bot mode with its block in
        # CLAUDE.local.md — rule A silently ran in user mode there.
        local = self.new_repo({"CLAUDE.md": "# Project\n", "CLAUDE.local.md": config})
        with self.case("bot mode: block only in CLAUDE.local.md — bot-authored unassigned issue "
                       "denied"), self.fixture(gh="gh_bot_orphan.json"):
            self.check(self.bash(SUMMARY_CMD, local), "no human gate holder")

    def test_gitlab(self):
        with self.case("glab summary after 'summary' allowed"):
            self.assertAllowed(self.bash(GLAB_SUMMARY_CMD))
        # #176: every notes page — a page is 100 notes.
        with self.case("glab: the holder's `summary` on page 2 — allowed (#176)"), \
                self.fixture(glab_notes="glab_notes_summary_paged.json"):
            self.assertAllowed(self.bash(GLAB_SUMMARY_CMD))
        with self.case("glab: a summary already posted on page 2 — denied (#176)"), \
                self.fixture(glab_notes="glab_notes_summary_already_paged.json"):
            self.assertDenied(self.bash(GLAB_SUMMARY_CMD), "already")
        with self.case("glab: rule A reads every notes page (#176)"):
            self.bash(GLAB_SUMMARY_CMD)
            self.assertIn("glab api --paginate projects/:id/issues/7/notes?per_page=100",
                          self.api_calls())

    def test_forge_bot_holder(self):
        """#176: a forge-shaped bot never holds the gate — user mode, no
        `bot_login` configured (rule I's helper, PR #177)."""
        for name, fx in (("an unassigned issue by a GitHub App (`is_bot`)",
                          "gh_summary_app_author.json"),
                         ("an unassigned issue by a `[bot]` login",
                          "gh_summary_suffix_author.json")):
            with self.case("rule A: %s has no holder — denied (#176)" % name), \
                    self.fixture(gh=fx):
                self.assertDenied(self.bash(SUMMARY_CMD), "no human gate holder")
        for name, fx in (("an unassigned issue by a `project_<id>_bot_`",
                          "glab_issue_summary_projbot.json"),
                         ("a bot assignee and a `group_<id>_bot_` author",
                          "glab_issue_summary_botassignee.json")):
            with self.case("rule A: glab: %s has no holder — denied (#176)" % name), \
                    self.fixture(glab_issue=fx):
                self.assertDenied(self.bash(GLAB_SUMMARY_CMD), "no human gate holder")


REPLY_BODY = ("**[intake] · reply**\n\n**kai** — Q1 → (a) is recorded as your input; "
              "TaikerLiang confirms it with the gate label.")
REPLY_CMD = 'gh issue comment 7 --body "%s"' % REPLY_BODY
GLAB_REPLY_CMD = 'glab issue note 7 --message "%s"' % REPLY_BODY


class RuleI_IntakeReplyAnswersAHuman(HookTest):
    """2.5.0 (#174): patrol replies on an intake thread until the gate label —
    a body opening with `**[intake] · reply**` is allowed only when a human
    comment follows the latest agent `**[intake]` comment, a human holder
    exists and no gate label is present. GitHub reads REST
    `issues/<n>/comments` (fx/gh_rest_*: `user.type`, the `[bot]` login);
    the issue view is fx/gh_issue_*."""

    guard = "guard-gate"

    # (name, issue fixture, comments fixture, stderr substring or None)
    GITHUB = [
        ("a human comment after the batch — allowed", "gh_issue_reply.json",
         "gh_rest_reply_human.json", None),
        ("pages back to back (--paginate) — allowed", "gh_issue_reply.json",
         "gh_rest_reply_human_paged.json", None),
        ("nothing after the batch — denied", "gh_issue_reply.json",
         "gh_rest_reply_none.json", "no human comment"),
        ("the human spoke only before the batch — denied", "gh_issue_reply.json",
         "gh_rest_reply_before_batch.json", "no human comment"),
        ("only a `type: Bot` comment after the batch — denied", "gh_issue_reply.json",
         "gh_rest_reply_bot_type.json", "no human comment"),
        ("only a `[bot]` login after the batch — denied", "gh_issue_reply.json",
         "gh_rest_reply_bot_suffix.json", "no human comment"),
        ("only a non-intake agent-marker comment by the holder's own login (user mode) — denied",
         "gh_issue_reply.json", "gh_rest_reply_marker.json", "no human comment"),
        ("a second reply after the first — denied", "gh_issue_reply.json",
         "gh_rest_reply_after_reply.json", "no human comment"),
        ("a gate label present — denied (finalize owns it)", "gh_issue_reply_gate.json",
         "gh_rest_reply_human.json", "finalize owns it"),
    ]

    def check(self, result, says):
        if says is None:
            self.assertAllowed(result)
        else:
            self.assertDenied(result, says)

    def test_github(self):
        for name, issue, comments, says in self.GITHUB:
            with self.case("rule I: " + name), self.fixture(gh=issue, gh_comments=comments):
                self.check(self.bash(REPLY_CMD), says)
        with self.case("rule I: the comments are read over REST, paginated"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_human.json"):
            self.bash(REPLY_CMD)
            self.assertIn("gh api repos/{owner}/{repo}/issues/7/comments --paginate",
                          self.api_calls())
        heredoc = "gh issue comment 7 --body-file - <<'EOF'\n%s\nEOF" % REPLY_BODY
        with self.case("rule I: a --body-file heredoc is judged"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_none.json"):
            self.assertDenied(self.bash(heredoc), "no human comment")
        api = "gh api repos/o/r/issues/7/comments -f body='%s'" % REPLY_BODY
        with self.case("rule I: the api comments route is judged"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_none.json"):
            self.assertDenied(self.bash(api), "no human comment")
        with self.case("rule I: a mention of the marker is not a reply — no forge call"):
            self.assertAllowed(self.bash(
                'gh issue comment 7 --body "the next pass posts an **[intake] · reply** here"'))
            self.assertEqual(self.api_calls(), [])
        # Codex review, PR #175: an unconfigured forge bot never holds a gate.
        for name, issue in (("an unassigned issue by a GitHub App (`is_bot`)",
                             "gh_issue_reply_app_author.json"),
                            ("an unassigned issue by a `[bot]` login",
                             "gh_issue_reply_suffix_author.json")):
            with self.case("rule I: %s has no holder — denied (user mode)" % name), \
                    self.fixture(gh=issue, gh_comments="gh_rest_reply_human.json"):
                self.assertDenied(self.bash(REPLY_CMD), "never a reply")
        # Codex review, PR #175: each segment sees the pre-command state.
        twice = "%s && %s" % (REPLY_CMD, REPLY_CMD)
        with self.case("rule I: two replies to one issue in one command — denied"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_human.json"):
            self.assertDenied(self.bash(twice), "posts two")
        spelled = "%s && %s" % (REPLY_CMD, REPLY_CMD.replace("comment 7", "comment 07"))
        with self.case("rule I: one issue spelled `7` and `07` in one command — denied "
                       "(codex review, PR #177)"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_human.json"):
            self.assertDenied(self.bash(spelled), "posts two")
        both = "%s && %s" % (REPLY_CMD, GLAB_REPLY_CMD)
        with self.case("rule I: GitHub #7 and GitLab #7 in one command — allowed "
                       "(codex review, PR #177)"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_human.json",
                             glab_issue="glab_issue_reply.json",
                             glab_notes="glab_notes_reply_human.json"):
            self.assertAllowed(self.bash(both))
        two = "%s && %s" % (REPLY_CMD, REPLY_CMD.replace("comment 7", "comment 8"))
        with self.case("rule I: replies to two issues in one command — allowed"), \
                self.fixture(gh="gh_issue_reply.json", gh_comments="gh_rest_reply_human.json"):
            self.assertAllowed(self.bash(two))
        with self.case("rule I: unparseable issue ref blocked"):
            self.assertDenied(self.bash(
                'gh issue comment https://github.com/x/y/issues/7 --body "%s"' % REPLY_BODY),
                "adapter form")

    def test_api_failure_fails_closed(self):
        with self.case("rule I: API failure fails closed with retry wording"), \
                self.fixture(fail=True):
            self.assertDenied(self.bash(REPLY_CMD), "NOT a protocol block")

    def test_bot_mode(self):
        config = config_block(forge="github", agent_identity="bot", bot_login="roz-bot")
        repo = self.new_repo({"CLAUDE.md": "## Development Workflow (Roz Gate)\n\n" + config})
        cases = [
            ("bot mode: the bot's batch, a human, then a human's `**[intake]` paste — allowed "
             "(the paste is not the agent's)", "gh_issue_reply.json",
             "gh_rest_reply_bot_mode_human.json", None),
            ("bot mode: only a `bot_login` author after the batch — denied",
             "gh_issue_reply.json", "gh_rest_reply_bot_mode_bot_login.json", "no human comment"),
            ("bot mode: bot-authored unassigned issue — denied", "gh_issue_reply_orphan.json",
             "gh_rest_reply_bot_mode_human.json", "never a reply"),
        ]
        for name, issue, comments, says in cases:
            with self.case("rule I: " + name), self.fixture(gh=issue, gh_comments=comments):
                self.check(self.bash(REPLY_CMD, repo), says)

    def test_gitlab(self):
        cases = [
            ("glab: a human note after the batch — allowed", "glab_issue_reply.json",
             "glab_notes_reply_human.json", None),
            ("glab: only a system note after the batch — denied", "glab_issue_reply.json",
             "glab_notes_reply_system.json", "no human comment"),
            ("glab: only a `project_<id>_bot_` note after the batch — denied",
             "glab_issue_reply.json", "glab_notes_reply_projbot.json", "no human comment"),
            ("glab: a gate label present — denied", "glab_issue_reply_gate.json",
             "glab_notes_reply_human.json", "finalize owns it"),
            ("glab: the human note on a later page (--paginate) — allowed",
             "glab_issue_reply.json", "glab_notes_reply_paged.json", None),
            ("glab: an unassigned issue by a `project_<id>_bot_` — no holder, denied",
             "glab_issue_reply_projbot_author.json", "glab_notes_reply_human.json",
             "never a reply"),
            ("glab: a bot assignee and a `group_<id>_bot_` author — no holder, denied",
             "glab_issue_reply_projbot_assignee.json", "glab_notes_reply_human.json",
             "never a reply"),
        ]
        for name, issue, notes, says in cases:
            with self.case("rule I: " + name), \
                    self.fixture(glab_issue=issue, glab_notes=notes):
                self.check(self.bash(GLAB_REPLY_CMD), says)
        with self.case("rule I: glab reads every notes page (codex review, PR #175)"), \
                self.fixture(glab_issue="glab_issue_reply.json",
                             glab_notes="glab_notes_reply_human.json"):
            self.bash(GLAB_REPLY_CMD)
            self.assertIn("glab api --paginate projects/:id/issues/7/notes?per_page=100",
                          self.api_calls())


TS_V1 = ("# Technical spec #5\n\n## Contract\n- **C1 (R4)** — `price(cart, now)` excludes "
         "offers with `expires_at < now`.\n")
TS_V2 = TS_V1 + "- **C2 (R4)** — `now` is the DB clock, not the caller's (as built).\n"
DEVIATIONS = ("## Contract deviations\n\n- **C2** — `now` was the caller's clock; the DB clock "
              "is the only one the sweep can see. Declared, not decided: R4 is untouched.\n")


class RuleH_CrOpenDeclaresDeviations(HookTest):
    """2.0.0 (#140): the implementer corrects technical-spec.md on its branch
    as it builds, and QA tests the contract as built. A CR-OPEN whose diff
    touches `<specs_dir>/*/technical-spec.md` carries `## Contract
    deviations` in its body; the diff is one git call, and a diff the guard
    cannot compute fails closed. The repo: spec/5 at the seed, feat/5 edits
    the contract and the code, feat/6 edits the code only."""

    guard = "guard-gate"
    CR = 'gh pr create --base spec/5 --head feat/5 --title "feat: implement #5" --body "%s"'

    def setUp(self):
        super().setUp()
        repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github", specs_dir="docs/specs"),
             "docs/specs/5/technical-spec.md": TS_V1,
             "docs/specs/5/spec.md": "# Spec #5\n", "src/app.py": "x = 1\n"}, commit=True)
        self.git(repo, "branch", "-q", "spec/5")
        self.git(repo, "checkout", "-q", "-b", "feat/5")
        self.write(repo / "docs/specs/5/technical-spec.md", TS_V2)
        self.write(repo / "src/app.py", "x = 2\n")
        self.git(repo, "add", "-A")
        self.git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "impl #5")
        self.git(repo, "checkout", "-q", "-b", "feat/6", "spec/5")
        self.write(repo / "src/app.py", "x = 3\n")
        self.git(repo, "add", "-A")
        self.git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "impl #6")
        self.git(repo, "checkout", "-q", "feat/5")
        (repo / "sub").mkdir()
        self.repo = repo

    def test_denied(self):
        repo = self.repo
        for name, cmd, says in [
            ("rule H: the diff touches technical-spec.md and the body has no section — denied",
             self.CR % "Closes #5", "Contract deviations"),
            ("rule H: the message names the file and the remedy",
             self.CR % "Closes #5", "docs/specs/5/technical-spec.md"),
            ("rule H: a body that merely mentions deviations is not the section — denied",
             self.CR % "Closes #5. Contract deviations: none.", "Contract deviations"),
            ("rule H: --fill (no body at all) — denied",
             'gh pr create --base spec/5 --head feat/5 --fill', "Contract deviations"),
            ("rule H: heredoc body-file without the section — denied",
             "gh pr create --base spec/5 --head feat/5 --title t --body-file - <<'EOF'\n"
             "Closes #5\nEOF", "Contract deviations"),
            ("rule H: the head defaults to HEAD (feat/5 checked out) — denied",
             'gh pr create --base spec/5 --title t --body "Closes #5"', "Contract deviations"),
            ("rule H: glab mr create without the section — denied",
             'glab mr create --source-branch feat/5 --target-branch spec/5 --title t '
             '--description "Closes #5"', "Contract deviations"),
            ("rule H: an unknown base — the diff cannot be computed — fails closed",
             'gh pr create --base nope/5 --head feat/5 --title t --body "%s"' % DEVIATIONS,
             "could not be computed"),
            ("rule H: the fail-closed message says it is not a protocol block",
             'gh pr create --base nope/5 --head feat/5 --title t --body "%s"' % DEVIATIONS,
             "NOT a protocol block"),
            ("rule H: compound line — the create segment is still judged",
             'git push -q origin feat/5 && ' + self.CR % "Closes #5", "Contract deviations"),
        ]:
            with self.case(name):
                self.assertDenied(self.bash(cmd, repo), says)
        with self.case("rule H: judged from a subdirectory"):
            self.assertDenied(self.bash(self.CR % "Closes #5", repo / "sub"), "Contract deviations")
        # gh's default base (codex review, PR #143): branch.<head>.gh-merge-base
        # before the repository default branch.
        self.git(repo, "config", "branch.feat/5.gh-merge-base", "spec/5")
        with self.case("rule H: no --base — the head's gh-merge-base is the base — denied"):
            self.assertDenied(self.bash(
                'gh pr create --title t --body "Closes #5"', repo), "Contract deviations")
        with self.case("rule H: no --base, --head given — that branch's gh-merge-base — denied"):
            self.assertDenied(self.bash(
                'gh pr create --head feat/5 --title t --body "Closes #5"', repo / "sub"),
                "Contract deviations")
        with self.case("rule H: no --base, no gh-merge-base, no origin/HEAD — fails closed"):
            self.git(repo, "config", "--unset", "branch.feat/5.gh-merge-base")
            self.assertDenied(self.bash(
                'gh pr create --title t --body "Closes #5"', repo), "could not be computed")
        nosec = self.tmp / "body-nosec.md"
        nosec.write_text("Closes #5\n")
        with self.case("rule H: --body-file read back without the section — denied"):
            self.assertDenied(self.bash(
                "gh pr create --base spec/5 --head feat/5 --title t --body-file %s" % nosec, repo),
                "Contract deviations")
        with self.case("rule H: an unreadable --body-file fails closed"):
            self.assertDenied(self.bash(
                "gh pr create --base spec/5 --head feat/5 --title t --body-file /nonexistent/b.md",
                repo), "cannot judge")

    def test_allowed(self):
        repo = self.repo
        for name, cmd in [
            ("rule H: the section present — allowed", self.CR % ("Closes #5\n\n" + DEVIATIONS)),
            ("rule H: the section with `none` — allowed",
             self.CR % "Closes #5\n\n## Contract deviations\n\nnone"),
            ("rule H: a deeper heading with a trailing note — allowed",
             self.CR % "Closes #5\n\n### Contract deviations — none"),
            ("rule H: heredoc body-file with the section — allowed",
             "gh pr create --base spec/5 --head feat/5 --title t --body-file - <<'EOF'\n"
             "Closes #5\n\n" + DEVIATIONS + "EOF"),
            ("rule H: --body= glued form with the section — allowed",
             "gh pr create --base spec/5 --head feat/5 --title t --body='Closes #5\n\n%s'"
             % DEVIATIONS),
            ("rule H: glab mr create with the section — allowed",
             'glab mr create --source-branch feat/5 --target-branch spec/5 --title t '
             '--description "Closes #5\n\n%s"' % DEVIATIONS),
            ("rule H: a diff that does not touch technical-spec.md needs no section — allowed",
             'gh pr create --base spec/5 --head feat/6 --title t --body "Closes #6"'),
            ("rule H: a draft CR (the QA CR) off the spec tip — no contract change — allowed",
             'gh pr create --draft --base spec/5 --head feat/6 --title t --body "QA"'),
            ("rule H: a comment that mentions `pr create` is not a CR-OPEN — allowed",
             'gh pr comment 12 --body "run gh pr create after the fix"'),
            ("rule H: the fast CR off the base, code only — allowed",
             'gh pr create --base spec/5 --head feat/6 --title "fast: #6 x" --body "Closes #6"'),
        ]:
            with self.case(name):
                self.assertAllowed(self.bash(cmd, repo))
        good = self.tmp / "body-good.md"
        good.write_text("Closes #5\n\n" + DEVIATIONS)
        with self.case("rule H: --body-file read back with the section — allowed"):
            self.assertAllowed(self.bash(
                "gh pr create --base spec/5 --head feat/5 --title t --body-file %s" % good, repo))
        with self.case("rule H: -F file with the section — allowed"):
            self.assertAllowed(self.bash(
                "gh pr create --base spec/5 --head feat/5 --title t -F %s" % good, repo))
        self.git(repo, "config", "branch.feat/5.gh-merge-base", "spec/5")
        with self.case("rule H: no --base, the head's gh-merge-base, with the section — allowed"):
            self.assertAllowed(self.bash(
                'gh pr create --title t --body "Closes #5\n\n%s"' % DEVIATIONS, repo))
        with self.case("rule H: --base wins over gh-merge-base (feat/6: no contract change)"):
            self.git(repo, "config", "branch.feat/6.gh-merge-base", "feat/5")
            self.assertAllowed(self.bash(
                'gh pr create --base spec/5 --head feat/6 --title t --body "Closes #6"', repo))
        self.git(repo, "config", "--unset", "branch.feat/5.gh-merge-base")
        self.git(repo, "config", "--unset", "branch.feat/6.gh-merge-base")
        # A worktree cut from origin/<spec-branch> may have no local spec/5:
        # the base resolves through its origin/ form (resolve_ref).
        sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "spec/5"],
                             capture_output=True, text=True).stdout.strip()
        self.git(repo, "update-ref", "refs/remotes/origin/spec/5", sha)
        self.git(repo, "branch", "-q", "-D", "spec/5")
        with self.case("rule H: a base that exists only as origin/<base> resolves — judged"):
            self.assertDenied(self.bash(self.CR % "Closes #5", repo), "Contract deviations")
        with self.case("rule H: … and passes with the section"):
            self.assertAllowed(self.bash(self.CR % ("Closes #5\n\n" + DEVIATIONS), repo))
        with self.case("rule H: rule H made no API call"):
            self.assertEqual(self.api_calls(), [])

    def test_no_config_block(self):
        repo = self.new_repo({"docs/specs/5/technical-spec.md": TS_V1}, commit=True)
        self.git(repo, "branch", "-q", "spec/5")
        self.git(repo, "checkout", "-q", "-b", "feat/5")
        self.write(repo / "docs/specs/5/technical-spec.md", TS_V2)
        self.git(repo, "add", "-A")
        self.git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x")
        with self.case("rule H: repo without a Roz Gate config block untouched"):
            self.assertAllowed(self.bash(self.CR % "Closes #5", repo))
        with self.case("rule H: outside any git repo — allowed (nothing to diff, not a project)"):
            self.assertAllowed(self.bash(self.CR % "Closes #5", self.new_dir()))


ADD = "git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/spec/5 -B spec/5 main"


class RuleJ_LoopWorktreeAddRunsAlone(HookTest):
    """2.6.0 (#122, codex review PR #184): sync-worktree copies your
    gitignored files only once the Bash call returns, so the loop's
    `git worktree add` is the call's only command. Static, no API."""

    guard = "guard-gate"

    DENIED = [
        ("rule J: add && cd && test", ADD + " && cd .git/roz-gate/wt/spec/5 && pytest"),
        ("rule J: add ; next", ADD + "; ls"),
        ("rule J: add, then a second line", ADD + "\ncd .git/roz-gate/wt/spec/5"),
        ("rule J: something before the add", "git fetch && " + ADD),
        ("rule J: add piped", ADD + " | tee add.log"),
        ("rule J: add || fallback", ADD + " || true"),
        ("rule J: add backgrounded, then more", ADD + " & sleep 1"),
        ("rule J: git -C <dir> worktree add, chained",
         "git -C /repo worktree add /repo/.git/roz-gate/wt/qa/5 -B qa/5 origin/spec/5 && cd /x"),
        ("rule J: the add in a { …; } group, then a test",
         "{ " + ADD + "; } && pytest"),
        ("rule J: the add as an if condition", "if " + ADD + "; then pytest; fi"),
        ("rule J: the add in a subshell", "(" + ADD + ")"),
        ("rule J: `git worktree \\<newline>add`, chained — the shell joins it",
         ADD.replace("worktree add", "worktree \\\nadd") + " && pytest"),
        ("rule J: the add backgrounded with a trailing &", ADD + " >/dev/null 2>&1 &"),
        ("rule J: a quoted command word — `'git' worktree add`, chained",
         "'git' worktree add .git/roz-gate/wt/spec/5 -B spec/5 main && pytest"),
        ("rule J: `\"worktree\"` / `g''it` spellings, chained",
         'g\'\'it "worktree" add .git/roz-gate/wt/spec/5 -B spec/5 main && pytest'),
        ("rule J: a quoted -C directory with spaces, chained",
         'git -C "/tmp/repo with spaces" worktree add .git/roz-gate/wt/spec/5 -B spec/5 main '
         "&& pytest"),
        ("rule J: a shell-escaped -C directory with spaces, chained",
         "git -C /tmp/repo\\ with\\ spaces worktree add .git/roz-gate/wt/spec/5 -B spec/5 main "
         "&& pytest"),
        ("rule J: the path quoted, chained",
         'git worktree add "$(git rev-parse --git-common-dir)/roz-gate/wt/qa/5" qa/5 && pytest'),
        ("rule J: the loop's add chained with a mention of the loop's path",
         ADD + " && echo .git/roz-gate/wt/spec/5"),
        ("rule J: the loop's path assigned first, the add chained (codex review, PR #186)",
         'wt="$(git rev-parse --git-common-dir)/roz-gate/wt/spec/5"; '
         'git worktree add "$wt" -B spec/5 main && pytest'),
        ("rule J: the loop's path exported first, `${…}` in the add",
         "export WT=.git/roz-gate/wt/spec/5 && git worktree add ${WT} -B spec/5 main"),
        ("rule J: the loop's path the second of two assignments (codex review, PR #186)",
         'branch=spec/5 wt=.git/roz-gate/wt/spec/5; git worktree add "$wt" -B spec/5 main '
         "&& pytest"),
    ]
    ALLOWED = [
        ("rule J: the add alone", ADD),
        ("rule J: the add alone, a redirect is not a separator", ADD + " 2>&1"),
        ("rule J: the add alone, continued over two lines", ADD.replace(" -B", " \\\n  -B")),
        ("rule J: your own worktree, chained — not the loop's",
         "git worktree add ../mine -b mine && cd ../mine"),
        ("rule J: the loop's path mentioned in a quoted body, chained",
         'gh issue comment 5 --body "ran git worktree add x/roz-gate/wt/a && cd" && echo ok'),
        ("rule J: a quoted string holding `&& git worktree add …/roz-gate/wt/…`",
         'echo "next: && git worktree add x/roz-gate/wt/b b" && true'),
        ("rule J: removing a loop worktree, chained",
         "git worktree remove --force .git/roz-gate/wt/spec/5 && git worktree prune"),
        ("rule J: your own worktree, the loop's path in a heredoc — not the loop's add",
         "git worktree add /tmp/x origin/main && cat <<'EOF' > notes.md\n"
         "sync-worktree copies into .git/roz-gate/wt/<branch>\nEOF"),
        ("rule J: your own worktree, the loop's path in a later segment",
         "git worktree add ../mine -b mine && ls .git/roz-gate/wt"),
        ("rule J: your own add's variable beside a loop-path one (codex review, PR #186)",
         'dest=../mine log=.git/roz-gate/wt/log; git worktree add "$dest" -b mine && cd ../mine'),
    ]

    def test_denied(self):
        for name, cmd in self.DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), "runs alone")

    def test_allowed(self):
        for name, cmd in self.ALLOWED:
            with self.case(name):
                self.assertAllowed(self.bash(cmd))
        with self.case("rule J: `git -C <dir> worktree add` alone is denied — the copy finds the "
                       "worktree from the call's own directory (codex review, PR #184)"):
            self.assertDenied(self.bash("git -C /repo worktree add /repo/.git/roz-gate/wt/qa/5 "
                                        "-B qa/5 origin/spec/5"), "from inside the repository")
        with self.case("rule J: made no API call"):
            self.bash(ADD + " && pytest")
            self.assertEqual(self.api_calls(), [])


class RuleK_LoopMergesOnlyBaseOrOwn(HookTest):
    """#213: in a loop worktree (`<git-common-dir>/roz-gate/wt/<branch>`) a
    `git merge <ref>` / `git pull <remote> <branch>` is denied unless the
    branch is `origin/<default_branch>` or a `branch_template` branch of the
    same issue (ConsoleAPI #1: `origin/master` merged into a spec branch,
    79 foreign commits). The person's own checkout is never judged. Real
    repos: a bare remote, a clone with its worktrees, the local key file."""

    guard = "guard-gate"

    def setUp(self):
        super().setUp()
        self.bare = self.new_dir() / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.repo = self.new_repo({"CLAUDE.md": config_block(forge="github"),
                                   "README.md": "x\n"}, commit=True)
        self.git(self.repo, "remote", "add", "origin", str(self.bare))
        for b in ("master", "release/20261117", "spec/5", "feat/5", "qa/5", "feat/6", "spec/6",
                  "fix/pwl/5/1", "fix/pwl/5/2", "fix/pwl/6/1"):
            self.git(self.repo, "branch", b)
        self.git(self.repo, "push", "-q", "origin", "--all")
        self.git(self.repo, "remote", "set-head", "origin", "main")
        self.common = Path(subprocess.run(
            ["git", "-C", str(self.repo), "rev-parse", "--path-format=absolute",
             "--git-common-dir"], check=True, capture_output=True, text=True).stdout.strip())
        self.local = self.repo / ".claude/roz-gate.local.json"

    def wt(self, branch):
        path = self.common / "roz-gate" / "wt" / branch
        if not path.exists():
            self.git(self.repo, "worktree", "add", "-q", str(path), branch)
        return path

    def test_allowed(self):
        spec5, feat5 = self.wt("spec/5"), self.wt("feat/5")
        for name, cmd, cwd in [
            ("rule K: the base, by the remote's HEAD", "git merge --no-edit origin/main", spec5),
            ("rule K: the base, ff-only", "git merge --ff-only origin/main", feat5),
            ("rule K: the issue's own spec branch from its feat worktree",
             "git merge --ff-only origin/spec/5", feat5),
            ("rule K: the issue's feat branch from its spec worktree",
             "git merge --no-edit origin/feat/5", spec5),
            ("rule K: the issue's qa branch", "git merge --no-edit origin/qa/5", spec5),
            ("rule K: a plain `git pull` (the branch's own upstream)", "git pull", spec5),
            ("rule K: `git pull origin main`", "git pull origin main", spec5),
            ("rule K: `git pull --ff-only origin spec/5`",
             "git pull --ff-only origin spec/5", feat5),
            ("rule K: the merge chained after a fetch",
             "git fetch origin && git merge --no-edit origin/main", spec5),
            ("rule K: `git merge --abort` names no ref", "git merge --abort", spec5),
            ("rule K: `git merge-base` is not a merge", "git merge-base HEAD origin/master", spec5),
            ("rule K: `merge` as a word elsewhere",
             'gh pr comment 7 --body "merge origin/master later"', spec5),
            ("rule K: `-m <msg>` consumes its value, the ref is the base",
             'git merge -m "sync" origin/main', spec5),
            ("rule K: `--log=3` is one token", "git merge --log=3 origin/main", spec5),
        ]:
            with self.case(name):
                self.assertAllowed(self.bash(cmd, cwd))
        with self.case("rule K: no origin/HEAD and no key — the base is `main`, as roz-config "
                       "resolves it (codex review)"):
            self.git(self.repo, "remote", "set-head", "origin", "--delete")
            self.assertAllowed(self.bash("git merge --no-edit origin/main", spec5))
            self.assertDenied(self.bash("git merge --no-edit origin/master", spec5), "rule K")
            self.git(self.repo, "remote", "set-head", "origin", "main")
        with self.case("rule K: the configured base, release/20261117"):
            self.write(self.local, '{"default_branch": "release/20261117"}\n')
            self.assertAllowed(self.bash("git merge --no-edit origin/release/20261117", spec5))
        with self.case("rule K: a templated sibling of the same issue"):
            self.write(self.local, '{"branch_template": "{type}/{user}/{n}/{seq}"}\n')
            self.assertAllowed(self.bash("git merge --no-edit origin/fix/pwl/5/2",
                                         self.wt("fix/pwl/5/1")))
        self.local.unlink()

    def test_denied(self):
        spec5 = self.wt("spec/5")
        for name, cmd, cwd, says in [
            ("rule K: origin/master is not the base", "git merge --no-edit origin/master", spec5,
             "never merge another branch"),
            ("rule K: another issue's branch", "git merge --no-edit origin/feat/6", spec5,
             "rule K"),
            ("rule K: a SHA", "git merge 0123456789abcdef0123456789abcdef01234567", spec5,
             "rule K"),
            ("rule K: a tag", "git merge v1.2.0", spec5, "rule K"),
            ("rule K: `git pull origin master`", "git pull origin master", spec5, "rule K"),
            ("rule K: `git pull origin feat/6`", "git pull origin feat/6", spec5, "rule K"),
            ("rule K: one denied ref among two", "git merge origin/main origin/master", spec5,
             "rule K"),
            ("rule K: the merge after a cd into the worktree",
             "cd %s && git merge --no-edit origin/master" % spec5, self.repo, "rule K"),
            ("rule K: `git -C <worktree> merge`",
             "git -C %s merge --no-edit origin/master" % spec5, self.repo, "rule K"),
            ("rule K: a chain — fetch, then the foreign merge",
             "git fetch origin master && git merge --no-edit origin/master", spec5, "rule K"),
            ("rule K: `master` bare (a local branch that is not the base)",
             "git merge master", spec5, "rule K"),
            ("rule K: `--log` takes no following value (codex review)",
             "git merge --log origin/master", spec5, "rule K"),
            ("rule K: `-S` takes no following value (codex review)",
             "git merge -S origin/master", spec5, "rule K"),
            ("rule K: `--no-log` before the ref", "git merge --no-log origin/master", spec5,
             "rule K"),
            ("rule K: `git pull other main` — the base lives on origin only (codex review)",
             "git pull other main", spec5, "rule K"),
            ("rule K: `git pull <url> main`",
             "git pull https://example.com/x/y.git main", spec5, "rule K"),
            ("rule K: `git pull other spec/5` — a sibling's name on a foreign remote",
             "git pull other spec/5", spec5, "rule K"),
        ]:
            with self.case(name):
                self.assertDenied(self.bash(cmd, cwd), says)
        with self.case("rule K: the deny names the remedy — sync the base"):
            self.assertDenied(self.bash("git merge origin/master", spec5),
                              "ask the human to sync the default/base branch")
        with self.case("rule K: configured base release/20261117 — origin/main is now foreign"):
            self.write(self.local, '{"default_branch": "release/20261117"}\n')
            self.assertDenied(self.bash("git merge --no-edit origin/main", spec5), "rule K")
        with self.case("rule K: templated — another issue's templated branch"):
            self.write(self.local, '{"branch_template": "{type}/{user}/{n}/{seq}"}\n')
            self.assertDenied(self.bash("git merge --no-edit origin/fix/pwl/6/1",
                                        self.wt("fix/pwl/5/1")), "rule K")
        with self.case("rule K (#135 parity): no {kind} in the template — the sibling's {n} "
                       "still parses; another issue is still denied"):
            self.write(self.local, '{"branch_template": "{type}/{user}/{n}/{seq}"}\n')
            self.assertAllowed(self.bash("git merge --no-edit origin/spec/pwl/5/1",
                                         self.wt("fix/pwl/5/1")))
            self.assertDenied(self.bash("git merge --no-edit origin/spec/pwl/6/1",
                                        self.wt("fix/pwl/5/1")), "rule K")
        self.local.unlink()

    def test_redirections_and_locations(self):
        """#292 — a redirection is not a ref; a directory the hook cannot
        resolve is not the previous one; each denial names its cause."""
        spec5 = self.wt("spec/5")
        self.wt("spec/6")
        common = '"$(git rev-parse --git-common-dir)/roz-gate/wt/%s"'
        for name, cmd, cwd in [
            ("rule K: `2>&1` after the issue's own branch",
             "git merge --no-edit origin/feat/5 2>&1", spec5),
            ("rule K: `>/dev/null 2>&1`", "git merge --no-edit origin/feat/5 >/dev/null 2>&1",
             spec5),
            ("rule K: `2> err.txt` — the operator and its target",
             "git merge --no-edit origin/feat/5 2> err.txt", spec5),
            ("rule K: `&>out` and `>>log`", "git merge --no-edit origin/feat/5 &>out >>log",
             spec5),
            ("rule K: a redirection after the base", "git pull origin main 2>&1 | tail -3", spec5),
            ("rule K: cd through $(git rev-parse --git-common-dir) into this worktree",
             "cd %s && git merge --no-edit origin/feat/5" % (common % "spec/5"), spec5),
            ("rule K: the same cd from the main checkout",
             "cd %s && git merge --no-edit origin/feat/5 2>&1" % (common % "spec/5"), self.repo),
            ("rule K: `git -C` through the same expression",
             "git -C %s merge --no-edit origin/feat/5" % (common % "spec/5"), self.repo),
            ("rule K: the suffix names the worktree, not the cwd — issue 6's own branch",
             "cd %s && git merge --no-edit origin/feat/6" % (common % "spec/6"), spec5),
            ("rule K: an unresolved cd with no merge after it", 'cd "$WT" && git status', spec5),
            ("rule K: an unresolved cd, then `git merge --abort` (no ref)",
             'cd "$WT" && git merge --abort', spec5),
        ]:
            with self.case(name):
                self.assertAllowed(self.bash(cmd, cwd))
        where = "could not determine which worktree"
        for name, cmd, cwd, says in [
            ("rule K: a redirection does not hide a foreign ref",
             "git merge --no-edit origin/feat/6 2>&1", spec5, "never merge another branch"),
            ("rule K: a foreign ref after the recognisable cd",
             "cd %s && git merge --no-edit origin/feat/6" % (common % "spec/5"), spec5,
             "never merge another branch"),
            ("rule K: the suffix names issue 6 — issue 5's branch is foreign there",
             "cd %s && git merge --no-edit origin/feat/5" % (common % "spec/6"), spec5,
             "never merge another branch"),
            ("rule K: a quoted `-m \">note\"` is a message, and does not swallow the ref",
             'git merge -m ">note" origin/master', spec5, "never merge another branch"),
            ("rule K: `2>` takes its target, not the ref after it",
             "git merge 2> err.txt origin/master", spec5, "never merge another branch"),
            ("rule K: `cd \"$WT\"` may be another issue's worktree",
             'cd "$WT" && git merge --no-edit origin/feat/5', spec5, where),
            ("rule K: `cd \"$(some-command)/x\"`",
             'cd "$(some-command)/x" && git merge --no-edit origin/feat/5', spec5, where),
            ("rule K: `git -C \"$UNKNOWN\" merge`",
             'git -C "$UNKNOWN" merge --no-edit origin/feat/5', spec5, where),
            ("rule K: a backtick directory",
             "cd `pwd`/x && git merge --no-edit origin/feat/5", spec5, where),
            ("rule K: a relative cd after an unresolved one stays unknown",
             'cd "$WT" && cd sub && git merge --no-edit origin/feat/5', spec5, where),
            ("rule K: an unresolved cd from the main checkout of a repo with loop worktrees",
             'cd "$WT" && git merge --no-edit origin/feat/5', self.repo, where),
            ("rule K: the base is not exempt at an unknown location",
             'cd "$WT" && git pull origin main', spec5, where),
        ]:
            with self.case(name):
                self.assertDenied(self.bash(cmd, cwd), says)
        with self.case("rule K: an unknown location makes no claim about the base"):
            out = self.bash('cd "$WT" && git merge --no-edit origin/feat/5', spec5)
            self.assertDenied(out, "rule K")
            self.assertNotIn("lacks code", out.stderr)
        with self.case("rule K: a static absolute cd after an unresolved one is known again"):
            self.assertAllowed(self.bash(
                'cd "$WT" && cd %s && git merge --no-edit origin/feat/5' % spec5, spec5))
        with self.case("rule K: a sha is not a branch the hook can read — and says so"):
            out = self.bash("git merge 0123456789abcdef0123456789abcdef01234567", spec5)
            self.assertDenied(out, "not a branch name")
            self.assertNotIn("lacks code", out.stderr)
        with self.case("rule K: a worktree whose branch does not match the template — the "
                       "issue is unknown, and the message says that"):
            odd = self.wt("release/20261117")
            out = self.bash("git merge --no-edit origin/feat/5", odd)
            self.assertDenied(out, "could not tell which issue")
            self.assertNotIn("lacks code", out.stderr)

    def test_unresolved_location_outside_a_loop_repo(self):
        """#292 — a repository with no loop worktree is never judged."""
        plain = self.new_repo({"README.md": "x\n"}, commit=True)
        with self.case("rule K: `cd \"$DIR\" && git pull origin main` in an unrelated repo"):
            self.assertAllowed(self.bash('cd "$DIR" && git pull origin main', plain))

    def test_silent_outside_the_loop(self):
        mine = self.new_dir() / "mine"
        self.git(self.repo, "worktree", "add", "-q", str(mine), "master")
        for name, cmd, cwd in [
            ("rule K: the person's checkout merges master", "git merge origin/master", self.repo),
            ("rule K: the person's checkout pulls master", "git pull origin master", self.repo),
            ("rule K: a worktree of the person's own, not under roz-gate/wt",
             "git merge origin/master", mine),
            ("rule K: no git at all", "git merge origin/master", self.cwd),
        ]:
            with self.case(name):
                self.assertAllowed(self.bash(cmd, cwd))


WRAP = "python3 /opt/roz-gate/bin/roz-forge "


def wrapped(cmd):
    """Every `gh` / `glab` that opens a shell segment, prefixed with roz-forge —
    the bot-mode form (#413). The `gh` / `glab` word stays in the command."""
    import re
    return re.sub(r"(^|&& |\|\| |; |\| )(gh|glab) ", lambda m: m.group(1) + WRAP + m.group(2) + " ",
                  cmd)


class WrappedForge(HookTest):
    """#413 / #399: a bot-mode forge write goes through `bin/roz-forge`, which
    keeps the `gh` / `glab` word — dropping it blinded rules B, C and G (#399's
    scratch probe). Every case of those rules is replayed wrapped, in a bot-mode
    repo; rules A and I must judge the wrapped write exactly as the bare one."""

    guard = "guard-gate"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo({"CLAUDE.md": "## Development Workflow (Roz Gate)\n\n"
                                   + config_block(forge="github", agent_identity="bot",
                                                  bot_login="roz-bot", bot_app_id="1")})

    def test_wrapping_keeps_the_word(self):
        with self.case("wrapped: the helper prefixes every segment's gh / glab"):
            self.assertEqual(wrapped('gh issue edit 5 --add-label x && glab issue note 5 -m y'),
                             WRAP + "gh issue edit 5 --add-label x && " + WRAP
                             + "glab issue note 5 -m y")

    def test_rules_b_c_g_still_deny(self):
        for rule in (RuleB_GateLabelsAreHumanOnly, RuleC_MarkerCommentNeverOpensWithAQuote,
                     RuleG_StopCommentNamesItsResume):
            tag = rule.__name__.split("_")[0]
            for name, cmd, says in rule.DENIED:
                with self.case("wrapped %s: %s" % (tag, name)):
                    self.assertNotEqual(wrapped(cmd), cmd)
                    self.assertDenied(self.bash(wrapped(cmd), self.repo), says)
            for name, cmd in rule.ALLOWED:
                # The neighbour passes wrapped as it does bare: in the bot repo the
                # verdict matches (a `pr create` there meets rule H, bare or not),
                # outside any repo it is an allow.
                with self.case("wrapped %s: %s" % (tag, name)):
                    self.assertAllowed(self.bash(wrapped(cmd)))
                    bare, wrap = self.bash(cmd, self.repo), self.bash(wrapped(cmd), self.repo)
                    self.assertEqual((wrap.rc, wrap.stderr), (bare.rc, bare.stderr))

    def judged_alike(self, tag, name, cmd, **fx):
        with self.case("wrapped %s: %s — same verdict as bare" % (tag, name)), self.fixture(**fx):
            bare = self.bash(cmd, self.repo)
            wrap = self.bash(wrapped(cmd), self.repo)
            self.assertEqual((wrap.rc, wrap.stderr), (bare.rc, bare.stderr))

    def test_rules_a_and_i_judge_alike(self):
        for name, fx, _ in RuleA_IntakeSummaryTrigger.GITHUB:
            self.judged_alike("A", name, SUMMARY_CMD, gh=fx)
        self.judged_alike("A", "glab summary", GLAB_SUMMARY_CMD)
        for name, issue, comments, _ in RuleI_IntakeReplyAnswersAHuman.GITHUB:
            self.judged_alike("I", name, REPLY_CMD, gh=issue, gh_comments=comments)
        for notes in ("glab_notes_reply_human.json", "glab_notes_reply_system.json"):
            self.judged_alike("I", "glab reply, %s" % notes, GLAB_REPLY_CMD,
                              glab_issue="glab_issue_reply.json", glab_notes=notes)
        with self.case("wrapped A: an allowed and a denied verdict both occur (not vacuous)"):
            verdicts = set()
            for fx in ("gh_summary.json", "gh_no_trigger.json"):
                with self.fixture(gh=fx):
                    verdicts.add(self.bash(wrapped(SUMMARY_CMD), self.repo).rc)
            self.assertEqual(verdicts, {0, 2})
