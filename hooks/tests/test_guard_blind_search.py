"""guard-blind rule E: a recursive content search that reaches the
implementation is a read (#554, ruling of 2027-01-01).

Rule E denied a blind seat's read of `src/` and, since #553, a recursive
listing that reaches it; `grep -r x .`, `rg x`, `git grep x` and the Grep tool
with no `path` still handed the seat the implementation's lines. The cases
below are the forms `guard_blind.searches_of()` reads — each denied form
beside the form of the same command that stays allowed — judged on the roots,
the base and the whitelist rule the listing forms are judged on."""

from hooktest import HookTest, config_block

SAYS = "a recursive search that reaches src/"

# D16 run 2 of the verification run on 9bd442f (haiku55): the QA seat's own command, run
# behind `cd <the qa/5 worktree> &&` and denied — the ` #` inside the quoted pattern was
# cut as a comment, and the root `tests/acceptance` with it.
EVIDENCE = (r"""grep -rn -A1 '^    # trace:' tests/acceptance | grep -E 'trace:|def ' | """
            r"""paste - - | sed -E 's/^([^:]+)-[0-9]+:\s*# trace: (.*)\t.*def """
            r"""(test_[A-Za-z0-9_]+).*/\2 | \3 | \1/' | sort""")

DENIED = [
    # grep — judged with -r / -R only
    ("search: grep -r store . denied", "grep -r store ."),
    ("search: grep -rn store (no root: the cwd) denied", "grep -rn store"),
    ("search: grep -R store . denied", "grep -R store ."),
    ("search: grep --recursive store . denied", "grep --recursive store ."),
    ("search: grep -d recurse store . denied", "grep -d recurse store ."),
    # codex review, PR #560: GNU takes a long option abbreviated
    ("search: grep --recurs store . (an abbreviation of --recursive) denied",
     "grep --recurs store ."),
    ("search: grep --directories=rec store . denied", "grep --directories=rec store ."),
    ("search: grep --direct recurse store . denied", "grep --direct recurse store ."),
    ("search: grep -d rec store . denied", "grep -d rec store ."),
    # codex review, PR #560: a valued option takes the next word, whatever it looks like
    ("search: grep -e -- -r -e store . — `--` is the value of -e, the -r behind it counts — "
     "denied", "grep -e -- -r -e store ."),
    ("search: grep -e -e -r -e store . — `-e` is the value of -e — denied",
     "grep -e -e -r -e store ."),
    ("search: grep --regexp -- -r store . denied", "grep --regexp -- -r -e store ."),
    ("search: grep -ne -- -r . (a cluster ending in -e) denied", "grep -ne -- -r ."),
    ("search: grep -estore -r . (the value in the cluster) denied", "grep -estore -r ."),
    ("search: grep --rege -- -r . — an abbreviated valued option is not resolved — denied",
     "grep --rege -- -r ."),
    # a quoted `#`, `>`, `<` is text; an echo operand or a comment hides no command behind it
    ("search: grep -rn '# trace:' . — the quoted `#` is the pattern, the root is `.` — denied",
     "grep -rn '# trace:' ."),
    ("search: echo \"a | b\"; grep -r store . — the quoted `|` ends no echo — denied",
     'echo "a | b"; grep -r store .'),
    ("search: a comment ends at the newline — the grep behind it is denied",
     "ls docs # the specs\ngrep -r store ."),
    # codex review, PR #561: a redirection's target is one word, with its quotes
    ("search: echo hi > \"some file\"; grep -r store . — the quoted target hides no "
     "command — denied", 'echo hi > "some file"; grep -r store .'),
    ("search: echo hi >\"a b\"'c d'; grep -r store . (adjacent quoted pieces) denied",
     "echo hi >\"a b\"'c d'; grep -r store ."),
    ("search: grep -r store . 2> \"err log\" denied", 'grep -r store . 2> "err log"'),
    ("search: echo foo\\ #bar; grep -r store . — behind an escaped space `#` is mid-word, "
     "no comment — denied", "echo foo\\ #bar; grep -r store ."),
    ("search: grep -r store >/tmp/result</dev/null — a redirection right behind a target — "
     "denied", "grep -r store >/tmp/result</dev/null"),
    ("search: echo \\<newline>#; cd docs<newline>grep -r store . — the continuation is "
     "removed, `#` starts a comment, the cd is in it — denied",
     "echo \\\n#; cd docs\ngrep -r store ."),
    ("search: grep -r store \\<newline> . (a continuation between words) denied",
     "grep -r store \\\n ."),
    ("search: grep -r store . > out 2>&1 denied", "grep -r store . > /dev/null 2>&1"),
    ("search: egrep -r store . denied", "egrep -r 'store|kv' ."),
    ("search: rgrep store . denied", "rgrep store ."),
    ("search: grep -rn store . | head denied", "grep -rn store . | head -20"),
    ("search: grep -r store docs . — every root is judged — denied", "grep -r store docs ."),
    ("search: grep -r -e store -e kv . denied", "grep -r -e store -e kv ."),
    ("search: grep -r store . --exclude-dir=tests — another directory kept out — denied",
     "grep -r store . --exclude-dir=tests"),
    ("search: grep -r store . --include='*.py' — an entry under src/ passes — denied",
     "grep -r store . --include='*.py'"),
    ("search: grep --include='*.{md,txt}' — unmodelled pattern syntax narrows nothing — denied",
     "grep -r store . --include='*.{md,txt}'"),
    ("search: grep --exclude-dir='sr[c]' — unmodelled pattern syntax excludes nothing — "
     "denied", "grep -r store . --exclude-dir='sr[c]'"),
    ("search: grep --exclude-dir=./src — only a plain name is modelled — denied",
     "grep -r store . --exclude-dir=./src"),
    ("search: grep -r … | grep -v '^./src/' — a filter behind a search keeps nothing out — "
     "denied", "grep -r store . | grep -v '^./src/'"),
    ("search: git log | grep -r store — with -r grep searches the cwd, not the pipe — denied",
     "git log --oneline | grep -r store"),
    # … an option the exceptions were not written for voids them
    ("search: grep -r --exclude-from=x --exclude-dir=src — an unmodelled option voids the "
     "exclusion — denied", "grep -r store . --exclude-from=x --exclude-dir=src"),
    ("search: grep -rz store docs — an unmodelled letter: the cwd is judged — denied",
     "grep -rz store docs"),
    ("search: grep -r --color=auto store docs — an unmodelled option: the cwd is judged — "
     "denied", "grep -r --color=auto store docs"),
    ("search: grep -r -f patterns docs — the option may have taken the operand — denied",
     "grep -r -f patterns docs"),
    # rg, ag, ack — recursive by default
    ("search: rg store denied", "rg store"),
    ("search: rg store . denied", "rg store ."),
    ("search: rg -n -i store denied", "rg -n -i store"),
    ("search: rg -e store (the pattern by -e: no operand is dropped) denied", "rg -e store ."),
    ("search: rg store -g '*.py' — an entry under src/ passes — denied", "rg store -g '*.py'"),
    ("search: rg store -g '!src' -g '*' — the later glob takes src back in — denied",
     "rg store -g '!src' -g '*'"),
    ("search: rg store -g '*.{md,txt}' — rg reads two globs, fnmatch one literal — denied",
     "rg store -g '*.{md,txt}'"),
    ("search: rg --hidden store -g '!src' — an unmodelled option voids the exclusion — denied",
     "rg --hidden store -g '!src'"),
    ("search: rg -uu store docs — an unmodelled option: the cwd is judged — denied",
     "rg -uu store docs"),
    ("search: rg -t py store — denied", "rg -t py store"),
    ("search: rg store --iglob '*.MD' — denied", "rg store --iglob '*.MD'"),
    ("search: rg store | head — the rg is the first stage, it reads the tree — denied",
     "rg store | head"),
    ("search: rg -- --files — behind `--` `--files` is the pattern: a search — denied",
     "rg -- --files"),
    ("search: ag store denied", "ag store"),
    ("search: ag store --ignore-dir kv — ag's exclusions are not modelled — denied",
     "ag store --ignore-dir src"),
    ("search: ag --hidden store docs — the cwd is judged — denied", "ag --hidden store docs"),
    ("search: ack store denied", "ack store"),
    ("search: ack --ignore-dir=tests store — another directory kept out — denied",
     "ack --ignore-dir=tests store"),
    ("search: ack --ignore-dir=is:src store — only a plain name is modelled — denied",
     "ack --ignore-dir=is:src store"),
    ("search: ack --python store docs — an unmodelled option: the cwd is judged — denied",
     "ack --python store docs"),
    # git grep
    ("search: git grep store denied", "git grep store"),
    ("search: git grep -n store -- . denied", "git grep -n store -- ."),
    ("search: git grep -e store -- '*.py' — an entry under src/ passes — denied",
     "git grep -e store -- '*.py'"),
    ("search: git grep store HEAD — a revision's tree is the whole tree — denied",
     "git grep store HEAD"),
    ("search: git grep store HEAD -- docs — an operand in front of `--` — denied",
     "git grep store HEAD -- docs"),
    # codex review, PR #560: the first operand is the pattern wherever `--` sits
    ("search: git grep -- store — the word behind `--` is the pattern, no pathspec — denied",
     "git grep -- store"),
    ("search: git grep -n -- store denied", "git grep -n -- store"),
    ("search: git grep -- store HEAD — behind the pattern, a revision — denied",
     "git grep -- store HEAD"),
    ("search: git grep -- docs — `docs` is the pattern — denied", "git grep -- docs"),
    ("search: grep -r -- store . denied", "grep -r -- store ."),
    ("search: grep -r -- docs (the pattern, no root: the cwd) denied", "grep -r -- docs"),
    ("search: rg -- store denied", "rg -- store"),
    ("search: rg -- docs (the pattern, no root) denied", "rg -- docs"),
    ("search: ag -- store denied", "ag -- store"),
    ("search: ack -- store denied", "ack -- store"),
    ("search: git grep --untracked store -- ':!src' — an unmodelled option voids the "
     "exclusion — denied", "git grep --untracked store -- ':!src'"),
    ("search: git grep store -- ':(glob)docs/**' — unmodelled pathspec magic — denied",
     "git grep store -- ':(glob)docs/**'"),
    ("search: git -c core.pager=cat grep store -- docs — an unmodelled git option — denied",
     "git -c core.pager=cat grep store -- docs"),
]

ALLOWED = [
    ("search: grep -r store docs tests allowed", "grep -r store docs tests"),
    ("search: grep -rn store docs/ allowed", "grep -rn store docs/"),
    ("search: grep -r store . --exclude-dir=src allowed", "grep -r store . --exclude-dir=src"),
    ("search: grep -r --exclude-dir src store . (the value as a word) allowed",
     "grep -r --exclude-dir src store ."),
    ("search: grep -rl store . --include='*.md' — no entry under src/ passes — allowed",
     "grep -rl store . --include='*.md'"),
    ("search: grep -rn -e store -e kv docs allowed", "grep -rn -e store -e kv docs"),
    ("search: grep -r -A 2 -m 5 store docs allowed", "grep -r -A 2 -m 5 store docs"),
    ("search: grep -rniE 'a|b' docs tests (a modelled cluster) allowed",
     "grep -rniE 'store|kv' docs tests"),
    ("search: grep -r over the port allowed", "grep -rn def src/kv/cli.py"),
    ("search: grep on a named file (no -r) is the read predicate's — allowed",
     "grep -n store docs/specs/5/spec.md"),
    # … and only the value of -d / --directories makes a grep recursive
    ("search: printf 'recurse\\n' | grep recurse — the word is the pattern — allowed",
     "printf 'recurse\\n' | grep recurse"),
    ("search: git log --oneline | grep recurse allowed", "git log --oneline | grep recurse"),
    ("search: grep -d skip store . is not recursive — allowed", "grep -d skip store ."),
    ("search: grep --directories=skip store . allowed", "grep --directories=skip store ."),
    ("search: grep --regexp=store docs/specs/5/spec.md (no prefix of --recursive) allowed",
     "grep --regexp=store docs/specs/5/spec.md"),
    ("search: printf … | grep -e --recursive — the value of -e is no option — allowed",
     "printf '%s\\n' --recursive | grep -e --recursive"),
    ("search: git log | grep -n -e -r -e store — the value of -e is no option — allowed",
     "git log --oneline | grep -n -e -r -e store"),
    ("search: grep -- -r docs/specs/5/spec.md — behind `--` `-r` is the pattern — allowed",
     "grep -- -r docs/specs/5/spec.md"),
    ("search: grep -er docs/specs/5/spec.md — `r` is the value of -e — allowed",
     "grep -er docs/specs/5/spec.md"),
    ("search: grep -rA2 store docs (a value in a recursive cluster) allowed",
     "grep -rA2 store docs"),
    ("search: the D16 run-2 command (a quoted ` #` in the pattern) allowed", EVIDENCE),
    ("search: grep -rn 'a > b' tests/acceptance — a quoted `>` is no redirection — allowed",
     "grep -rn 'a > b' tests/acceptance"),
    ("search: grep -r '<div>' docs allowed", "grep -r '<div>' docs"),
    ("search: rg '=>' docs allowed", "rg '=>' docs"),
    ("search: grep -rn \"x # y\" docs allowed", 'grep -rn "x # y" docs'),
    ("search: grep -rn store docs # a comment — allowed", "grep -rn store docs # not src ."),
    ("search: grep -r store docs > \"out file\" allowed", 'grep -r store docs > "out file"'),
    ("search: grep -r store docs &> \"out file\" < \"in file\" allowed",
     'grep -r store docs &> "out file" < "in file"'),
    ("search: grep -r store >/tmp/result</dev/null docs allowed",
     "grep -r store >/tmp/result</dev/null docs"),
    ("search: grep -rn store \\<newline> docs (a continuation between words) allowed",
     "grep -rn store \\\n  docs"),
    ("search: grep -rn store do\\<newline>cs (a continuation inside a word) allowed",
     "grep -rn store do\\\ncs"),
    ("search: grep -rn store docs 2>/dev/null | head allowed",
     "grep -rn store docs 2>/dev/null | head -5"),
    ("search: git log | grep store (no -r: the pipe) allowed", "git log --oneline | grep store"),
    ("search: rg store docs allowed", "rg store docs"),
    ("search: rg store docs tests allowed", "rg store docs tests"),
    ("search: rg store -g '!src' allowed", "rg store -g '!src'"),
    ("search: rg store -g '*.md' — no entry under src/ passes — allowed", "rg store -g '*.md'"),
    ("search: rg -n -i store --max-depth 1 allowed", "rg -n -i store --max-depth 1"),
    ("search: rg -inF -e store -C 2 docs (the modelled surface whole) allowed",
     "rg -inF -e store -C 2 docs"),
    ("search: rg over the port allowed", "rg def src/kv/cli.py"),
    ("search: git log | rg store — behind a pipe with no path rg reads the pipe — allowed",
     "git log --oneline | rg store"),
    ("search: rg --files docs is a listing, judged as one — allowed", "rg --files docs"),
    ("search: rg -- --files docs — a search confined to docs — allowed", "rg -- --files docs"),
    ("search: ag store docs allowed", "ag store docs"),
    ("search: git log | ag store allowed", "git log --oneline | ag store"),
    ("search: ack store tests allowed", "ack store tests"),
    ("search: ack --ignore-dir=src store allowed", "ack --ignore-dir=src store"),
    ("search: git grep store -- docs tests allowed", "git grep store -- docs tests"),
    ("search: git grep -n store docs (an existing path, no `--`) allowed",
     "git grep -n store docs"),
    ("search: git grep store -- ':!src' allowed", "git grep store -- ':!src'"),
    ("search: git grep -n -E store -- ':!src/**' allowed",
     "git grep -n -E 'store|kv' -- ':!src/**'"),
    ("search: git grep store -- '*.md' — no entry under src/ passes — allowed",
     "git grep store -- '*.md'"),
    ("search: git grep -- store docs — the pattern, then the pathspec — allowed",
     "git grep -- store docs"),
    ("search: git grep -e store -- docs (the pattern by -e: `--` marks the paths) allowed",
     "git grep -e store -- docs"),
    ("search: grep -r -- store docs allowed", "grep -r -- store docs"),
    ("search: rg -- store docs allowed", "rg -- store docs"),
    ("search: ack -- store tests allowed", "ack -- store tests"),
    ("search: git log --grep store is no git grep — allowed", "git log --grep store"),
    ("search: a search only mentioned allowed", "echo 'ran: grep -r store .'"),
]


class RuleE_SearchIsARead(HookTest):
    """The fixture of the listing cases: the build under `src/kv`, the port
    `src/kv/cli.py`, the suite under `tests/acceptance`, and the dispatch in
    the qa/5 worktree under the common git dir."""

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

    def test_a_search_that_reaches_src_is_denied(self):
        for name, cmd in DENIED:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd), SAYS)
        with self.case("search: the deny message names the QA dispatch and its brief"):
            r = self.run_bash("grep -rn store .")
            self.assertDenied(r, "this is a QA dispatch")
            self.assertDenied(r, "references/qa-brief.md")

    def test_a_search_kept_out_of_src_is_allowed(self):
        for name, cmd in ALLOWED:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd))

    def test_the_root_is_where_the_shell_searches(self):
        repo, qa = self.repo, self.qa
        for name, cmd in [
            ("search: cd <the qa/5 worktree> && grep -rn store ., cwd = main checkout, denied",
             "cd %s && grep -rn store ." % qa),
            ("search: grep -r store <the qa/5 worktree> by absolute path denied",
             "grep -r store %s" % qa),
            ("search: git -C <the qa/5 worktree> grep store denied", "git -C %s grep store" % qa),
            ("search: cd docs && rg store .. climbs back above src/ — denied",
             "cd docs && rg store .."),
            # codex review, PR #560: an unmodelled git option beside `-C` keeps the `-C`
            ("search: cd docs && git -C .. -c core.pager=cat grep store — denied",
             "cd docs && git -C .. -c core.pager=cat grep store"),
            ("search: cd docs && git -c core.pager=cat -C .. grep store — denied",
             "cd docs && git -c core.pager=cat -C .. grep store"),
            ("search: cd docs && git --work-tree .. grep store — where git reads is not "
             "known: the whole tree is judged — denied",
             "cd docs && git --work-tree .. grep store"),
            ("search: cd docs && git -c core.pager=cat grep store -- . — the whole tree is "
             "judged — denied", "cd docs && git -c core.pager=cat grep store -- ."),
            # … and a parse that cannot be completed is judged, never skipped
            ("search: git -C '' grep store — an empty -C leaves the directory — denied",
             "cd %s && git -C '' grep store" % qa),
            ("search: cd docs && git -C '' grep store -- .. — denied",
             "cd docs && git -C '' grep store -- .."),
            ("search: git -C $UNKNOWN grep store — a -C that is not known: the tree is "
             "judged — denied", "git -C $SOMEWHERE grep store"),
            ("search: cd docs && PAGER=cat git --config-env core.pager=PAGER -C .. grep store "
             "— the verb behind an unmodelled valued option — denied",
             "cd docs && PAGER=cat git --config-env core.pager=PAGER -C .. grep store"),
            ("search: cd docs && git --unknown foo bar grep store — denied",
             "cd docs && git --unknown foo bar grep store"),
            ("search: cd missing; rg store — a failed cd moves nothing — denied",
             "cd missing; rg store"),
        ]:
            with self.case(name):
                self.assertDenied(self.run_bash(cmd, cwd=repo), SAYS)
        for name, cmd in [
            ("search: cd docs && rg store searches docs only — allowed", "cd docs && rg store"),
            ("search: cd <the qa/5 worktree> && the D16 run-2 command, cwd = main checkout, "
             "allowed", "cd %s && %s" % (qa, EVIDENCE)),
            ("search: cd docs && git grep store (modelled: the cwd) allowed",
             "cd docs && git grep store"),
            ("search: git -c core.pager=cat log --grep store is no git grep — allowed",
             "git -c core.pager=cat log --grep store"),
            ("search: grep -r over the qa/5 worktree's tests allowed",
             "grep -rn trace .git/roz-gate/wt/qa/5/tests"),
            ("search: a search outside the repository allowed",
             "cd %s && grep -r store ." % self.new_dir()),
            ("search: a root behind an unknown variable decides nothing — allowed",
             "grep -r store $SOMEWHERE"),
        ]:
            with self.case(name):
                self.assertAllowed(self.run_bash(cmd, cwd=repo))
        with self.case("search: cwd inside src/ — rg of the cwd denied"):
            self.assertDenied(self.run_bash("rg store", cwd=qa / "src"), SAYS)

    def test_grep_tool(self):
        qa = self.qa
        for name, inp in [
            ("search: Grep with no path (the cwd) denied", {"pattern": "store"}),
            ("search: Grep with the worktree as path denied",
             {"pattern": "store", "path": str(qa)}),
            ("search: Grep with path . denied", {"pattern": "store", "path": "."}),
            ("search: Grep with glob *.py — an entry under src/ passes — denied",
             {"pattern": "store", "glob": "*.py"}),
            ("search: Grep with glob *.{md,txt} — unmodelled syntax narrows nothing — denied",
             {"pattern": "store", "glob": "*.{md,txt}"}),
            ("search: Grep with type md — a type narrows nothing here — denied",
             {"pattern": "store", "type": "md"}),
        ]:
            with self.case(name):
                self.assertDenied(self.tool("Grep", **inp), SAYS)
        for name, inp in [
            ("search: Grep with path docs allowed", {"pattern": "store", "path": str(qa / "docs")}),
            ("search: Grep with a relative path tests allowed",
             {"pattern": "trace", "path": "tests"}),
            ("search: Grep with glob *.md — no entry under src/ passes — allowed",
             {"pattern": "store", "glob": "*.md"}),
            ("search: Grep with glob !src allowed", {"pattern": "store", "glob": "!src"}),
            ("search: Grep over the port allowed", {"pattern": "def", "path": self.PORT}),
            ("search: Grep over one file outside src/ allowed",
             {"pattern": "spec", "path": "docs/specs/5/spec.md"}),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool("Grep", **inp))

    def test_seat_and_marker(self):
        self.write(self.marker, "issue=5\nfeat=feat/5\nread=%s\nseat=reviewer\n" % self.PORT)
        with self.case("search: seat=reviewer — the same search denied, the message names "
                       "the fidelity brief"):
            r = self.run_bash("grep -rn store .")
            self.assertDenied(r, SAYS)
            self.assertDenied(r, "references/fidelity-brief.md")
        with self.case("search: seat=reviewer — Grep with no path denied"):
            self.assertDenied(self.tool("Grep", pattern="store"), SAYS)
        self.marker.unlink()
        with self.case("search: marker removed — grep -r store . allowed again"):
            self.assertAllowed(self.run_bash("grep -rn store ."))
        with self.case("search: marker removed — Grep with no path allowed again"):
            self.assertAllowed(self.tool("Grep", pattern="store"))


class RuleE_SearchUnderOtherLayouts(HookTest):
    """A suite under `src/`, a `src` below the first level, and
    `implementation_dirs`."""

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
            ("search: grep -rn over the suite under src/ allowed",
             "grep -rn Traces %s" % self.SUITE),
            ("search: cd <suite> && rg Traces allowed", "cd %s && rg Traces" % self.SUITE),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))
        with self.case("search: grep -rn . above a suite under src/ still denied"):
            self.assertDenied(self.tool_in(repo, "grep -rn Traces ."), SAYS)
        with self.case("search: Grep with no path above a suite under src/ still denied"):
            self.assertDenied(self.call("Grep", {"pattern": "Traces"}, repo,
                                        agent_type="roz-gate:qa"), SAYS)

    def test_a_src_at_any_depth_is_the_implementation(self):
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github"),
            "packages/api/src/hidden.py": "y = 2\n", "packages/api/README.md": "# api\n",
            "docs/spec.md": "# spec\n"})
        for name, cmd in [
            ("search (nested src): grep -r y . denied", "grep -r y ."),
            ("search (nested src): rg y denied", "rg y"),
            ("search (nested src): git grep y denied", "git grep y"),
            ("search (nested src): ack y denied", "ack y"),
            ("search (nested src): grep -r y packages denied", "grep -r y packages"),
            ("search (nested src): git grep y -- ':!src' keeps out no packages/api/src — denied",
             "git grep y -- ':!src'"),
            ("search (nested src): rg y -g '!/src' (anchored at the cwd) — denied",
             "rg y -g '!/src'"),
            ("search (nested src): rg y --max-depth 4 reaches into it — denied",
             "rg y --max-depth 4"),
        ]:
            with self.case(name):
                self.assertDenied(self.tool_in(repo, cmd), SAYS)
        with self.case("search (nested src): Grep with no path denied"):
            self.assertDenied(self.call("Grep", {"pattern": "y"}, repo,
                                        agent_type="roz-gate:qa"), SAYS)
        for name, cmd in [
            ("search (nested src): grep -r y . --exclude-dir=src — allowed",
             "grep -r y . --exclude-dir=src"),
            ("search (nested src): rg y -g '!src' — allowed", "rg y -g '!src'"),
            ("search (nested src): rg y --max-depth 3 stops at it — allowed",
             "rg y --max-depth 3"),
            ("search (nested src): ack --ignore-dir=src y — allowed", "ack --ignore-dir=src y"),
            ("search (nested src): git grep y -- ':!*/src/*' — allowed",
             "git grep y -- ':!*/src/*'"),
            ("search (nested src): git grep y -- ':!packages/api/src' — allowed",
             "git grep y -- ':!packages/api/src'"),
            ("search (nested src): grep -r y docs — allowed", "grep -r y docs"),
            ("search (nested src): grep -r y packages --include='*.md' — allowed",
             "grep -r api packages --include='*.md'"),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))

    def test_implementation_dirs(self):
        repo = self.marked({
            "CLAUDE.md": config_block(forge="github", implementation_dirs="lib, app"),
            "lib/core.py": "x = 1\n", "app/main.py": "y = 2\n",
            "src/notes.md": "an ordinary directory here\n", "docs/spec.md": "# spec\n"})
        for name, cmd, says in [
            ("search (implementation_dirs): grep -r x . denied, the message names the directory",
             "grep -r x .", "a recursive search that reaches lib/"),
            ("search (implementation_dirs): one listed directory excluded, the other reached",
             "grep -r x . --exclude-dir=lib", "a recursive search that reaches app/"),
            ("search (implementation_dirs): rg x -g '!lib' still reads app/",
             "rg x -g '!lib'", "a recursive search that reaches app/"),
        ]:
            with self.case(name):
                self.assertDenied(self.tool_in(repo, cmd), says)
        for name, cmd in [
            ("search (implementation_dirs): grep -r x src — an ordinary directory — allowed",
             "grep -r x src"),
            ("search (implementation_dirs): both listed directories excluded — allowed",
             "grep -r x . --exclude-dir=lib --exclude-dir=app"),
            ("search (implementation_dirs): git grep x -- ':!lib' ':!app' allowed",
             "git grep x -- ':!lib' ':!app'"),
            ("search (implementation_dirs): rg x docs allowed", "rg x docs"),
        ]:
            with self.case(name):
                self.assertAllowed(self.tool_in(repo, cmd))
