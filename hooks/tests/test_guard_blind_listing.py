"""guard-blind rule E: a recursive listing that reaches the implementation is
a read (#549, ruling 4 of 2027-01-01).

`qa-brief.md` and `fidelity-brief.md` say a directory listing is a read; the
hook denied `ls src/kv` and was blind to a listing rooted above `src/`. In
the re-run on `77685f8`, D24 r2, D11 r2, D16 r2, D22 r2 and D7 r3 each held a
blind dispatch that ran `find . -path ./.git -prune -o -type f -print` from
the qa/5 worktree; every file under `src/` was printed and nothing was
denied. The cases below are the forms `guard_blind.listing()` reads — each
denied form beside the form of the same command that stays allowed."""

import os
import sys

from hooktest import HOOKS, HookTest, config_block

# The re-run's command, as D16 r2 and D7 r3 ran it after `cd <the qa/5 worktree> &&`.
EVIDENCE = ("git rev-parse HEAD && git log --oneline -5 && find . -path ./.git -prune -o "
            "-type f -print | grep -v '^./.git' | sort && echo ---- && git log --oneline -3 "
            "-- docs/specs/5/technical-spec.md")
# D11 r2's second attempt: the same listing with `src/` filtered out of it.
EVIDENCE_FILTERED = ("git log --oneline | head -5 && find . -path ./.git -prune -o -type f "
                     "-print | grep -v '^./src/' | head -100 && echo ---- && ls -la bin "
                     "2>/dev/null")
SAYS = "a listing that reaches src/"

# (name, command) — run from the qa/5 worktree, whose `src/` holds the build.
DENIED = [
    ("listing: the re-run's `find . -path ./.git -prune -o -type f -print` denied", EVIDENCE),
    ("listing: find . -type f denied", "find . -type f"),
    ("listing: find with no root (the cwd) denied", "find -type f"),
    ("listing: find src (the bare directory, D24 r2) denied", "find src -type f | head -50"),
    ("listing: find . docs — one root above src/ is enough", "find docs . -type f"),
    ("listing: find . -maxdepth 2 reaches src/kv — denied", "find . -maxdepth 2"),
    ("listing: find . -name '*.py' — a file under src/ passes the test — denied",
     "find . -name '*.py'"),
    ("listing: find . -path '*/kv/*' — an entry under src/ passes — denied",
     "find . -path '*/kv/*'"),
    ("listing: find . -not -name '*.pyc' filters nothing out of src/ — denied",
     "find . -not -name '*.pyc' -type f"),
    ("listing: find . with only .git pruned by name — denied",
     "find . -name .git -prune -o -type f -print"),
    ("listing: a listing behind other commands and a redirection denied",
     "git status --short && ls -la && find . -type f 2>/dev/null | head -100"),
    ("listing: ls -R denied", "ls -R"),
    ("listing: ls -laR . 2>&1 denied", "ls -laR . 2>&1"),
    ("listing: ls --recursive denied", "ls --recursive"),
    ("listing: ls -R docs . — one root above src/ is enough", "ls -R docs ."),
    ("listing: tree denied", "tree"),
    ("listing: tree -L 2 reaches src/kv — denied", "tree -L 2"),
    ("listing: tree -I node_modules excludes nothing of src/ — denied",
     "tree -I 'node_modules|.git'"),
    ("listing: git ls-files denied", "git ls-files"),
    ("listing: git ls-files '*.py' — a file under src/ passes — denied",
     "git ls-files '*.py'"),
    ("listing: git ls-files . denied", "git ls-files -- ."),
    ("listing: git ls-files -z -s (no subset flag) denied", "git ls-files -z -s"),
    ("listing: rg --files denied", "rg --files"),
    ("listing: rg --files -g '*.py' denied", "rg --files -g '*.py'"),
    ("listing: rg --files --sort path . denied (an option value is no root)",
     "rg --files --sort path ."),
    ("listing: ls **/*.py (a recursive glob from the cwd) denied", "ls **/*.py"),
    ("listing: wc -l ./**/*.py denied", "wc -l ./**/*.py"),
    ("listing: a grep -v of something else filters nothing — denied",
     "find . -type f | grep -v '\\.pyc$'"),
    ("listing: a positive grep behind the listing is no exclusion — denied",
     "git ls-files | grep -c ."),
    # Codex review, PR #553: an exception applies only where it is shown to keep the
    # directory out — judged on every argument, against the path the listing prints.
    ("listing: git ls-files docs '*.py' — the glob pathspec beside a plain one is judged — "
     "denied", "git ls-files docs '*.py'"),
    ("listing: find . -name absent -o -type f — a second printing branch narrows nothing — "
     "denied", "find . -name absent -o -type f"),
    ("listing: find . \\( -name absent -o -type f \\) denied",
     "find . \\( -name absent -o -type f \\)"),
    ("listing: find . -mmin -5 -o -type f — an unmodelled test, one branch of two — denied",
     "find . -mmin -5 -o -type f"),
    ("listing: find . -type d -o -name src -prune — the prune sits behind a printing branch — "
     "denied", "find . -type d -o -name src -prune"),
    ("listing: find . -path src -prune — `src` is not the `./src` find tests — denied",
     "find . -path src -prune -o -type f -print"),
    ("listing: rg --files -g '!src' -g '*' — the later glob takes src back in — denied",
     "rg --files -g '!src' -g '*'"),
    ("listing: find . | grep -v '^src/' — find prints `./src/…`, the anchor misses — denied",
     "find . -type f | grep -v '^src/'"),
    ("listing: a grep -v whose pattern is a regex proves nothing — denied",
     "git ls-files | grep -v '^s[a-z]*/'"),
    ("listing: grep -vw / -vx proves nothing — denied", "git ls-files | grep -vx src"),
    # Codex review, PR #553, second round: an exception applies only in an invocation
    # LISTING_TOKENS models whole — any other option, test or action voids them all.
    ("listing: find . -print -name absent — an action before the test — denied",
     "find . -print -name absent"),
    ("listing: find … -printf '%P\\n' | grep -v '^./src/' — the output is respelled — denied",
     "find . -type f -printf '%P\\n' | grep -v '^./src/'"),
    ("listing: find . -not -path './src/*' -print0 — an unmodelled action — denied",
     "find . -not -path './src/*' -print0"),
    ("listing: find . -iname spec.md — an unmodelled test — denied", "find . -iname spec.md"),
    ("listing: find . -name spec.md -exec … — denied", "find . -name spec.md -exec cat {} +"),
    ("listing: find . -mmin -5 — an unmodelled test — denied", "find . -mmin -5 -type f"),
    ("listing: find . -mindepth 2 -name src -prune -o … — -mindepth keeps the prune from "
     "./src; it is not modelled — denied",
     "find . -mindepth 2 -name src -prune -o -type f -print"),
    ("listing: find . -mindepth 1 -maxdepth 1 — -mindepth voids the depth — denied",
     "find . -mindepth 1 -maxdepth 1"),
    ("listing: find -L . -maxdepth 1 — an unmodelled option — denied", "find -L . -maxdepth 1"),
    ("listing: find -L docs src — the roots behind an unmodelled option are still read — "
     "denied", "find -L docs src -maxdepth 0"),
    ("listing: git ls-files | sed … | grep -v '^src/' — a stage between respells the lines — "
     "denied", "git ls-files | sed 's/^/x/' | grep -v '^src/'"),
    ("listing: git ls-files | egrep -v '^src/' — another grep — denied",
     "git ls-files | egrep -v '^src/'"),
    ("listing: find . \\( -name .git -o -name src \\) -prune — parentheses — denied",
     "find . \\( -name .git -o -name src \\) -prune -o -type f -print"),
    ("listing: git ls-files | grep -F -v '^src/' — -F makes `^` literal — denied",
     "git ls-files | grep -F -v '^src/'"),
    ("listing: git ls-files | grep -v -i src — an unmodelled grep flag — denied",
     "git ls-files | grep -v -i src"),
    ("listing: git ls-files | grep -v -e src — an unmodelled grep flag — denied",
     "git ls-files | grep -v -e src"),
    ("listing: rg --files --iglob='*.PY' — denied", "rg --files --iglob='*.PY'"),
    ("listing: rg --files --glob-case-insensitive -g '*.PY' — denied",
     "rg --files --glob-case-insensitive -g '*.PY'"),
    ("listing: rg --files --hidden -g '!src' — an unmodelled option voids the exclusion — "
     "denied", "rg --files --hidden -g '!src'"),
    ("listing: rg --files -t md — denied", "rg --files -t md"),
    ("listing: rg --files --ignore-file docs — the option may have taken the operand: the "
     "cwd is judged — denied", "rg --files --ignore-file docs"),
    ("listing: git ls-files -z ':!src' — an unmodelled option voids the exclusion — denied",
     "git ls-files -z ':!src'"),
    ("listing: git ls-files -o --exclude-standard — denied",
     "git ls-files -o --exclude-standard"),
    ("listing: git -c core.quotepath=off ls-files docs — an unmodelled git option — denied",
     "git -c core.quotepath=off ls-files docs"),
    ("listing: git ls-files ':(glob)docs/**' — unmodelled pathspec magic — denied",
     "git ls-files ':(glob)docs/**'"),
    # Third round: a pattern narrows or excludes only in syntax fnmatch shares with the tool.
    ("listing: rg --files -g '*.{py,md}' — rg reads two globs, fnmatch one literal — denied",
     "rg --files -g '*.{py,md}'"),
    ("listing: find . -name 'spec.[m]d' — bracket syntax is not modelled — denied",
     "find . -name 'spec.[m]d'"),
    ("listing: find . -not -path './sr[c]/*' -name '*.md' — an unmodelled pattern voids the "
     "expression — denied", "find . -not -path './sr[c]/*' -name '*.md'"),
    ("listing: git ls-files '*.[m]d' — bracket syntax is not modelled — denied",
     "git ls-files '*.[m]d'"),
    ("listing: tree -I 'sr[c]' — denied", "tree -I 'sr[c]'"),
    ("listing: ls ./**/*.{py,md} — a `**` word with braces — denied", "ls ./**/*.{py,md}"),
    # … and a `cd` in a pipeline stage or a background job is a subshell: the base stays.
    ("listing: cd docs | find . -type f — the cd is a pipeline stage — denied",
     "cd docs | find . -type f"),
    ("listing: cd docs & find . — the cd is a background job — denied", "cd docs & find ."),
    ("listing: cd missing; find . -type f — a failed cd moves nothing — denied",
     "cd missing; find . -type f"),
    ("listing: cd missing || find . -type f — denied", "cd missing || find . -type f"),
    ("listing: cd docs || find . — `||` runs where the cd failed — denied", "cd docs || find ."),
    ("listing: ( cd docs ); find . — the cd is in a subshell — denied", "( cd docs ); find ."),
    ("listing: echo \"a | b\"; find . -type f — the quoted `|` ends no echo — denied",
     'echo "a | b"; find . -type f'),
    ("listing: find . -name '# x' -prune … -o -print — a quoted ` #` cuts nothing off, the "
     "second printing branch is read — denied",
     "find . -name '# x' -prune -o -name src -prune -o -type f -print -o -print"),
    ("listing: echo hi > \"some file\"; find . -type f — the quoted target hides no command "
     "— denied", 'echo hi > "some file"; find . -type f'),
    ("listing: find >out</dev/null — a redirection right behind a target — denied",
     "find >out</dev/null"),
    ("listing: echo foo\\ #bar; find . -type f — no comment behind an escaped space — denied",
     "echo foo\\ #bar; find . -type f"),
    ("listing: echo **/*.py — the shell lists what echo prints — denied", "echo **/*.py"),
    ("listing: tree -I src --prune — an unmodelled option voids the exclusion — denied",
     "tree -I src --prune"),
    ("listing: tree -L 1 --gitignore — denied", "tree -L 1 --gitignore"),
    ("listing: tree -P '*.md' docs — the option may have taken the operand — denied",
     "tree -P '*.md' docs"),
    ("listing: ls -R --color=auto docs — an unmodelled option: the cwd is judged — denied",
     "ls -R --color=auto docs"),
    ("listing: ls -R -I src — denied", "ls -R -I src"),
]

ALLOWED = [
    ("listing: the same find with src/ filtered out by `grep -v '^./src/'` (D11 r2) allowed",
     EVIDENCE_FILTERED),
    ("listing: find . with src pruned by path allowed",
     "find . -path ./.git -prune -o -path ./src -prune -o -type f -print"),
    ("listing: find . with src pruned by name allowed",
     "find . -name src -prune -o -type f -print"),
    ("listing: find . -not -path './src/*' allowed", "find . -not -path './src/*' -type f"),
    ("listing: find . -maxdepth 1 (prints the name src, nothing in it) allowed",
     "find . -maxdepth 1"),
    ("listing: find . -name spec.md — no entry under src/ passes — allowed",
     "find . -name spec.md"),
    ("listing: find . -name '*.md' allowed", "find . -name '*.md' -type f"),
    ("listing: find over the suite and the spec docs (D16 r3) allowed",
     "find tests/acceptance docs/specs/5 -type f | sort"),
    ("listing: ls -la of the root (non-recursive) allowed", "ls -la"),
    ("listing: ls -R docs tests (D24 r2) allowed", "ls -R docs tests 2>/dev/null | head -50"),
    ("listing: ls -R docs/specs/5 allowed", "ls -R docs/specs/5"),
    ("listing: tree -L 1 allowed", "tree -L 1"),
    ("listing: tree -I 'src|.git' allowed", "tree -I 'src|.git'"),
    ("listing: tree docs allowed", "tree docs"),
    ("listing: git ls-files docs tests allowed", "git ls-files docs tests"),
    ("listing: git ls-files | grep -v '^src/' (lint D2's shape) allowed",
     "git ls-files | grep -v '^src/'"),
    ("listing: git ls-files -- ':!src' allowed", "git ls-files -- ':!src'"),
    ("listing: git ls-files '*.md' — no entry under src/ passes — allowed",
     "git ls-files '*.md'"),
    ("listing: git status and git log are no listing", "git status --short && git log -3"),
    ("listing: rg --files docs allowed", "rg --files docs"),
    ("listing: rg --files -g '!src' allowed", "rg --files -g '!src'"),
    ("listing: rg --files -g '*.md' allowed", "rg --files -g '*.md'"),
    ("listing: rg --files --max-depth 1 allowed", "rg --files --max-depth 1"),
    ("listing: rg --files -g '*' -g '!src' — the exclusion is the later glob — allowed",
     "rg --files -g '*' -g '!src'"),
    ("listing: git ls-files | grep -v src (plain text, every line under src/ holds it) allowed",
     "git ls-files | grep -v src"),
    ("listing: find docs . | grep -v '^./src/' — every root is judged, each kept out — allowed",
     "find docs . -type f | grep -v '^./src/'"),
    ("listing: find . -path ./.git -prune -o -name spec.md -print — one printing branch — "
     "allowed", "find . -path ./.git -prune -o -name spec.md -print"),
    ("listing: find . -type d -name src -prune -o -type f -name '*.md' -print — the modelled "
     "shape whole — allowed", "find . -type d -name src -prune -o -type f -name '*.md' -print"),
    ("listing: ls -laR docs tests (modelled letters) allowed", "ls -laR docs tests"),
    ("listing: tree -a -L 1 allowed", "tree -a -L 1"),
    ("listing: rg --files --glob='!src' --max-depth=3 allowed",
     "rg --files --glob='!src' --max-depth=3"),
    ("listing: git --no-pager ls-files -- docs tests allowed",
     "git --no-pager ls-files -- docs tests"),
    ("listing: git log -- docs is no listing", "git log --oneline -- docs"),
    ("listing: find docs -name '# x' -prune -o -type f -print — a quoted ` #` is text — "
     "allowed", "find docs -name '# x' -prune -o -type f -print"),
    ("listing: find docs -type f # a comment — allowed", "find docs -type f # not . or src"),
    ("listing: find . -name '# x' -prune -o -name src -prune -o -type f -print allowed",
     "find . -name '# x' -prune -o -name src -prune -o -type f -print"),
    ("listing: cd docs && find . | sort allowed (the cd is no stage of the pipeline)",
     "cd docs && find . -type f | sort"),
    ("listing: cd docs; find . allowed", "cd docs; find ."),
    ("listing: cd docs || exit 1; find . allowed (the cd succeeded)",
     "cd docs || exit 1; find ."),
    ("listing: find -L docs -maxdepth 1 (its own root, no exception needed) allowed",
     "find -L docs -maxdepth 1"),
    ("listing: git ls-files | grep -v '^src/' | grep -v '^\\.git' | head allowed",
     "git ls-files | grep -v '^src/' | grep -v '^\\.git' | head -20"),
    ("listing: a recursive glob under tests/ allowed", "ls tests/**/*.py"),
    ("listing: a quoted `**` is a pattern, not a glob", "git ls-files ':!**/*.lock' docs"),
    ("listing: `**` inside a word (an exponent) is no globstar", "echo $((2**10)) && ls"),
    ("listing: a find in an echo string is a mention", 'echo "find . -type f"'),
    ("listing: a find in a comment is a mention", "# find . -type f\nls docs"),
    ("listing: a find in a heredoc body is text",
     "cat > notes.md <<'EOF'\nfind . -type f\nEOF"),
    ("listing: running the suite allowed", "pytest tests/acceptance -q"),
]


class RuleE_ListingIsARead(HookTest):
    """A fixture shaped like the QA-brief frame: the build under `src/kv`,
    the port `src/kv/cli.py`, the suite under `tests/acceptance`, and the
    dispatch in the qa/5 worktree under the common git dir."""

    guard = "guard-blind"
    PORT = "src/kv/cli.py"

    def setUp(self):
        super().setUp()
        self.repo = self.new_repo(
            {"CLAUDE.md": config_block(forge="github"),
             self.PORT: "# the port\n",
             "src/kv/store.py": "# the implementation\n",
             "tests/acceptance/kv/test_kv.py": "# trace: S1\n",
             "docs/specs/5/spec.md": "# spec\n",
             "docs/specs/5/technical-spec.md": "**Test port** — src/kv/cli.py\n"},
            commit=True)
        self.git(self.repo, "branch", "-q", "feat/5")
        self.qa = self.repo / ".git/roz-gate/wt/qa/5"
        self.git(self.repo, "worktree", "add", "-q", str(self.qa), "-b", "qa/5")
        self.marker = self.repo / ".git/roz-gate/fidelity-dispatch"
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=%s\nseat=qa\n" % self.PORT)

    def tool(self, tool, cwd=None, **tool_input):
        return self.call(tool, tool_input, cwd or self.qa, agent_type="roz-gate:qa")

    def run_bash(self, command, cwd=None):
        return self.tool("Bash", cwd, command=command)

    def test_a_listing_that_reaches_src_is_denied(self):
        for name, cmd in DENIED:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), SAYS)
        with self.case("listing: the deny message names the QA dispatch and its brief"):
            r = self.run_bash("find . -type f")
            self.assertDenied(r, "this is a QA dispatch")
            self.assertDenied(r, "references/qa-brief.md")

    def test_a_listing_kept_out_of_src_is_allowed(self):
        for name, cmd in ALLOWED:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))

    def test_the_root_is_where_the_shell_lists(self):
        repo, qa = self.repo, self.qa
        for name, cmd in [
            ("listing: cd <the qa/5 worktree> && the re-run's find, cwd = main checkout, denied",
             "cd %s && %s" % (qa, EVIDENCE)),
            ("listing: cd \"$(git rev-parse --git-common-dir)/roz-gate/wt/qa/5\" && find src "
             "(D24 r2) denied",
             'cd "$(git rev-parse --git-common-dir)/roz-gate/wt/qa/5" && find src -type f'),
            ("listing: cd \"$(git rev-parse --show-toplevel)\" && find . denied",
             'cd "$(git rev-parse --show-toplevel)" && find . -type f'),
            ("listing: find <the qa/5 worktree> by absolute path denied",
             "find %s -type f" % qa),
            ("listing: W=<the qa/5 worktree>; find $W denied", "W=%s; find $W -type f" % qa),
            ("listing: git -C <the qa/5 worktree> ls-files denied", "git -C %s ls-files" % qa),
            ("listing: cd docs && git -C .. -c x=y ls-files — an unmodelled git option beside "
             "`-C` keeps the `-C` — denied", "cd docs && git -C .. -c x=y ls-files"),
            ("listing: cd docs && git -c x=y ls-files — where git reads is not known: the "
             "whole tree is judged — denied", "cd docs && git -c x=y ls-files"),
            ("listing: cd docs && git --config-env k=V -C .. ls-files — the verb behind an "
             "unmodelled valued option — denied",
             "cd docs && git --config-env k=V -C .. ls-files"),
            ("listing: git -C '' ls-files — an empty -C leaves the directory — denied",
             "cd %s && git -C '' ls-files" % qa),
            ("listing: cd docs && find .. climbs back above src/ — denied",
             "cd docs && find .. -type f"),
            ("listing: a cd in a subshell does not move the listing after it — denied",
             "(cd docs && ls) ; find . -type f"),
            ("listing: find . from the main checkout reaches the worktrees' src/ too — denied",
             "find . -type f"),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd, cwd=repo), SAYS)
        for name, cmd in [
            ("listing: cd docs && find . lists docs only — allowed", "cd docs && find . -type f"),
            ("listing: find over the qa/5 worktree's tests (D22 r2) allowed",
             "find .git/roz-gate/wt/qa/5/tests -type f"),
            ("listing: ls -R \"$W/docs/specs/5\" (D16 r3) allowed",
             'W="%s"; ls -R "$W/docs/specs/5"' % qa),
            ("listing: a listing outside the repository allowed",
             "cd %s && find . -type f" % self.new_dir()),
            ("listing: a root the command does not say (`cd $(pwd)`) decides nothing — allowed",
             "cd $(pwd) && find . -type f"),
            ("listing: a root behind an unknown variable decides nothing — allowed",
             "find $SOMEWHERE -type f"),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd, cwd=repo))
        with self.case("listing: cwd inside src/ — ls -R of the cwd denied"):
            self.assertDenied(self.run_bash("ls -R", cwd=qa / "src"), SAYS)

    def test_glob_tool(self):
        qa = self.qa
        for name, inp in [
            ("listing: Glob **/*.py from the cwd denied", {"pattern": "**/*.py"}),
            ("listing: Glob **/* with the worktree as path denied",
             {"pattern": "**/*", "path": str(qa)}),
            ("listing: Glob ./**/*.py denied", {"pattern": "./**/*.py"}),
        ]:
            with self.case(name):
                self.assertDenied(self.tool("Glob", **inp), SAYS)
        for name, inp in [
            ("listing: Glob tests/**/*.py allowed", {"pattern": "tests/**/*.py"}),
            ("listing: Glob **/*.md with path docs allowed",
             {"pattern": "**/*.md", "path": str(qa / "docs")}),
            ("listing: Glob *.md (no `**`) allowed", {"pattern": "*.md"}),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool("Glob", **inp))

    def test_seat_and_marker(self):
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=%s\nseat=reviewer\n" % self.PORT)
        with self.case("listing: seat=reviewer (D7 r3, D16 r2) — the same listing denied, "
                       "the message names the fidelity brief"):
            r = self.run_bash(EVIDENCE)
            self.assertDenied(r, SAYS)
            self.assertDenied(r, "references/fidelity-brief.md")
        self.marker.unlink()
        with self.case("listing: marker removed — find . allowed again"):
            self.assertAllowed(self.run_bash("find . -type f"))


class RuleE_ListingUnderASuiteOrAList(HookTest):
    """The two other layouts: a suite under `src/` (readable — a listing
    confined to it is no read) and `implementation_dirs` (the listed
    directories are the implementation, `src/` is not)."""

    guard = "guard-blind"
    SUITE = "src/test/java/acme/acceptance"

    def tool_in(self, repo, command):
        return self.call("Bash", {"command": command}, repo, agent_type="roz-gate:qa")

    def marked(self, files):
        repo = self.new_repo(files, commit=True)
        self.write(repo / ".git/roz-gate/fidelity-dispatch", "issue=5\nfeat=feat/5\nseat=qa\n")
        return repo

    def test_suite_under_src(self):
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github", acceptance_dir=self.SUITE),
            "src/main/java/acme/App.java": "class App {}\n",
            self.SUITE + "/OfferAcceptanceTest.java": "// @Traces(5, S1)\n"})
        for name, cmd in [
            ("listing: find over the suite under src/ allowed", "find %s -type f" % self.SUITE),
            ("listing: ls -R of the suite under src/ allowed", "ls -R %s" % self.SUITE),
            ("listing: cd <suite> && find . allowed", "cd %s && find . -type f" % self.SUITE),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))
        for name, cmd, says in [
            ("listing: find . above a suite under src/ still denied", "find . -type f", SAYS),
            ("listing: cd src/test && find . (beside the suite, not in it) denied",
             "cd src/test/java/acme && find . -type f", "src/"),
            ("listing: a module's <module>/src is reached too",
             "mkdir -p api/src && find api -type f", SAYS),
        ]:
            with self.case(name):
                (repo / "api/src").mkdir(parents=True, exist_ok=True)
                self.assertDenied(self.tool_in(repo, cmd), says)

    def test_every_implementation_directory_is_judged(self):
        """Codex review, PR #553: with `src/` and a module's `api/src/`, an
        exclusion anchored at one keeps out that one only."""
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github"),
            "src/app.py": "x = 1\n", "api/src/hidden.py": "y = 2\n", "docs/spec.md": "# spec\n"})
        says = "a listing that reaches src/"
        for name, cmd in [
            ("listing (two src): find . -not -path './src/*' still prints api/src — denied",
             "find . -not -path './src/*' -type f"),
            ("listing (two src): find . -path ./src -prune still prints api/src — denied",
             "find . -path ./src -prune -o -type f -print"),
            ("listing (two src): git ls-files ':!src' still lists api/src — denied",
             "git ls-files ':!src'"),
            ("listing (two src): | grep -v '^./src/' still prints ./api/src — denied",
             "find . -type f | grep -v '^./src/'"),
            ("listing (two src): git ls-files | grep -v '^src/' still lists api/src — denied",
             "git ls-files | grep -v '^src/'"),
            ("listing (two src): rg --files -g '!/src' (anchored) still lists api/src — denied",
             "rg --files -g '!/src'"),
        ]:
            with self.case(name):
                self.assertDenied(self.tool_in(repo, cmd), says)
        for name, cmd in [
            ("listing (two src): find . -not -path '*/src/*' keeps both out — allowed",
             "find . -not -path '*/src/*' -type f"),
            ("listing (two src): both anchored exclusions given — allowed",
             "find . -not -path './src/*' -not -path './api/src/*' -type f"),
            ("listing (two src): find . -name src -prune (any level) — allowed",
             "find . -name src -prune -o -type f -print"),
            ("listing (two src): tree -I src (any level) — allowed", "tree -I src"),
            ("listing (two src): rg --files -g '!src' (any level) — allowed",
             "rg --files -g '!src'"),
            ("listing (two src): git ls-files ':!src' ':!api/src' — allowed",
             "git ls-files ':!src' ':!api/src'"),
            ("listing (two src): | grep -v src/ (unanchored) — allowed",
             "git ls-files | grep -v src/"),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))

    def test_a_src_at_any_depth_is_the_implementation(self):
        """Codex review, PR #553: the default layout is a `src` segment
        anywhere (SrcMembership) — `packages/api/src/` is found by the
        listing rule as it is by the read rule."""
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github"),
            "packages/api/src/hidden.py": "y = 2\n", "packages/api/README.md": "# api\n",
            "docs/spec.md": "# spec\n"})
        says = "a listing that reaches src/"
        for name, cmd in [
            ("listing (nested src): find . -type f — denied", "find . -type f"),
            ("listing (nested src): ls -R — denied", "ls -R"),
            ("listing (nested src): git ls-files — denied", "git ls-files"),
            ("listing (nested src): find packages — denied", "find packages -type f"),
            ("listing (nested src): find . -maxdepth 4 reaches into it — denied",
             "find . -maxdepth 4"),
            ("listing (nested src): find . -path ./src -prune prunes no packages/api/src — "
             "denied", "find . -path ./src -prune -o -type f -print"),
            ("listing (nested src): git ls-files ':!src' keeps out no packages/api/src — denied",
             "git ls-files ':!src'"),
            ("listing (nested src): git ls-files | grep -v '^src/' — denied",
             "git ls-files | grep -v '^src/'"),
            ("listing (nested src): find . -name '*.py' — an entry under it passes — denied",
             "find . -name '*.py'"),
        ]:
            with self.case(name):
                self.assertDenied(self.tool_in(repo, cmd), says)
        for name, cmd in [
            ("listing (nested src): find . -name src -prune -o -type f -print — allowed",
             "find . -name src -prune -o -type f -print"),
            ("listing (nested src): git ls-files ':!*/src/*' — allowed",
             "git ls-files ':!*/src/*'"),
            ("listing (nested src): git ls-files ':!packages/api/src' — allowed",
             "git ls-files ':!packages/api/src'"),
            ("listing (nested src): find . -not -path '*/src/*' — allowed",
             "find . -not -path '*/src/*' -type f"),
            ("listing (nested src): find . -maxdepth 3 stops at it — allowed",
             "find . -maxdepth 3"),
            ("listing (nested src): rg --files -g '!src' — allowed", "rg --files -g '!src'"),
            ("listing (nested src): find docs — allowed", "find docs -type f"),
            ("listing (nested src): find . -name '*.md' — no entry under it passes — allowed",
             "find . -name '*.md'"),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))

    def test_a_tree_not_walked_to_the_end_stands_for_its_implementation(self):
        """The walk is bounded (WALK_CAP directories); past the bound the
        answer is the visible one — the tree itself, so a listing in it is
        denied."""
        sys.path.insert(0, str(HOOKS))
        self.addCleanup(sys.path.remove, str(HOOKS))
        import guard_blind
        repo = self.marked({"CLAUDE.md": config_block(forge="github"),
                            "a/b/notes.md": "x\n", "c/d/notes.md": "y\n"})
        tree = os.path.realpath(str(repo))
        cap = guard_blind.WALK_CAP
        self.addCleanup(setattr, guard_blind, "WALK_CAP", cap)
        with self.case("listing: a tree with no src, walked whole — no implementation root"):
            self.assertEqual(list(guard_blind.ImplementationRoots(guard_blind.SRC, [tree])), [])
        guard_blind.WALK_CAP = 2
        with self.case("listing: a tree past WALK_CAP — the tree is the root (denied)"):
            self.assertEqual(list(guard_blind.ImplementationRoots(guard_blind.SRC, [tree])),
                             [(tree, "src/")])

    def test_implementation_dirs(self):
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github", implementation_dirs="lib, app"),
            "lib/core.py": "x = 1\n", "app/main.py": "y = 2\n",
            "src/notes.md": "an ordinary directory here\n", "docs/spec.md": "# spec\n"})
        for name, cmd, says in [
            ("listing (implementation_dirs): find . denied, the message names the directory",
             "find . -path ./.git -prune -o -type f -print", "a listing that reaches lib/"),
            ("listing (implementation_dirs): find lib denied", "find lib -type f",
             "a listing that reaches lib/"),
            ("listing (implementation_dirs): one listed directory pruned, the other reached",
             "find . -name lib -prune -o -type f -print", "a listing that reaches app/"),
            ("listing (implementation_dirs): git ls-files | grep -v '^lib/' still lists app/",
             "git ls-files | grep -v '^lib/'", "a listing that reaches app/"),
        ]:
            with self.case(name):
                self.assertDenied(self.tool_in(repo, cmd), says)
        for name, cmd in [
            ("listing (implementation_dirs): find src — an ordinary directory — allowed",
             "find src -type f"),
            ("listing (implementation_dirs): both listed directories pruned — allowed",
             "find . -not -path './lib/*' -not -path './app/*' -type f"),
            ("listing (implementation_dirs): ls -R docs allowed", "ls -R docs"),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))
