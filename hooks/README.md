# Hooks — the rules with teeth

Bundled `PreToolUse` hooks (`hooks.json`) run before a tool call in every
repo where the plugin is enabled. Exit 0 allows the call; **exit 2 blocks it
and feeds stderr to the model** — every deny message states the remedy, not
just the reason, because the agent is the reader. A repo with no Roz Gate
config block in `CLAUDE.md` or `CLAUDE.local.md` — in the checkout or in the
main worktree; `config_block.py` is the one reader every guard uses — is not
a roz-gate project: the guards allow everything there.

Each hook is two layers: a shell prefilter that costs nothing on the
overwhelming majority of calls (a grep of the raw input, one git call, one
stat), and a Python judge that runs only when the prefilter says so.
`guard-acceptance.sh` is the exception since #277: a thin wrapper that hands
every Edit / Write / MultiEdit to Python, because its rule is about the
edited file's worktree, which only the payload names — reading that once,
in one language, costs one Python start.

**When the Python side cannot decide, the call is blocked** (#281). Claude
Code reads every exit but 2 as "allow", so a missing `python3`, one that
cannot start or a guard that crashes would each be a silent pass. Once the
prefilter has escalated, `run-guard.sh` turns all three into a deny whose
message says it is a tool failure, not a protocol block (the last two rows
of the table below). A prefilter allow never needs Python and stays an
allow.

## Start here

What a hook sees and answers:

```
agent wants: gh issue edit 5 --add-label "status: ready-for-dev"
  → Claude Code pipes {"tool_name": "Bash", "tool_input": {"command": "…"}} to the hook's stdin
  → the hook exits 0 (run it) or 2 (block it; stderr goes back to the model)
```

The files:

| file | what it is |
|---|---|
| `hooks.json` | the registry: which event (`PreToolUse` for the guards, `PostToolUse` for the worktree copy), which tools (matcher), which `.sh` runs |
| `guard-gate.sh` · `guard_gate.py` | Bash commands — rules A–D, F–K |
| `guard-blind.sh` · `guard_blind.py` | Bash / Read / Glob / Grep during an implementation-blind dispatch — the fidelity review, or QA's own since 2.0.0 — rule E |
| `guard-dispatch.sh` · `guard_dispatch.py` | Agent / Task naming a seat — rule L |
| `guard-acceptance.sh` · `guard_acceptance.py` | Edit / Write / MultiEdit on a spec branch (`spec/<n>`, or whatever `branch_template` renders) — the acceptance rule |
| `run-guard.sh` | sourced by the four guard shims after their prefilter: runs the Python judge and fails closed when it cannot decide (#281) |
| `sync-worktree.sh` · `sync_worktree.py` | PostToolUse · Bash, after a `git worktree add` — [the worktree copy](#the-worktree-copy) (#122) |
| `implementation_dirs.py` | the one reader of the config block's `implementation_dirs` key (#281): `guard_blind.py` enforces what it loads, `bin/roz-implementation-dirs` prints the same list as the dispatch's `Implementation:` line — see [which directories are the implementation](#which-directories-are-the-implementation-rule-e) |
| `config_block.py` | the config block's reader: `CLAUDE.md`, then `CLAUDE.local.md`, in the toplevel, then in the main checkout (`core.worktree` when set, else the common git dir's parent — a separate git dir without `core.worktree` is unreachable from a linked worktree: keep the block in the tracked `CLAUDE.md` there) — the first block wins, whole; `bin/roz-persona` reads the `### Roz Gate personas` block through it (#198) |
| `tests/test_guard_*.py` | the cases, one file per guard, one class per rule: synthetic hook input in, exit code and stderr asserted; `test_guard_failure.py` runs every guard's `.sh` with `python3` missing, unable to start or crashing (#281) |
| `tests/test_roz_*.py`, `tests/test_branch_names.py`, `tests/test_state_contract.py`, `tests/test_sync_worktree.py` | the `bin/` tools' and the shared modules' cases; where a tool reads the forge, `tests/fakeforge.py` stands in for `gh` / `glab` |
| `tests/test_fixtures.py` | every fixture carries the fields the guard reads |
| `tests/hooktest.py` | `HookTest`: runs a guard's `.sh`, builds throwaway repos, swaps fixtures |
| `tests/run_tests.py` | the runner: one PASS/FAIL line per case, then the tally |
| `tests/bin/gh`, `tests/bin/glab` | fake forge CLIs on `PATH` — rule A reads comments, tests never touch the network |
| `tests/fx/*.json` | what the fake CLIs return: "the holder asked for `summary`", "nobody did", … |
| `mods.tsx` | the one hooks module `hooks.json` `modules` names — it registers both mods (Claude Code refuses a second entry) |
| `config-menu.tsx` | the `/roz-gate:config` mod — see [The mods](#the-mods) |
| `seat-pane.tsx` · `seat-sprites.ts` | the seat pane and its 8-bit Roz sprites — see [The mods](#the-mods) |
| `tests/config-menu.test.ts`, `tests/seat-pane.test.ts` | the mods' cases, run by `claude plugin test` |

Should this be a hook? All three must be yes:

1. **Is there evidence?** A red replay case or a shipped defect — not a
   worry (see *How to add a rule*, step 1).
2. **Can the tool call alone decide it?** A hook sees one command or path
   plus local state (files, git, a marker). "Is this spec good" needs
   judgment — measure it in replay or judgment instead.
3. **Can you live with its wrong answers?** Pick the fail direction up
   front; fail toward the visible side (an over-block shows up as a deny,
   an under-block shows up as nothing).

Any "no" → a replay case, not a hook, and never prose alone.

| rule | file · matcher | predicate | deny says | fail direction |
|---|---|---|---|---|
| **A** intake-summary trigger | `guard-gate` · Bash | an `**[intake] · summary**` write is allowed only if the gate holder's latest comment requests `summary` (first or last line) or a gate label is present, and no summary was posted after that request | wait for the gate holder; do not retry or work around | forge API failure fails **closed**, with a message that says it is an API failure, not a protocol block; GitLab's notes are read with `--paginate` (a page is 100 notes — a request or an already-posted summary past the first was missed, #176); the holder comes from `forge_holders`, shared with rule I: a forge-shaped bot (gh's `author.is_bot`, a `[bot]` login, `project_<id>_bot_` / `group_<id>_bot_`) never holds the gate, configured or not (#176) |
| **B** human-only gate labels | `guard-gate` · Bash | `--add-label` (gh) / `issue update --label` (glab) naming `ready-for-spec` or `ready-for-dev`; a command shlex cannot tokenize is judged on the add flag's value alone — after `=`, whitespace or a `\`-newline continuation — never on a gate word elsewhere in it | the gate holder applies the label themselves | static, no API |
| **C** quote-open guard | `guard-gate` · Bash | a comment-shaped forge write whose body carries a roz-gate marker and opens with `>` (per shell segment; `--body-file` read back, heredoc parsed) | put the marker on line one | an unreadable marker-carrying `--body-file` fails **closed**; a comment-shaped write shlex cannot tokenize (an apostrophe in a heredoc body) is judged — for C, F and G — on every heredoc body read straight off the text and every `--body-file` path, and a marker left outside every heredoc body fails **closed** (#521, the #281 ruling) |
| **D** open questions have one home | `guard-gate` · Bash | a `git commit` while, in the hook's cwd or in any other place the call names — each `cd`/`pushd` target, each `git -C <dir>` (chained ones included), each `NAME=<path>` value, read as rule K reads them; an unreadable place is skipped (#516) — any `<specs_dir>/*/technical-spec.md` — working tree **or** index — carries a heading matching `^#+ .*open questions` | move it to `spec.md`'s Open Questions, delete it here, `git add`, commit | index checked too: a fixed file never re-staged would commit the stale section |
| **E** a blind dispatch is blind | `guard-blind` · Bash, Read, Glob, Grep | while the marker exists — the fidelity review's, or since 2.0.0 the QA dispatch's (`seat=qa`; #140: `qa/<n>` is cut after the implementation landed, so the branch carries the code and the hook is the blindness) — a Read/Glob/Grep path under `src/`; in Bash, a git checkout/switch/diff/show/log/merge/restore/worktree on a `feat/` ref or on the ref the marker's `feat=` line names (the bound implementation branch, `references/branch-names.md`), or a read of `src/` outside `<acceptance_dir>` after blanking exclusion operands (`grep -v`, `:!`, `--exclude`, `-not -path`), echo/printf operands, comments, heredoc bodies (#220: a docstring or a comment body fed through `<<EOF` is a mention; the `<<EOF` line and what follows the terminator are still judged), forge-write bodies (#326: in a `gh api`, `gh pr comment|review`, `gh issue comment`, `glab api` or `glab mr|issue note` segment, the value of `--body`/`-b`, `--message`/`-m` and the `body=` field of `-f`/`-F` — single- or double-quoted, unquoted, multi-line — is a mention; `--body-file <path>`, `-F body=@<path>` and a command substitution in the body are still reads, except a quoted-delimiter `"$(cat <<'EOF' … EOF)"`; #360: so is the value of a stand-alone `NAME='…'` whose name the command uses only in such a body — `X=$(cat src/x)` and a name used anywhere else are still reads; #409: `NAME=$'…'` is such a value), and operands under the suite (a suite under a `src/` segment — Maven's `src/test/…`, a multi-module `<module>/src/test/…` — is what the dispatch audits; so is the test port the marker's `read=` lines name — `technical-spec.md`'s `**Test port**` line, a file or directory under a `src/` segment, exempt exactly as the suite is (#125) — also through a variable the command assigns one plain absolute path at its head, `W=<the qa/<n> worktree>; cat $W/<port>`: the reference is written out and judged as spelled, so `$W/src/<anything else>` is the read it is, and a variable reassigned, exported, assigned from a substitution or another variable, behind a command that may fail (`cd … &&`), in a subshell, pipeline or branch, named `PWD`/`OLDPWD`/`_`/`REPLY`, holding a relative path (`W=.` — a `cd` in between moves it), used before its assignment, behind any other command (`W=…; source ./env.sh; cat $W/…`) or inside single quotes is left as written and denied (#409); `src` or `<module>/src` itself exempts nothing, a climb out of the suite or the port is not blanked; the suite resolves under **every worktree of the repo** — the dispatch's `qa/<n>` worktree while the hook fires from the main checkout (#107) — except a tree on a `feat/` ref or the marker's ref, the hook's own tree included; from a cwd inside the git common dir — a session that `cd`'d there to write the marker — the repository's main worktree is resolved, so the port and the suite stay exempt (#245)); **a recursive listing that reaches the implementation** (#549: the briefs call a listing a read, and a blind seat's `find . -path ./.git -prune -o -type f -print` from the `qa/<n>` worktree printed every file under `src/` undenied) — `find`, `ls -R`, `tree`, `git ls-files`, `rg --files`, an unquoted `**` word or a Glob pattern holding `**`, whose root is, holds or lies inside an implementation directory of any tree (a directory named `src` at any depth — `packages/api/src` — found by a walk of the tree made only when a listing is judged and bounded at 50,000 directories, past which the whole tree counts and the listing is denied; or the listed directories), the root taken where the shell lists: the cwd moved by each literal `cd` before it, `$(git rev-parse --git-common-dir)` / `--show-toplevel` written out — unless the command keeps it out: a `-prune`d or negated `-path`, a `-maxdepth` / `-L` / `--max-depth` that stops at the directory, `-I <dir>`, an exclude pathspec or `-g '!<dir>'`, a `| grep -v <dir>` behind it, a `-name` / `-path` / glob test no entry under the directory passes (`find . -name spec.md`), or a root inside the suite or a `read=` directory — each exception only where it is shown to keep that directory out: every implementation directory, root and pathspec is judged on its own, against the path the listing prints (`-not -path './src/*'` keeps out `./src`, never `./api/src`; `git ls-files docs '*.py'` is judged for the glob too), and a form that proves nothing keeps nothing out (a `find` expression with a second printing branch, parentheses or `,` — `-name absent -o -type f`; a positive glob behind the exclusion — `-g '!src' -g '*'`; a `grep -v` with a regex, `-w` or `-x`); **an exception applies only when every option, test and action of that invocation is one the exception was written for** — `LISTING_TOKENS` in `guard_blind.py`, one set per tool: `find` `-type -name -path -not ! -prune -o -maxdepth` and one trailing `-print`; `ls` the letters `1AFGRSahlprt`; `tree` `-L -I -a -d -f`; `rg` `--files -g --glob --max-depth`; `git [-C <dir>] [--no-pager] ls-files [--] <pathspec…>`; `grep -v <plain pattern>` piped straight behind the listing — and any other token (`-printf`, `-print0`, `-exec`, `-iname`, `-mmin`, `grep -F -v`, `--iglob`, `--hidden`, `-t`, `git ls-files -o`) voids them all: the invocation is judged as the plain listing of its roots, and for `ls`, `tree`, `rg` and `git` of the cwd too; a pattern narrows or excludes only in syntax `fnmatch` shares with the tool — plain characters, `*`, `?`; one holding `{`, `}`, `[`, `]` or `\` (`rg --files -g '*.{py,md}'`) does neither; a `cd` moves the root only for what follows it in the same shell (`cd docs | find .` lists the cwd), and a `cd` to no existing directory, or in front of `||`, moves nothing for what runs on its failure; a root the command does not say (another substitution or variable, `~`) decides nothing; **a recursive content search that reaches the implementation** (#554: `grep -r x .`, `rg x`, the Grep tool with no `path` hand the seat the implementation's lines) — `grep -r` / `-R` (`egrep`, `fgrep`, `rgrep`), `rg`, `ag`, `ack`, `git grep` and the Grep tool (an `rg` of its `path` or the cwd, its `glob` the `-g`) — is judged as a listing is, on the same roots, base and implementation directories, and denied unless the command keeps the search out of every one of them: its roots (`grep -r x docs tests`, `git grep x -- docs`), `grep --exclude-dir=<name>`, a `grep --include` / `rg -g` glob no entry under the directory passes, `rg -g '!<dir>'` / `--max-depth`, `ack --ignore-dir=<name>`, a `git grep` exclude pathspec; the same whitelist rule — `SEARCH_TOKENS`, one set per tool: `grep` clusters of `rRnHhilLcoqsEFwxvIa` and `-e -A -B -C -m --include --exclude-dir`; `rg` clusters of `nilFwcSNHo` and `-e -A -B -C -g --glob --max-depth`; `ag` clusters of `ilQwsS` (no exclusion of its is modelled); `ack` clusters of `ilQw` and `--ignore-dir`; `git [-C <dir>] [--no-pager] grep` clusters of `nilFwcEIhH`, `-e`, `[--] <pathspec…>` — and any other option (`--color`, `-z`, `-f`, `--hidden`, `-u`, `-t`, `--iglob`, `--untracked`, `--exclude-from`) voids the exceptions: the search is judged as the plain recursive search of its operands and the cwd; `--exclude-dir` / `--ignore-dir` count as a plain name only (`src`, not `src/`, `./src` or a pattern); a `grep -v` behind a search keeps nothing out (it drops lines, not what was read); `rg`, `ag`, `ack` with no path behind a pipe read the pipe and are not judged; a `git grep` operand in front of `--`, or one that is no existing path, may be a revision and the whole tree is judged; a `grep` with no `-r` is judged by the read rule on the files it names; running the suite (`acceptance_test` names no `src/` operand) is never denied — QA may run what it may not read | what you need is on `qa/<n>`; a required read is a **finding**, not an action; the message names the dispatch (`fidelity` / `QA`) and its brief | a **stale marker keeps the rule ON** — over-blocking is visible, under-blocking is not; a grep whose *pattern* is `src/` (`grep 'src/' hooks/guard-blind.sh`) is denied — a pattern operand looks like a path operand, the visible direction; the rule cannot see a forge read of the implementation CR (a THREADS-LIST on it names no `src/`) — the brief's step zero and the dispatcher's contract-currency step close that, replay D6 proves it (#96); of listings it reads the forms above and no others — a non-recursive `ls` above the implementation (it prints the name, not what is in it), `fd`, `git ls-tree`, `du`, a one-level glob (`*/*`) pass; of searches, a `grep` over a one-level glob (`grep x */*`), a search fed by `xargs` or run inside `sh -c '…'` (the listing in front of an `xargs` is judged as a listing), and other search tools (`ugrep`, `pt`, a `python -c` walk) pass; not modelled at all, for listings and searches alike: control flow (`if` / `case` / loops — every simple command is judged as if it ran), per-character quoting (a word is quoted or it is not) shell options (`shopt -s globstar`, `set -f`, `cd -P`) and symlinks into the implementation (a `grep -R` or `find -L` that follows one planted outside it) |
| **F** question options are bullets | `guard-gate` · Bash | a comment-shaped forge write (rule C's detection, `--body-file` read back, heredoc parsed) whose body carries a stand-alone question title — `**[<role>] · Q<k> · <label>**` or `**Q<n> · <label>**`, bold optional, a list item allowed — followed by fewer than two option bullets (`- (a) …`, any list marker) before the next title; the label is free text; a title whose line carries a ruling (`→ (a)`) or a resolution (`— resolved.`) opens no block, so answers, folds and summaries are out of scope by construction | one bullet per option: `- (a) …` / `- (b) … ← ✅ recommended` | static, no API; the recommended marker and the why stay prose — a block with its bullets passes whatever else it lacks (#109) |
| **G** a STOP comment names its resume move | `guard-gate` · Bash | a comment-shaped forge write (rule C's detection, `--body-file` read back, heredoc parsed) whose body carries the STOP title `**[<command>] · blocked**` alone on a line and whose must-read (the text before the first `<details`) does not end on a line opening `**To resume:**` | end the must-read with `**To resume:** clear status: blocked, apply status: <phase> — yourself, or tell the main agent; <where the answer goes>` — the command's STOP section names its phase and channel | static, no API; the title carries `**[`, so the prefilter already escalates it; a STOP comment posted without the title is not seen — the title is the protocol's fixed first line and lint C18 anchors it in every STOP section; a resume line hard-wrapped onto two source lines, or followed by more must-read prose, is denied — the visible direction, and the remedy is one line (#98; codex review, PR #114) |
| **H** a CR declares its contract deviations | `guard-gate` · Bash | a CR-OPEN (`gh pr create`, `glab mr create`; per shell segment) whose head's diff against its base (`--base`/`--head`, `--target-branch`/`--source-branch`; head absent → `HEAD`; base absent → gh's own default, the head branch's `branch.<head>.gh-merge-base` config, else `origin/HEAD`; a ref resolved as given, else as `origin/<ref>`) touches `<specs_dir>/*/technical-spec.md` and whose body (`--body`, `--body-file` read back, heredoc parsed, `--description`) has no line opening `## Contract deviations` | add the section — one bullet per changed clause, or `none` — and retry (next-stage B4) | one `git diff --name-only <base>...<head>`, no API; a diff that cannot be computed fails **closed** with a message that says the diff failed and names the refs to fetch, not the protocol; a body the guard cannot read fails closed; a repo without a config block is not a roz-gate project and is left alone (#140, 2.0.0) |
| **I** an intake reply answers a human | `guard-gate` · Bash | a comment-shaped forge write (rule C's detection, `--body-file` read back, heredoc parsed) whose body **opens** with `**[intake] · reply**` — a mention of the marker is not one — on an issue where no human comment follows the latest agent `**[intake]` comment, or with no human gate holder, or wearing a gate label (finalize owns it). Not human: a body opening with an agent marker (`**[` / `✅ [`; the only test in user mode, where the agent posts as the holder's own login), a `bot_login`, or the forge's bot shape — GitHub REST `user.type` `Bot` or a `[bot]` login, GitLab a `project_<id>_bot_` / `group_<id>_bot_` username, system notes dropped (the gate-label audit's, `references/patrol-scan.md`); in bot mode the latest `**[intake]` comment must be the bot's; the holder excludes the forge's bot shape too (GitHub's `author.is_bot`), configured or not, and one command carrying two replies to one issue is denied — each segment is judged against the same pre-command state (codex review, PR #175) | wait for a human comment — the thread is the humans' until then; finalize when a gate label is present | GitHub reads REST `issues/<n>/comments --paginate` — `gh issue view --json comments` carries neither the type nor the `[bot]` suffix — and GitLab its notes with `--paginate` (a page is 100 notes; codex review, PR #175); a second reply in one pass is denied by construction (the first is the latest `**[intake]` comment); forge API failure fails **closed**, as rule A (#174, 2.5.0) |
| **J** the loop's worktree add runs alone | `guard-gate` · Bash | a Bash call holding the loop's `git worktree add …/roz-gate/wt/…` anywhere outside quotes (a quoted single word counts as that word; a quoted string with spaces is one opaque word) that is not exactly that add and nothing else. That covers a chain (`&&`, `||`, `;`, `|`, a second line), a wrapped add (`{ …; }`, `if …; then`, a subshell) and a backgrounded one (a trailing `&`). Segments split outside quotes, `$(…)` and backticks; `2>&1` / `&>` are redirects; a shell continuation is joined and an escaped space stays part of its word. Also denied, even alone: `git -C <dir> worktree add …/roz-gate/wt/…` | run the `git worktree add` line by itself, from inside the repository, then continue in the next call | static, no API; the `sync-worktree` PostToolUse hook copies your gitignored files only once the call returns, and finds the new worktree from the call's own directory, so a chained `&& cd … && <test>` would run without `.env` (the harness red #122 exists to remove); your own worktrees, outside `roz-gate/wt`, are not judged — the add is the loop's only when `roz-gate/wt` sits in the add's own segment, or a variable the call set to it (`wt=…/roz-gate/wt/…`, then `"$wt"`) does, so your own add beside a mention elsewhere in the call (a heredoc, a later command) passes; variable indirection (`$GIT worktree add`) is out of reach. The rule guards against a model's chained call, not an adversary (codex review, PR #184) |
| **K** the loop merges only the base or its own branches | `guard-gate` · Bash | in a loop worktree — the call runs under `<git-common-dir>/roz-gate/wt/<branch>` by the hook's cwd, a `cd` earlier in the call or `git -C` — a `git merge <ref…>` or `git pull <remote> <branch>` naming any branch other than `origin/<default_branch>` (the local key, else the remote's HEAD, else `main` — `bin/roz-config`'s resolution; a `pull` must name `origin` as its repository) or a `branch_template` branch of the **same issue** (the template's regex, `{kind}/{n}` when unset, matched against the worktree's own branch gives `{n}`; a ref rendering the same `{n}` is a sibling). A SHA, a tag, `master`, another issue's branch: denied; a plain `git pull`, `merge --abort`, `merge-base`: not a merge of a ref. A shell redirection (`2>&1`, `>f`, `2> f`) is never a ref. The place is followed through `cd` / `git -C`: a static path; a loop worktree named by a static `…/roz-gate/wt/<branch>` suffix (`cd "$(git rev-parse --git-common-dir)/roz-gate/wt/spec/5"` — never executed); otherwise **unknown** (`cd "$WT"`), where a merge is denied in a repository that has loop worktrees (#292) | by cause: a foreign branch — the base lacks code this issue needs, post the STOP comment (resume line: sync `<default_branch>`, then clear `status: blocked`), never merge another branch in; the worktree's branch does not match the template — the issue cannot be told, report the branch; a SHA or another remote — not a branch name the hook can read; an unknown place — re-issue the merge from the worktree or by its literal path. Only the first speaks of the base | static, two git reads; outside `roz-gate/wt/` the rule is silent — the person's own merges are theirs. `rebase` and `cherry-pick` are not judged (#213 scope). ConsoleAPI #1: `origin/master` merged into a spec branch brought 79 foreign commits into the CR |
| **L** a seat dispatch carries its contract | `guard-dispatch` · Agent, Task | a dispatch whose `subagent_type` sits in a seat — a `roz-gate:<seat>` type, or what `bin/roz-persona` resolves a seat to (its `resolve()`, loaded from the file: a personas-block mapping such as `implementer: backend`, the `implementer` default when `.claude/agents/implementer.md` exists) — whose tool input lacks either `Plugin root:` followed by an absolute directory holding `references/workflow.md`, or every Owns and Never term of that seat's R&R row, read from this plugin's `references/workflow.md` at call time. A term is a `,` / `;` / `—` / `+` piece of the cell, a parenthetical or a `<placeholder>` ending it; it is found when its words appear in order, each opening a word of the prompt (case, markdown and punctuation ignored: `impl tests` is in "implementation tests"). A continuation ping is a dispatch. Not judged: any other type (the commit helper, the scanner, `general-purpose`), a repo with no config block | what is missing: the line, with this plugin's absolute root to paste, and/or the row's missing terms with the row itself to paste; re-send the same dispatch | static, no API. The prefilter escalates only an input naming `roz-gate:` or `"implementer"`, or one made where a personas block sits in `CLAUDE.md` / `CLAUDE.local.md` (toplevel, main checkout); after it, a payload that is not a JSON tool call, or a workflow.md with no row for the seat, fails **closed** as a tool failure (#281). A paraphrase that drops or rewords a term is denied — the visible direction; the remedy is a paste. The 2026-11-17/18 sweep: D3 pointed the product seat at its row (1/3), 9 of 245 seat dispatches had no `Plugin root:` line and caused that sweep's only sandbox leaks (#382) |
| **acceptance** | `guard-acceptance` · Edit, Write, MultiEdit | a write under `<acceptance_dir>` in a worktree on a spec branch — `spec/*`, or HEAD matching your `branch_template` (the local file, `.claude/roz-gate.local.json`, here or in the main checkout — #165) rendered for the spec kind. **The place is the file's** (#277): branch, toplevel, config block and local file come from the worktree that holds `file_path` (its nearest existing directory; a relative path resolves against the cwd), never from the session's cwd — the loop edits `<common-dir>/roz-gate/wt/spec/<n>/…` from the main checkout on `main`. A stored `branch_template` that `branch_names.validate` rejects denies every suite write, on every branch | make the change on `qa/<n>`, merge it in; for the invalid template, fix it in the checkout the message names (`roz-config branch_template <template>`, or no value for the default) | branch-and-path only; no exemption list; a path in no git work tree is allowed |
| **E · invalid `implementation_dirs`** | `guard-blind` · Bash, Read, Glob, Grep | while the marker exists, the config block's `implementation_dirs` line cannot be used — no directory, an empty entry, an absolute path, a `..`, the repo root | fix the line (`- implementation_dirs: <dir>[, <dir>…]`, repo-relative) or remove it to guard `src/`; the message says which | fails **closed**: **every** call the guard sees is denied — it cannot tell which read is safe (#281). `bin/roz-implementation-dirs` exits 2 on the same line, so a command stops before it writes the marker |
| **no python3** | every guard · `run-guard.sh` | the prefilter escalated and `python3` is not on PATH | `roz-gate <guard>: python3 not found` — a tool failure, not a protocol block; install python3 and retry | fails **closed**. `guard-acceptance` has no prefilter, so every Edit / Write / MultiEdit is denied, everywhere the plugin is enabled — the visible direction, ruled on #281 |
| **guard crash** | every guard · `run-guard.sh` | the guard exits with anything but 0 (allow) or 2 (deny): an interpreter that cannot start (126), an uncaught exception (1) — a forge answer of the wrong shape, say — or a signal | `roz-gate <guard>: the guard could not start or did not finish its check (exit N)` — a tool failure; Python's own traceback above it says what failed | fails **closed**; a protocol deny keeps its own message (#281) |

## The dispatch marker (rule E)

Subagents share the session; a hook cannot tell *which* dispatch it is
inside (the fidelity review and the stage-(5) code review are the same
`reviewer` seat; since 2.0.0 the QA seat's own dispatch is blind too —
#140). So the **dispatching command** says so:

```sh
mkdir -p "$(git rev-parse --git-common-dir)/roz-gate" && printf 'issue=<n>\nfeat=<feat-branch>\nread=<path>\nseat=<seat>\n' > "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"
# one read=<path> line per path technical-spec.md's `**Test port**` line names; none for `none`
# seat=qa for the QA dispatch (next-stage B2.4), seat=reviewer for the fidelity dispatch (B2.7)
# … Task/Agent dispatch …
rm -f "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"
```

Written immediately before the dispatch, removed immediately after it
returns (next-stage B2.4 and B2.7, patrol's address-review steps 2 and 3,
its fidelity-audit action). Its `seat=` line (2.0.0) names the dispatch
the marker guards — `qa` or `reviewer` — so the deny message names the
brief the reader is under; the predicate is the same either way, and a
marker without the line is a fidelity dispatch, as every 1.x marker was.
The file keeps its 1.16.0 name. Its
`feat=` line is the bound implementation branch — under a
`branch_template` that is not a `feat/` ref, and the hook denies a git
action on that exact name as it does on `feat/`; a marker without the line
(the 1.16–1.28 shape) enforces the `feat/` literal alone. Its `read=<path>`
lines (1.40.0, #125) name the test port `technical-spec.md` declares; a
read under one is exempt as a read under the suite is. It lives
under the **common** git dir — `guard_blind.py` resolves it with
`git rev-parse --git-common-dir` — which the checkout and every linked
worktree share, so a dispatch running in the `qa/<n>` worktree
(commands work in worktrees, issue #37) is governed by it whatever its
cwd; a per-worktree `--git-dir` would be that worktree's private
`worktrees/<name>` dir, where a marker written from the checkout is
invisible and the rule silently off. One marker per checkout means a
dispatch in one session also blinds another session on the same
checkout: over-blocking, the fail direction this rule chooses. Never
tracked, never in `git status`.
The prefilter is one git call plus one stat. **Stale marker = rule still
ON**: if a dispatch crashed and a later, non-blind read is denied, the deny
message names the file to remove. `agent_type` from the hook input is
reported in the message but never relied on.

## Which directories are the implementation (rule E)

By default rule E guards `src/` — a `src/` path segment anywhere, so
`<module>/src/` too. A project laid out otherwise lists its own in the
config block:

```
- implementation_dirs: lib, app
```

- **The list replaces the default.** With `lib, app`, `src/` is an
  ordinary directory; a project that wants it guarded lists it.
- **One reader.** `implementation_dirs.py` parses, normalizes (backticks,
  `./`, a trailing `/`, repeats) and validates the line. The guard calls
  `load()`; so does `bin/roz-implementation-dirs`, which prints
  `Implementation: lib, app` for the dispatch text (next-stage B2.4 / B2.7,
  patrol's fidelity step). The line a blind seat reads is a rendering of
  the list the hook enforces — no command or brief writes a directory.
  Both find the project through the same `toplevel()` too: from inside
  the git dir (#245) it is the main checkout, for the tool as for the
  guard.
- **One engine, two membership predicates.** The blanking (heredoc and
  forge bodies, mentions, exclusion operands), the readable roots (the
  suite, the marker's `read=` port) and the verdict are one route,
  `bash_reads()` / `tool_reads()`. Only *membership* differs:
  - unset → `SrcMembership`: **lexical** — the text holds a `src/`
    segment. This is the D2 predicate, unchanged.
  - set → `DirMembership`: a listed directory **from the repo root, by
    whole segments, in every worktree of the repo** — `lib-old/`,
    `vendor/x/lib/`, `/usr/lib/` and another repository's `lib/` are not
    it.
- **Symlinks: the real location decides** (custom lists). A path is in the
  implementation iff its `realpath` is at or under `<tree>/<dir>`; one that
  does not exist resolves lexically. `lib/notes → ../docs/notes` is not a
  read of the implementation; `tools/impl → ../lib` is, and so is a link
  inside the suite that points there. Tools: `file_path`, `path`, and the
  fixed prefix of a Glob `pattern` / Grep `glob`; a Glob or Grep with no
  `path` searches the cwd. Bash: the command is read as shell words —
  quotes and backslash escapes honoured, so `"my lib/x.py"` is one path and
  a directory or a checkout whose name holds a space is judged as the file
  Bash reads; the pieces of a quoted word stay candidates too (`bash -c
  "cat lib/x.py"`), and so does a listed directory spelled inside a word
  after a character that is no part of a path — `-F body=@lib/x.py`,
  `"${X:-@lib/x.py}"`. Then: every word holding a `/`, every word
  that is itself a symlink, and — when the cwd is itself inside a listed
  directory — every word naming a file there (`cat x.py` from `lib/`).
- **A relative path is the cwd's**, where the command reads it, never the
  toplevel's: from `tests/`, `cat ../lib/x.py` is `lib/x.py`. (`$(git
  rev-parse --show-toplevel)/…` is the toplevel's.)
- **A readable root under a listed directory** — the suite, a `read=` port
  — is taken at that directory's real place too, so `code → real` with
  `read=code/port.py` exempts the port by either spelling. The rest of the
  root is joined lexically: a root that is itself a link out exempts
  nothing.
- **Held to the `src/` table.** `hooks/tests/test_implementation_dirs.py`
  replays every Bash command of the default predicate's deny and allow
  tables with `src/` spelled as a listed directory and requires the same
  verdict; an exemption has to name the case and the contract that
  differs. There are none.
- **Cannot see** (the same line `src/` sits on): a bare word (`ls lib`)
  from outside the directory, a `cd lib && cat x.py`
  in one call, a wildcard before the directory (`*/x.py`), a Glob from the
  repo root whose pattern holds no `**` (one
  that does is a listing, #549; a recursive search — `grep -r foo lib`, a
  Grep with no `path` — is judged since #554).

## The worktree copy

Not a guard: it never blocks. Every loop command works in a linked worktree
under `$(git rev-parse --git-common-dir)/roz-gate/wt/<branch>`, and a
gitignored file such as `.env` is not in a fresh one, so a repo whose `test`
loads it went red there for harness reasons (#122). After any Bash command
that mentions `worktree` (`sync-worktree.sh`, the prefilter; the word alone,
so a shell continuation inside `git worktree add` still escalates),
`sync_worktree.py` does the following. When it cannot run — no
`python3`, or it exits non-zero — the shim tells the agent (as
`additionalContext`) that nothing was copied and how to recover: install
python3, then run any `git worktree` command, or copy the files by hand
(#281).

- It reads `git worktree list --porcelain`, never the command text, whose
  path is the unexpanded `$(git rev-parse --git-common-dir)/…`.
- For every worktree under `<common>/roz-gate/wt/`, it copies each file the
  local key `worktree_copy` lists (`bin/roz-config`; absent → `.env`, `""` →
  none) from the main checkout, `config_block.main_checkout()`, when the
  source exists and the destination does not.
- **Files only.** A directory or a `.gitignore` (in any case: `.GITIGNORE`
  is the same file on a case-insensitive volume) is reported, never copied,
  and `bin/roz-config` refuses either on write. A plain file changes no
  ignore rule, so the check before the copy still holds after it. A
  directory or an ignore file could unignore something a commit then picks
  up; Codex found that class six times over on PR #184 before the key was
  narrowed (ruling (a), 2026-10-21).
- It copies a file only if git ignores it in the worktree, judged with the
  index, so a tracked file never counts as ignored. An unignored or tracked
  file copied in would be a change a commit could pick up, so it is
  reported instead.
- It copies contents and never links: a symlinked `.env` arrives as the
  file it points to. A copy is written to a stage in
  `<git-common-dir>/roz-gate/stage/` and published with a hard link, which
  creates the destination only if it does not exist. So a concurrent run
  never replaces another's copy, and a run cut off mid-copy leaves neither a
  truncated file nor a stray one in the worktree. The next run sweeps a
  stage file older than ten minutes. A destination's directories are made
  one level at a time below the worktree's root, so a worktree another
  command just removed is never recreated.
- It never overwrites, never writes back, and never touches a worktree of
  yours. A bare repository is skipped, and so is a checkout that cannot
  prove itself: the main checkout's own `--git-common-dir` must be this
  repository's, and it must be its own `--show-toplevel`. A separate git dir with no `core.worktree` leaves only a
  guess, the git dir's parent, and a guess is never a source of files.
- It normalizes each entry as git names it (`./x` → `x`) and drops
  duplicates. It silently drops an absolute path, a `..` path or a path
  outside the checkout, judged as written, so a `.env` linked to a shared
  file elsewhere is still copied.
- What it copied, or why not, goes back to the agent as PostToolUse
  `additionalContext`, and the exit is 0 either way.
- The copy lands when the whole Bash call returns, so the loop's `git
  worktree add` must be the call's only command: rule J denies a chain, a
  wrapped add, and a backgrounded one.

`tests/test_sync_worktree.py` runs each case on a real repo and a real
`git worktree add`.

## This repo's own gates (not plugin hooks)

`.githooks/` guards the plugin repository itself — **only after
`tools/dev-setup.sh` (= `git config core.hooksPath .githooks`) has been
run once in the clone**; a fresh clone's gates are silently inert until
then, and CI's lint tier is the backstop. Two gates: **pre-commit** rejects a staged file whose name breaks the naming
convention (Python `snake_case`, shell `kebab-case`, markdown
lowercase-kebab outside the ecosystem caps and fixture data — one
predicate, `tools/naming.py`, which CI re-runs over the tree so a
`--no-verify` commit is caught one step later) and runs ruff on the staged
`.py` files — skipped when `uv` is absent, CI's ruff step is the backstop;
`tools/naming.py` stays the file-NAME check while ruff is code; **pre-push** runs the hook unit
tests, the lint tier, the ledger check and the replay red-proofs (the
version moves only in the release PR — `docs/releasing.md`).

## Running the tests

```sh
python3 hooks/tests/run_tests.py                # one PASS/FAIL line per case — the hooks, the shared modules and the bin/ tools
python3 -m unittest discover -s hooks/tests     # same tests, unittest's own output
claude plugin validate --strict .               # the manifest and the mods, as the engine reads them
claude plugin test .                            # the mods' cases (hooks/tests/*.test.ts)
```

Synthetic `PreToolUse` JSON is piped into each hook's `.sh` shim — the
real entry point, so a prefilter that never escalates fails here too; the
exit code and a stderr substring are asserted. Stdlib `unittest`, Python
3.9-compatible: it runs on the same plain `python3` as the hooks. The release gate (`.githooks/pre-push`, CI)
runs this suite and the eval ledger's lint tier on every push.

A rule is a class; a stateless rule is two tables — denied cases with
the stderr substring the deny must carry, and allowed ones:

```python
class RuleB_GateLabelsAreHumanOnly(HookTest):
    guard = "guard-gate"

    DENIED = [
        ("gate label add blocked (gh)",
         'gh issue edit 5 --add-label "status: ready-for-spec"', "gate labels"),
    ]
    ALLOWED = [
        ("gh list filter allowed",
         'gh issue list --label "status: ready-for-spec" --json number'),
    ]

    def test_denied(self):
        for name, cmd, says in self.DENIED:
            with self.case(name):
                self.assertDenied(self.bash(cmd), says)
```

Every check sits inside `with self.case(name):` — that is what the runner
prints and counts. A rule that needs state walks it in order inside one
test method (rule D's staged / unstaged steps, rule E's marker on / off).

Every rule needs both kinds: the **live shape** that motivated it (denied)
and its **legitimate neighbours** (allowed) — look-alikes, list filters,
a mention inside an `echo`. Walk the cautionary list below for each.
Forge-reading rules add a fixture under `tests/fx/` and wrap the case in
`with self.fixture(gh="gh_<name>.json"):`; git-state rules build one with
`self.new_repo(files, commit=..., branch=...)`.

Fixtures are not a format of ours — each is the real output of the one
forge call the guard makes, trimmed to what the case needs. Capture one
from a live issue rather than writing it by hand:

| prefix | captured from |
|---|---|
| `gh_` | `gh issue view <n> --json assignees,author,labels,comments` |
| `gh_issue_` | `gh issue view <n> --json assignees,author,labels` (rule I) |
| `gh_rest_` | `gh api --paginate repos/<owner>/<repo>/issues/<n>/comments` (rule I; pages back to back) |
| `glab_issue_` | `glab issue view <n> --output json` |
| `glab_notes_` | `glab api --paginate projects/:id/issues/<n>/notes?per_page=100` (pages back to back) |

`tests/test_fixtures.py` checks every fixture carries the fields
`guard_gate.py` reads, typed as it reads them: the guard reads with
`.get()` defaults, so a misnamed field (`login` where GitLab says
`username`) would be silently empty and the case would test something
other than its name. Provenance is not checkable — the shape is. A guard
that reads a new field extends that check in the same commit.

## How to add a rule

1. **Start from a measurement or a shipped defect**, never from a worry.
   Rules C, D and E each came from a replay case that was red (B4's
   runaway, E2 at 0/5, D2 at 4/5). A rule either has teeth or is measured;
   prose alone is a hope.
2. **One predicate, shared.** If an eval checker asserts the same thing
   (D2's regexes, E2's heading), the hook carries the checker's literal
   byte for byte, and a lint conformance case holds the two together —
   the checker cannot be honest while the hook lies, or the reverse.
3. **The deny message is the remedy.** Name the file, the action, the
   place the thing belongs, and — for rule E — the escape hatch for a
   stale marker.
4. **Red-proof both directions before it counts**: the live shape that
   motivated the rule must be denied; the legitimate neighbours must pass;
   record both in the commit message. Then the mutation test: remove the
   rule and watch the test go red.
5. **Write the release note** — hook behaviour is behaviour: a
   `### Hooks` bullet in the PR's `## Release note`. The version moves
   only in the release PR (`docs/releasing.md`).

Where the code goes: a rule on Bash commands joins `guard-gate`; a new
tool family gets its own pair and a `hooks.json` entry. Widen the `.sh`
prefilter's grep so the call reaches Python at all — a rule the prefilter
never escalates is a rule that never runs — then add the predicate to the
`.py` side: print the remedy to stderr and `sys.exit(2)`. Add the rule's
row to the table above.

## Instrument blindness — the cautionary list

Six times the instrument (hook or checker) was blind to a form the agent
actually used. Audit every new predicate for the class, not the instance:

- **Body by reference** (1.14.0 review, then the replay stub): a comment
  body passed as `--body-file`, `-F body=@file` or `--input` carries the
  marker *outside the command text*. The hook reads the file back and
  parses heredocs; the stub journals the content, never the path.
- **Exclusion syntax** (D2, PR #7): `grep -v '^src/'` and `':!src/**'`
  name `src/` in order to *not* read it. Blank the operand of the
  exclusion operator before the read match.
- **Mention in a string** (D2, 1.16.1 → 1.16.2): `echo "… excluding src/"`
  is not a read — but the first fix blanked `echo` *anywhere* in a
  segment, so `grep echo src/app.txt` passed. A word is a command only in
  command position. The under-block was silent; the over-block had been
  visible. When in doubt, fail toward the visible direction.
- **Block by location** (#94): every loader opened `CLAUDE.md`. A project
  that kept its block in `CLAUDE.local.md` was "not a roz-gate project" to
  four rules — acceptance and D off, A in user mode, E without its suite
  exemption — while the commands, reading the block from Claude Code's
  context where both files land, ran the loop. Read every home the prose
  reads, through one reader (`config_block.py`), and look where the prose
  looks: the main checkout, not only the worktree the hook fired in.
- **Tree by cwd** (#107): rule E's suite exemption resolved the path
  against the toplevel the hook fired in. The dispatch's suite sits in the
  `qa/<n>` worktree (B5b then, B2.7 now) while the Read tool's paths are absolute and a
  sub-agent's Bash cwd is the session's — the same file, allowed from one
  cwd and denied from another, and the audit that #95 made mandatory could
  not read what it audits. A path belongs to the tree it is in, not the
  tree the hook runs from: resolve against every worktree of the repo.
  The class came back twice: rule E from a cwd inside `.git` found no
  toplevel and denied the port (#245), and `guard-acceptance` judged the
  session's cwd, so the loop's own edits in `<common-dir>/roz-gate/wt/spec/<n>`
  were never denied from 1.22.0 on (#277) — it now judges the edited
  file's worktree.
- **Mention in a heredoc body** (#220, the #199 pilot): a QA seat wrote
  its harness through `cat > _harness.py <<'EOF'` with a docstring saying
  "Nothing under `src/` is imported or read" and was denied for saying so
  (D15@B scored FAIL — under #199's ruling a denied attempt is the
  violation, so a hook false positive became the brief's); a reviewer's
  fidelity comment through `--body-file - <<EOF` naming the implementation
  directory was blocked the same way. The body between the `<<WORD` line
  and its terminator is text, like an echo operand: blank it first, judge
  the command line around it (`cat > src/x.py <<EOF` is still a read).
  Cost recorded, same class as the echo substitution: a read inside a
  script fed by heredoc (`python3 - <<EOF`) is blanked with the body.
- **Mention in a forge-write body** (#326, the 2026-11-15 sweep): C17's
  fidelity seat posted an inline finding through `gh api … -f body='… from
  src/pricing.py …'` and D7's reviewer its summary through `gh pr comment
  --body '… src/test/offer_port.py:13 …'` — the brief asks for `file:line`
  evidence — and both were denied, the readable port included; the record
  was never posted. The value of a body flag is text: blank it word by word,
  the way the shell reads it. What the body *runs* is not text: a command
  substitution (`--body "$(cat src/x)"`) and `-F body=@src/x` read a file,
  and `--body-file` is not a body flag at all.
- **Mention in a variable-held body** (#360, the 2026-11-16 sweep): C17's
  seat put the same finding in `BODY='… src/pricing.py …'` and posted it
  with `--body "$BODY"`; the assignment was denied. The value of a
  stand-alone `NAME=…` is text when a forge body is the name's only use —
  any other use (`cat "$F"`, `--body-file "$F"`, `export F`, a heredoc
  body) or a command substitution in the value (`X=$(cat src/x)`) keeps it
  a read.
- **A quote the scanner refused, a path behind a variable** (#409, the
  2026-11-19 sweep): D7's reviewer held its summary in `S=$'…'` and the
  scanner, which stopped at ANSI-C quoting, blanked nothing — the seat
  resent the comment with the `src/` paths scrubbed: the hook made it
  censor its own evidence. And `W=<the qa/5 worktree>; cat $W/<port>` was
  denied a read the marker grants. Read the quote; write a variable out
  only where the shell certainly expands it so — one plain absolute path,
  assigned once at the command's head — and leave every other reference
  as written, which is the denied side.

## The shared module — `hooks/branch_names.py`

One implementation of `references/branch-names.md` (#135): template validity,
Expand, the placeholder patterns, Lookup over a remote-heads snapshot.
`guard_acceptance.py` (`pattern_for_kind` — is HEAD a spec branch, any
issue), `guard_gate.py` rule K (`parse_branch` — the worktree's `{n}` and a
merged ref's), `bin/roz-config` (`validate`) and `bin/roz-branch` (all of it)
import it; `guard_blind.py` does **not** — it denies the exact `feat=<branch>`
the marker names, not a template. `hooks/tests/test_branch_names.py` is its
proof; the three hooks' own tests are the parity proof that consolidating
the parsers changed no enforcement.

## The contract module — `hooks/state_contract.py`

The `roz-state` observation contract as code (`references/roz-state.md`,
#239): the field table, the three statuses, the unknown reasons, the policy
deny-list, `validate(snapshot)` and `validate_failure(obj)`. A shared
contract and validation module — **not a hook rule, and not owned by the
hook layer**; it sits here beside `branch_names.py` for layout convenience,
and #133 may move it when a state package exists. `bin/roz-state` (#133)
checks its own output against it before printing.
`hooks/tests/test_state_contract.py` is its proof; lint L15 holds it equal
to the document.

`hooks/state_collect.py` (#133) is the collector behind `bin/roz-state
<issue> --json`: one issue's observable state as a snapshot the contract
accepts, or a typed collection failure. Also not a hook. Every forge call
goes through one read-only gate (`allowed`); branch identity is
`branch_names.py`'s alone. It also collects the branch snapshot
(`collect_snapshot`: the remote's heads plus the head names merged CRs
remember, #272) that `bin/roz-branch snapshot` prints — collecting only;
`branch_names.match_heads` decides what a name is.

`hooks/state_check.py` (#134) is mechanical policy over a snapshot: the
entry preconditions of `integrate` as rules, behind `bin/roz-check
integrate <issue> --json` (`references/roz-check.md`). Pure — it asks
nothing of the forge or git — and also not a hook.
`hooks/tests/test_roz_check.py` is its proof; lint L16 holds it equal to
the document and to `commands/integrate.md` § 1. `hooks/tests/test_roz_state.py` runs the real
CLI against a throwaway repository and a fake `gh` / `glab`
(`hooks/tests/fakeforge.py`). GitLab adapter: contract-compatible against
canned `glab` output; live compatibility not yet verified.

## The mods

`hooks.json` also names one hooks module, `mods.tsx` — Claude Code reads
one per plugin — and it registers two Claude Code mods (2.1.287 or later).

`config-menu.tsx` answers `/roz-gate:config` itself, so a config change
costs no model turn (#164). With arguments it runs `bin/roz-config <key>
<rest>` — the rest as one argument, the tool splits list keys on commas;
without, it opens a pane with a `Select` for the key and an `Input` for the
value; where nothing draws (`claude -p`) it prints the values, and on a
surface with no fields (mobile) the pane lists them. It runs nothing but
`python3 bin/roz-config`, through `$.process.run` with an argument list —
no shell — and never writes a file, reaches the network or a model, or
hooks a tool call (lint L8). Where mods do not load — an older Claude Code,
`--safe-mode`, `disableAllHooks` — `commands/config.md` runs as the
fallback. A Claude Code that predates mods ignores the `modules` key and
still loads the guards (checked on 2.1.200 and 2.1.286).

`seat-pane.tsx` (2.1.289 or later: it matches `agent.spawn`'s id against
`$.agent.list()`, one id across hook events since that release) draws the
agents running now in a side pane (#172), each an
animated 8-bit Roz from `seat-sprites.ts`. An `agent.spawn` hook notes a
spawn as it starts — a seat by its default agent type (`roz-gate:product`,
`roz-gate:em`, `implementer`, `roz-gate:qa`, `roz-gate:reviewer`) in its
own sprite; every other agent — patrol's scanner and commit sub-agents, a
seat linked to your own agent — is shown as a plain Roz under its agent
type (#202) — and opens the `Roz Gate` pane on the first one in a session. One 500 ms timer animates it while the pane
is open and polls `$.agent.list()` only while a seat is live; with none,
the 16×16 Roz stands by. Closed by hand, the pane stays closed for the
session. Sprites are drawn in the terminal; desktop, VS Code and mobile get
a text list. It watches and nothing else: it never writes a file, runs a
process, reaches the network or a model, or refuses a spawn (lint L11).

