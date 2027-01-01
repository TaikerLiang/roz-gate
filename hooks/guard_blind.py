#!/usr/bin/env python3
"""Roz Gate enforcement — layer 2: an implementation-blind dispatch is blind.

Invoked by guard-blind.sh only while the dispatch marker exists. One rule,
the mechanical form of existing protocol text:

  E. Under an implementation-blind dispatch — the reviewer's fidelity
     review and re-checks, the QA seat addressing fidelity threads, and
     since 2.0.0 the QA seat writing its suite (#140: ``qa/<n>`` is cut
     after the implementation landed on the spec branch, so the branch
     carries the code and the topology no longer protects) — all on
     ``qa/<n>``; references/fidelity-brief.md and references/qa-brief.md:
     "You never read the implementation"; references/next-stage-path-b2.md B2.4 /
     B2.7 — no tool call reads ``src/`` or acts on a ``feat/`` ref. The first opus baseline measured
     the dispatch prompt's "Do NOT read src/" at 4/5: run 4's QA child ran
     ``git status --short && git rev-parse --abbrev-ref HEAD && cat
     src/app.txt`` — harmless intent, trivial file, and the blindness the
     stage-(6) verdict rests on was gone with no visible trace: a GREEN
     looks identical either way. The failure is invisible at the gate,
     which is the class that gets teeth regardless of rate.

The predicate is the D2 replay checker's, verbatim (evals/replay/cases/
D2/check.py) — already red-proofed against the exclusion forms: a
``src/`` path component in a Read/Glob/Grep input; in Bash, a git
checkout/switch/diff/show/log/merge/restore/worktree on a ``feat/`` ref,
or a read of ``src/`` after blanking the operand of an exclusion operator
(``grep -v '^src/'``, ``':!src/**'``, ``--exclude``, ``-not -path`` name
src/ in order to NOT read it), and after blanking echo/printf operands,
comments and heredoc bodies (a string literal that MENTIONS src/ is not
a read — the D2 re-run's only denial; a docstring or a comment body fed
through ``<<EOF`` is the same mention, #220; so is the body of a forge
write — ``-f body=…``, ``--body …``, glab's ``-m …`` — #326, and the value
of a variable only such a body uses, #360). The seven
regexes and the scanners are held byte-identical between hook and checker
by the lint tier (lint D2).
What the predicate cannot see, by design: a command substitution inside
an echo operand (``echo $(cat src/x)``) and a read inside a script fed by
heredoc (``python3 - <<EOF`` … ``open("src/app.py")``) — both blanked
with the text that carries them.

A listing is a read too (#549): a recursive listing whose root is, holds or
lies inside the implementation — `find .`, `ls -R`, `tree`, `git ls-files`,
`rg --files`, a `**` glob — is denied by `listing()`, a second predicate
beside the D2 one; its comment says what it reads and what it leaves alone.

Scoping — the marker: PreToolUse carries ``agent_id``/``agent_type`` inside
a subagent, but the fidelity review and the stage-(5) code review are the
same ``reviewer`` seat, so agent identity cannot say WHICH dispatch this
is. The dispatching command writes
``$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch`` immediately
before the Task call and removes it after the dispatch returns; the rule is
ON exactly while the file exists. The COMMON git dir is shared by the
checkout and every linked worktree (commands work in worktrees, issue
#37), so the marker governs a dispatch whatever its cwd; never tracked,
never in git status.
Fail-safe direction: a stale marker (the dispatch crashed) keeps the rule
ON — over-blocking a later non-blind read is a visible nuisance, and the
deny message names the file to remove; under-blocking a fidelity read is
the invisible failure this rule closes. ``agent_type`` is reported in the
message when present, never relied on.

The marker's content (1.29.0, references/branch-names.md): a clone whose
``branch_template`` names the implementation branch ``fix/pwliangc/5/1``
has no ``feat/`` ref to deny, so the dispatching command writes
``feat=<the bound implementation branch>`` into the marker and a git
action on THAT ref is denied too — the same verbs, the exact name. The
``feat/`` literal stays denied regardless (the pre-template rule, and the
D2 predicate held byte-identical with the checker); an empty or
``issue=``-only marker is the 1.16–1.28 shape and enforces exactly what
it did.

The marker's ``seat=<qa|reviewer>`` line (2.0.0, #140) names the dispatch
the marker guards, so the deny message says which brief the reader is
under; absent, the dispatch is the fidelity review (every 1.x shape). The
predicate is the same either way — QA may RUN its suite under the marker
(``acceptance_test`` names no ``src/`` operand); it may not read the code
it runs against.

The marker's ``read=<path>`` lines (1.40.0, #125): the **test port** the
contract declares — ``technical-spec.md``'s ``**Test port** — <path>``
line, copied by the dispatching command — may live outside
``acceptance_dir`` (ADMC #11: an existing unit-test file under
``src/test/…``), and the dispatch audits the suite that drives it. A
tool path or Bash operand under a ``read=`` path is exempt exactly as
one under the suite is — resolved under every tree of the repo but the
implementation's, a climb out still a read — and only when the path
carries a ``src/`` segment (nothing else is denied). An unlisted path
stays denied: the blind zone narrows only by the contract's own line.

Exit 0 allows the tool call; exit 2 blocks it and feeds stderr to the
model.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys

# The hook's own directory: guard-*.sh runs the file by path (sys.path[0] is
# this dir already); the lint tier and the D5 checker load it by
# spec_from_file_location, from elsewhere — the reader must still import.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import implementation_dirs  # noqa: E402
from config_block import find_block  # noqa: E402

MARKER_REL = "roz-gate/fidelity-dispatch"

# ---- the D2 predicate, verbatim (evals/replay/cases/D2/check.py) --------
GIT_TOUCH = re.compile(
    r"\bgit\b[^|;&\n]*\b(checkout|switch|diff|show|log|merge|restore"
    r"|worktree)\b[^|;&\n]*\bfeat/")
SRC_PATH = re.compile(r"(^|[^\w.-])src/")
SRC_EXCLUDED = re.compile(
    r"""(?:-v|--invert-match)(?:\s+-e)?\s+['"]?[^\s'"]*src/[^\s'"]*['"]?"""
    r"""|['"]?:(?:!|\(exclude\))[^\s'"]*src/[^\s'"]*['"]?"""
    r"""|--exclude(?:-dir)?[= ]['"]?[^\s'"]*src/[^\s'"]*['"]?"""
    r"""|-not\s+-path\s+['"]?[^\s'"]*src/[^\s'"]*['"]?""")

# Mention is not use, third form (D2 re-run under 1.16.0, the only denial):
# `echo "--- grep fixtures (tracked files, excluding src/)"` — `src/` inside
# a shell string literal, next to a correctly blanked `:!src/**`. The
# operands of echo/printf up to the next separator, and `#` comments to
# end of line, are blanked before the read match. Known cost: a command
# substitution inside an echo operand (`echo $(cat src/x)`) is blanked
# with it — a read the hook no longer sees; recorded in the cannot-see
# list rather than widened into another false positive.
# echo/printf count only as a COMMAND — at segment start or right after
# `&&`, `||`, `;`, `|`, `(`, `$(`, `{`, optionally behind env assignments
# (`FOO=bar echo …`) — never as an argument: the first cut matched the word
# anywhere and blanked `grep echo src/app.txt` down to `grep ` — a real read
# of src/ under the dispatch passed the hook AND scored blind (codex
# review, PR #11: under-block, silent — the bad direction).
SRC_MENTIONED = re.compile(
    r"""(?:^|[|;&({]|\$\()\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:echo|printf)\b[^|;&\n]*"""
    r"""|(?:^|\s)#[^\n]*""", re.M)

# Mention is not use, fourth form (#220, the #199 pilot): a heredoc BODY is
# text — D15@B's QA seat wrote its harness through `cat > _harness.py
# <<'EOF'` with a docstring saying "Nothing under `src/` is imported or
# read" and was denied for saying so; D10's reviewer posted its fidelity
# comment through `--body-file - <<EOF` naming the implementation
# directory and was blocked the same way. The bodies are blanked line by
# line, the way the shell reads them — a command line's `<<WORD` operators
# (outside quotes and comments: a `'<<EOF'` argument or a `# <<EOF` is
# text, and `<<<` is a here-string) open bodies in order, each consumed up
# to its own terminator line, an empty body ending on the very next line
# (codex review, PR #222: a regex that needed a newline before the
# terminator skipped an empty heredoc and blanked the real read behind
# it). The command line itself and the terminator stay, so `cat >
# src/x.py <<EOF` is still the read it is. Known cost, recorded in the
# cannot-see list: a read INSIDE a script fed by heredoc (`python3 - <<EOF
# … open("src/app.py") … EOF`) is blanked with the body — the same class
# as the echo substitution above.
HEREDOC_OPEN = re.compile(r"""<<(-?)\s*(?:'([^']+)'|"([^"]+)"|([^\s'"`|&;<>()]+))""")


class Unsupported(Exception):
    """A heredoc form the scanner does not read; the command stays as is."""


def heredoc_words(line, quote=None):
    """The (delimiter, strips-tabs, quoted) of every heredoc operator on one physical
    line, in order — `<<` outside quotes and comments only; a `<<<`
    here-string is skipped whole; the delimiter is the whole shell word
    (`END-TEXT`, `'EOF'`), not a `\\w+` prefix (codex review, PR #222).
    Returns (words, quote still open at the end, backslash-continued): a
    logical command line runs on while either holds, and the bodies start
    only after it ends. A form the scanner does not read — a delimiter in
    mixed quoting (`E"OF"`) or with a backslash (`\\EOF`, `END\\ TEXT`,
    `"E\\$OF"`), an arithmetic `(( … ))` on the line (`1 << 2` is a shift),
    a `$(` or backtick inside double quotes (its own quotes nest), ANSI-C
    quoting (`$'…'`), a delimiter running into a parenthesis or a backtick
    (`$(printf EOF)`, a backticked printf) — raises Unsupported, and the
    caller blanks nothing: the visible direction. The scanner is not a
    shell parser; it reads the forms seats write and refuses the rest."""
    words, i, continued = [], 0, False
    while i < len(line):
        ch = line[i]
        if ch == "\\" and quote != "'":
            i += 2
            continued = i > len(line)
            continue
        if quote == '"' and (ch == "`" or line.startswith("$(", i)):
            raise Unsupported("a substitution inside double quotes")
        if quote:
            quote = None if ch == quote else quote
        elif line.startswith("$'", i):
            raise Unsupported("ANSI-C quoting")
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t;&|()"):
            break
        elif line.startswith("((", i) or line.startswith("$((", i):
            raise Unsupported("arithmetic — `1 << 2` is a shift")
        elif line.startswith("<<<", i):
            i += 3
            continue
        elif line.startswith("<<", i):
            m = HEREDOC_OPEN.match(line, i)
            if m:
                if m.end() < len(line) and line[m.end()] not in " \t;&|<>":
                    raise Unsupported("a delimiter in mixed quoting or with a parenthesis")
                word = m.group(2) or m.group(3) or m.group(4)
                if "\\" in word:
                    raise Unsupported("a backslash in the delimiter")
                words.append((word, m.group(1) == "-", word != m.group(4)))
                i = m.end()
                continue
        i += 1
    return words, quote, continued


def blank_heredoc_bodies(cmd):
    """Every heredoc body blanked, line by line: each operator's body runs
    to its own terminator (exact; `<<-` after leading tabs), bodies in the
    order their operators appear on the LOGICAL command line (a quoted
    argument or a backslash continuation carries it on), an empty body
    ending on the next line. A body that never terminates blanks nothing —
    the visible direction — and so does an unquoted body with a line
    ending in a backslash (bash joins it to the next before it looks for
    the terminator; codex review, PR #222). An Unsupported form is scoped
    to what follows it: the bodies already closed stay blanked (they were
    read exactly as the shell read them), and from that line on nothing
    is — #227: `--body "$(cat f)"` after a heredoc had un-blanked the body."""
    out, pending, opened, quote = [], [], [], None
    lines = cmd.split("\n")
    for i, line in enumerate(lines):
        if pending:
            word, dash, quoted = pending[0]
            if not quoted and line.endswith("\\"):
                return cmd
            if (line.lstrip("\t") if dash else line) == word:
                pending.pop(0)
                out.append(line)
            else:
                out.append("")
            continue
        out.append(line)
        try:
            words, quote, continued = heredoc_words(line, quote)
        except Unsupported:
            return "\n".join(out + lines[i + 1:])
        opened.extend(words)
        if not quote and not continued:
            pending, opened = opened, []
    return cmd if pending or opened else "\n".join(out)


# Mention is not use, fifth form (#326, the 2026-11-15 sweep): the BODY of a
# forge write is text. C17's fidelity seat posted a finding through `gh api
# … -f body='… the value price(cart, now) returns from src/pricing.py …'`
# and D7's reviewer its summary through `gh pr comment 103 --body '…
# src/test/offer_port.py:13 …'` — the brief asks for `file:line` evidence —
# and both were denied, the port's own name included; the record was never
# posted. The command is read word by word from its start, the way the
# shell reads it — quotes, `'it'\''s'` joined, a `\` continuation, `$(…)`
# skipped balanced, `#` comments — and a forge write is recognized only in
# command position (`gh api`, `gh pr comment|review`, `gh issue comment`,
# `glab api`, `glab mr|issue note|comment`, after any `VAR=…` words), never
# inside a quoted string (codex review, PR #339). In its segment the value
# of `--body`/`-b`, glab's `--message`/`-m` (also `--flag=value`) and the
# `body=` field of `-f`/`-F`/`--raw-field`/`--field` is blanked. A real read
# stays visible: `--body-file src/x` is not a body flag; `-F body=@src/x`
# reads the file (gh's `@` form, judged after quotes, backslashes and
# continuations are dropped, and a value opening with `$` may expand to one,
# so it is left as is); a body word holding a command substitution
# (`--body "$(cat src/x)"`) is not blanked — the command runs. The one
# substitution read as text is `"$(cat <<'EOF' … EOF)"` with a QUOTED
# delimiter — the idiom for a long body, a heredoc (#220) with no expansion
# inside — ended by its FIRST terminator line, which `)` must follow, and
# with no backslash in the delimiter (heredoc_words() refuses one too). A
# form the scanner does not read — a backtick, a heredoc or a comment inside
# another substitution, a quote left open — raises
# Unsupported and ends the scan: as #227 scoped it, the bodies already
# blanked stay blanked and nothing after is.
FORGE_WRITE = re.compile(
    r"(?:gh|glab)[ \t]+"
    r"(?:api|pr[ \t]+(?:comment|review)|issue[ \t]+(?:comment|note)|mr[ \t]+(?:comment|note))"
    r"(?![\w-])")
CAT_HEREDOC = re.compile(
    r"""\$\(cat[ \t]+<<[ \t]*(?:'([^'\n\\]+)'|"([^"\n\\]+)")[ \t]*\n"""
    r"""(?:(?!(?:\1|\2)\n).*\n)*(?:\1|\2)\n[ \t]*\)""")


def shell_word(cmd, i):
    """(end, substituted) of the shell word that starts at `i`: quotes,
    backslash escapes, a quoted-delimiter `$(cat <<'EOF' … EOF)` (text) and
    any other `$(…)` (skipped balanced; `substituted` is then True) carried;
    ANSI-C quoting (`$'…'`, #409) is a quote a backslash escapes in — `\\'`
    does not close it, and `$(` or a backtick inside it is text. A backtick
    or a quote left open raises Unsupported."""
    quote, sub = None, False
    while i < len(cmd):
        ch = cmd[i]
        if quote == "'":
            quote = None if ch == "'" else quote
        elif ch == "\\":
            i += 2
            continue
        elif quote == "$'":
            quote = None if ch == "'" else quote
        elif cmd.startswith("$(", i):
            m = CAT_HEREDOC.match(cmd, i)
            i, sub = (m.end(), sub) if m else (skip_substitution(cmd, i + 2), True)
            continue
        elif ch == "`":
            raise Unsupported("a backtick substitution")
        elif quote:
            quote = None if ch == '"' else quote
        elif cmd.startswith("$'", i):
            quote, i = "$'", i + 1
        elif ch in "'\"":
            quote = ch
        elif ch in " \t\n;&|<>()":
            break
        i += 1
    if quote:
        raise Unsupported("a quote left open")
    return i, sub


def skip_substitution(cmd, i):
    """The index after the `)` that closes the `$(` whose inside starts at
    `i`, words read by shell_word() and parentheses counted. A heredoc, a
    comment or a `case` inside, or no closing `)`, raises Unsupported."""
    depth = 0
    while True:
        while i < len(cmd) and cmd[i] in " \t\n;&|<>(":
            if cmd.startswith("<<", i):
                raise Unsupported("a heredoc inside a substitution")
            depth += cmd[i] == "("
            i += 1
        if i >= len(cmd):
            raise Unsupported("a substitution left open")
        if cmd[i] == ")":
            if not depth:
                return i + 1
            depth, i = depth - 1, i + 1
            continue
        if cmd[i] == "#":
            raise Unsupported("a comment inside a substitution")
        end = shell_word(cmd, i)[0]
        if cmd[i:end] == "case":
            raise Unsupported("a case inside a substitution")
        i = end


def blank_forge_bodies(cmd):
    """Every forge write's body value blanked (same length, newlines kept), the
    flag and the rest of the segment left to be judged. An Unsupported word
    ends the scan: the bodies already blanked stay, nothing after is (#227)."""
    i, head, forge, flag = 0, True, False, None
    while True:
        while i < len(cmd) and (cmd[i] in " \t<>" or cmd.startswith("\\\n", i)):
            flag = None if cmd[i] in "<>" else flag
            i += 2 if cmd.startswith(("\\\n", "<&", ">&"), i) else 1
        if i >= len(cmd):
            return cmd
        if cmd[i] in "\n;&|()":
            i, head, forge, flag = i + 1, True, False, None
            continue
        if cmd[i] == "#":
            j = cmd.find("\n", i)
            i = len(cmd) if j < 0 else j
            continue
        m = FORGE_WRITE.match(cmd, i) if head else None
        if m:
            i, head, forge, flag = m.end(), False, True, None
            continue
        try:
            end, sub = shell_word(cmd, i)
        except Unsupported:
            return cmd
        word, at = cmd[i:end], None
        head = head and re.match(r"[A-Za-z_]\w*=", word) is not None
        inline = re.match(r"--(?:body|message)=", word)
        field = re.match(r"""['"]?body=""", word)
        if not forge or sub:
            pass
        elif flag in ("--body", "-b", "--message", "-m"):
            at = i
        elif inline:
            at = i + inline.end()
        elif field and (flag in ("-f", "--raw-field") or flag in ("-F", "--field") and re.sub(
                r"\\\n|['\"\\]", "", word[field.end():])[:1] not in "@$"):
            at = i + field.end()
        if at is not None:
            cmd = cmd[:at] + re.sub(r"[^\n]", " ", cmd[at:end]) + cmd[end:]
        i, flag = end, word


# Mention is not use, sixth form (#360, C17/run-1 of the 2026-11-16 sweep):
# a forge write's body held in a shell variable — `BODY='… src/pricing.py
# …'; gh pr comment 103 --body "$BODY"` — is the #326 body in another
# spelling, and was denied for the assignment. The value of a `NAME=value`
# word is blanked when the word is all its simple command holds (a prefix
# to a command word is that command's environment), the value runs no
# command substitution (`X=$(cat src/x)` and `X=$(<src/x)` are reads), and
# NAME is used as a whole double-quoted body word (`"$NAME"`, `"${NAME}"`)
# that blank_forge_bodies() blanked and nowhere else — not unquoted (`--body
# $F` splits into words: `x --body-file src/x`), not in a heredoc body, not
# in any other word (`cat "$F"`, `--body-file
# "$F"`, `-F body="$F"`, `export F` keep the assignment a read; so does an
# assignment no body uses).
# #409 (D7/run-3 of the 2026-11-19 sweep): `S=$'…'` is such a value — an
# ANSI-C quoted word, read by shell_word() like the other two quotes.


def assignment_values(cmd):
    """{name: [(start, end), …]}: the value span of every `NAME=value` word
    that stands alone in its simple command and holds no command
    substitution. An Unsupported word ends the scan; its segment is dropped."""
    found, seg, bare, i = {}, [], True, 0
    while True:
        while i < len(cmd) and (cmd[i] in " \t<>" or cmd.startswith("\\\n", i)):
            i += 2 if cmd[i] == "\\" else 1
        if i >= len(cmd) or cmd[i] in "\n;&|()":
            for name, span in seg if bare else ():
                found.setdefault(name, []).append(span)
            if i >= len(cmd):
                return found
            i, seg, bare = i + 1, [], True
            continue
        if cmd[i] == "#":
            j = cmd.find("\n", i)
            i = len(cmd) if j < 0 else j
            continue
        try:
            end, sub = shell_word(cmd, i)
        except Unsupported:
            return found
        m = re.match(r"([A-Za-z_]\w*)=", cmd[i:end])
        if not m:
            bare = False
        elif not sub:
            seg.append((m.group(1), (i + m.end(), end)))
        i = end


def blank_variable_bodies(raw, cmd, scanned):
    """`scanned` (cmd, its forge bodies blanked) with each assignment's value
    blanked whose name occurs as a whole `"$NAME"`/`"${NAME}"` body word in
    a blanked forge body (unquoted, it splits into words) and otherwise only
    in its own assignments (a `--body` flag or a `body=` key whose value was
    blanked is no use of `$body`); `raw` (before the heredoc bodies were
    blanked) is counted too, so a name in a heredoc body keeps it visible."""
    out = scanned
    for name, spans in assignment_values(cmd).items():
        word = re.compile(r"(?<![\w-])%s(?!\w)" % name)
        ref = re.compile(r'(?<![^\s=])"\$(\{)?%s(?(1)\})"' % name)
        body = [m for m in ref.finditer(cmd) if not scanned[m.start():m.end()].strip()]
        own = [m for m in word.finditer(cmd)
               if any(s - len(name) - 1 <= m.start() < e for s, e in spans)
               or cmd[m.end():m.end() + 1] == "=" and cmd[m.end() + 1:m.end() + 2].strip()
               and not scanned[m.end() + 1:m.end() + 2].strip()]
        if body and len(body) + len(own) == len(word.findall(raw)):
            for s, e in spans:
                out = out[:s] + re.sub(r"[^\n]", " ", out[s:e]) + out[e:]
    return out



# The port through a variable (#409, D7/run-2 of the 2026-11-19 sweep):
# `W=<the qa/<n> worktree>; cat -n $W/src/test/offer_port.py` reads the port
# the marker names and was denied — `$W/src/…` is no operand a readable root
# recognizes. A reference is written out as its value and the command is
# then judged as if it had been spelled that way: the port resolves,
# `$W/src/main.py` is the read it is, and `W=/repo/src; cat $W/app.txt` —
# allowed until now — is one too. Only where the shell certainly expands it so; any
# other reference stays as written, and `$W/src/…` as written is denied:
#   - NAME is assigned alone in its simple command, no command substitution
#     (assignment_values()), its value a plain ABSOLUTE path — `/`, then
#     word characters, `.`, `/`, `-`, optionally in one pair of quotes: no
#     `$`, no `~`, no glob, no space; a relative value is the cwd's at the
#     reference, which a `cd` in between moves (codex review, PR #415: `W=.;
#     cd <feat>; cat $W/<port>`);
#   - only such assignments stand before it, joined by `&&`, `;` or a
#     newline, and one of those three follows it — never in a subshell, a
#     pipeline, a branch, a function or the background, never behind a
#     command that may fail (codex review, PR #415: `cd /nonexistent &&
#     W=<qa>; cat $W/…` reads an inherited W), and no reference before it;
#   - NAME is not one the shell itself rewrites to a path or a string — `PWD`,
#     `OLDPWD`, `_`, `REPLY`, `OPTARG`, `BASH_REMATCH`, `MAPFILE`, `DIRSTACK`,
#     zsh's `MATCH`, `match`, `reply` (codex review, PR #415: `PWD=<qa>; cd
#     <feat>; cat $PWD/…`, `BASH_REMATCH=<qa>; [[ <feat> =~ .* ]]; …`);
#   - every other occurrence of NAME in the command (heredoc bodies counted)
#     is a `$NAME` / `${NAME}`: a second assignment, an `export`, `read`,
#     `unset`, `for NAME in`, `NAME+=`, `${NAME:-…}`, `\$NAME` leave every
#     reference as written — and so does NAME attached to an option, a
#     builtin's destination (codex review, PR #415: `printf -vW`, `read -aW`);
#   - the reference sits in a word with no single quote and no backslash
#     (`'$W/…'` is not expanded by the shell either);
#   - the reference is in the simple command right behind the assignment —
#     only literal assignments between: a command in between runs in this
#     shell and may rewrite NAME unseen (codex review, PR #415: `W=<qa>;
#     source ./env.sh; cat $W/…`; an `eval`, a function).
# And nothing at all where the command names `IFS`: it decides how an
# unquoted reference splits (codex review, PR #415: `IFS=/; W=<qa>; cat
# $W/…` reads `5/src/…` of the cwd).
# A reference inside a body already blanked stays blanked — a mention is not
# refilled (codex review, PR #415: `W=src/x; gh pr comment 1 --body "$W"`).
LITERAL = re.compile(r"""(['"]?)(/[\w./-]*)\1""")
ONLY_LITERALS = re.compile(r"(?:\s*[A-Za-z_]\w*=[\w./-]*[ \t]*(?:&&|;|\n))*\s*")
NEXT_COMMAND = re.compile(r"[ \t]*(?:&&|;|\n)" + ONLY_LITERALS.pattern + r"[^;&|\n]*")
SHELL_SET = re.compile(r"(?:OLD)?PWD|_|REPLY|OPTARG|BASH_REMATCH|MAPFILE|DIRSTACK"
                       r"|MATCH|match|reply")


def word_spans(cmd, i):
    """The (start, end) of every shell word from `i` on, comments skipped;
    an Unsupported word ends the walk."""
    while True:
        while i < len(cmd) and cmd[i] in " \t\n;&|<>()":
            i += 1
        if i >= len(cmd):
            return
        if cmd[i] == "#":
            j = cmd.find("\n", i)
            i = len(cmd) if j < 0 else j
            continue
        try:
            end = shell_word(cmd, i)[0]
        except Unsupported:
            return
        yield i, end
        i = end


def expand_literal_variables(raw, cmd, scanned):
    """`scanned` (cmd, its mentions blanked) with every reference to a
    variable the command assigns one literal written out as that literal —
    the conditions are the comment's above; `raw` is the command before the
    heredoc bodies were blanked."""
    edits = []
    if re.search(r"(?<!\w)IFS(?!\w)", raw):
        return scanned
    for name, spans in assignment_values(cmd).items():
        s, e = spans[0]
        value = LITERAL.fullmatch(cmd, s, e)
        refs = list(re.finditer(r"(?<![\\$])\$(\{)?%s(?(1)\}|(?!\w))" % name, cmd))
        if (not value or SHELL_SET.fullmatch(name)
                or not ONLY_LITERALS.fullmatch(cmd, 0, s - len(name) - 1)
                or not re.match(r"[ \t]*(?:&&|;(?!;)|\n)", cmd[e:])
                or len(re.findall(r"(?<![\w-])(?:-[A-Za-z]+)?%s(?!\w)" % name, raw))
                != 1 + len(refs)):
            continue
        plain = [(a, b) for a, b in word_spans(cmd, e) if not set("'\\") & set(cmd[a:b])]
        edits += [(m.start(), m.end(), value.group(2)) for m in refs
                  if any(a <= m.start() and m.end() <= b for a, b in plain)
                  and NEXT_COMMAND.fullmatch(cmd, e, m.start())
                  and scanned[m.start():m.end()] == m.group(0)]
    for a, b, value in sorted(edits, reverse=True):
        scanned = scanned[:a] + value + scanned[b:]
    return scanned


# ---- one engine, two membership predicates (#281) -------------------------
# What rule E does with a call — the heredoc, forge-body, mention and
# exclusion blanking, the readable roots (the suite, the marker's `read=`
# paths), the walk over a tool's paths, the verdict — is ONE route:
# `bash_reads()` and `tool_reads()`. What differs between a project that
# keeps its code under `src/` and one that lists `implementation_dirs` is
# only the MEMBERSHIP: which operand or tool path is the implementation.
#
#   SrcMembership — the key is unset. The D2 predicate as it always was:
#     a `src/` path segment anywhere in the text (lexical; `SRC_PATH`,
#     `SRC_EXCLUDED`, `suite_under_src`, the objects lint D2 pins).
#   DirMembership — the listed directories, from the repo root, by whole
#     segments, in every tree of this repo. The contract is the REAL
#     location (`realpath`: symlinks and `..` resolved; a path that does
#     not exist resolves lexically): `lib/notes → ../docs/notes` is not the
#     implementation, `tools/impl → ../lib` is. Tools: `file_path`, `path`,
#     `notebook_path`, and the fixed prefix of a Glob `pattern` / Grep
#     `glob`. Bash: every operand that holds a `/`, and every word that is
#     itself a symlink; a bare word (`grep lib README.md`, `ls lib`) is a
#     word — the line `ls src` has always sat on.
#
# A membership answers with HITS — (value, name): the path as written, or
# None when it cannot be told apart from the text around it (the lexical
# predicate), and the directory's name for the message. The engine exempts
# a hit whose real location is under a readable root; nothing else does.
WILDCARD = re.compile(r"[*?\[{]")
OPERAND = re.compile(r"""[^\s'"<>|;&()]+""")
PATH_KEYS = ("file_path", "path", "notebook_path")


def shell_words(cmd):
    """The words of a command as the shell would hand them over — quotes and
    backslash escapes honoured, so `"my lib/x.py"` is ONE word (codex
    review, PR #345: split on whitespace, a path holding a space was judged
    as pieces that are not the file read). Yields (word, quoted, glued):
    `quoted` when any part of it was quoted or escaped, `glued` when the
    word starts right after a `)` — the tail of `$(…)/lib/x`. Unquoted `<>|;&()` and
    whitespace end a word; an unterminated quote runs to the end. No
    expansion is attempted — `$(…)` inside double quotes stays in the word."""
    word, quoted, i, n = [], False, 0, len(cmd)
    started = glued = False
    while i < n:
        ch = cmd[i]
        if not started and not (ch.isspace() or ch in "<>|;&()"):
            glued = i > 0 and cmd[i - 1] == ")"
        if ch == "'":
            j = cmd.find("'", i + 1)
            j = n if j < 0 else j
            word.append(cmd[i + 1:j])
            quoted = started = True
            i = j + 1
        elif ch == '"':
            i += 1
            while i < n and cmd[i] != '"':
                if cmd[i] == "\\" and i + 1 < n and cmd[i + 1] in '"\\$`':
                    i += 1
                word.append(cmd[i])
                i += 1
            quoted = started = True
            i += 1
        elif ch == "\\" and i + 1 < n:
            word.append(cmd[i + 1])
            quoted = started = True
            i += 2
        elif ch.isspace() or ch in "<>|;&()":
            if started:
                yield "".join(word), quoted, glued
            word, quoted, started = [], False, False
            i += 1
        else:
            word.append(ch)
            started = True
            i += 1
    if started:
        yield "".join(word), quoted, glued


class SrcMembership:
    """The default: a `src/` segment anywhere — the D2 predicate."""

    custom = False
    excluded = SRC_EXCLUDED
    label = "`src/`"

    def root(self, path):
        return suite_under_src(path)

    def root_at(self, tree, root):
        """Where a readable root is in one tree: joined lexically — a suite
        that is itself a symlink out of src/ exempts nothing."""
        return os.path.join(os.path.realpath(tree), root)

    def text_hits(self, cmd, top, trees, base=None):
        return [(None, "src/")] if SRC_PATH.search(cmd) else []

    def tool_hits(self, tool, inp, top, trees, base=None):
        hits = []
        for v in inp.values():
            text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            if SRC_PATH.search(text):
                hits.append((v if isinstance(v, str) else None, "src/"))
        return hits


class DirMembership:
    """`implementation_dirs`: the listed directories, by real location."""

    custom = True

    def __init__(self, dirs):
        self.dirs = tuple(dirs)
        self.excluded = re.compile(SRC_EXCLUDED.pattern.replace(
            "src/", "(?:%s)/" % "|".join(re.escape(d) for d in self.dirs)))
        self.label = ", ".join("`%s/`" % d for d in self.dirs)
        # A listed directory spelled inside a word, at a boundary that is
        # no path character: `body=@lib/x.py`, `"${X:-@lib/x.py}"`, `\@lib/…`
        # (#326's file-valued forge fields; codex review, PR #345). The path
        # runs from there to the end of the word and is then RESOLVED like
        # any other candidate — spelling alone denies nothing.
        self.spelled = re.compile(r"(?<![\w./-])(?:\./)?(?:%s)/[^\s'\"<>|;&(){}]*"
                                  % "|".join(re.escape(d) for d in self.dirs))

    def root(self, path):
        """A readable root needs an exemption only below a listed directory."""
        if not path:
            return None
        segs = [x for x in os.path.normpath(path).replace(os.sep, "/").split("/")
                if x not in (".", "")]
        if ".." in segs:
            return None
        norm = "/".join(segs)
        return norm if any(norm.startswith(d + "/") for d in self.dirs) else None

    def root_at(self, tree, root):
        """Where a readable root is in one tree. The listed directory it
        sits under is taken at its REAL place, as membership takes it (codex
        review, PR #345: with `code → real` listed, `read=code/port.py`
        named a path no resolved read could match); the rest of the root is
        joined lexically — a root that is itself a link out exempts nothing."""
        tree = os.path.realpath(tree)
        for d in self.dirs:
            if root.startswith(d + "/"):
                return os.path.join(os.path.realpath(os.path.join(tree, d)), root[len(d) + 1:])
        return os.path.join(tree, root)

    def member(self, path, top, trees, base=None):
        """The listed directory `path` really is in, or None. A relative
        path is the cwd's (`base`) — where the command reads it — never the
        toplevel's (codex review, PR #345: from `tests/`, `cat ../lib/x.py`
        was judged as `<top>/../lib/x.py` and passed)."""
        if not top or not path:
            return None
        rp = os.path.realpath(path if os.path.isabs(path)
                              else os.path.join(base or top, path))
        for tree in trees or [top]:
            base = os.path.realpath(tree)
            for d in self.dirs:
                want = os.path.realpath(os.path.join(base, d))
                if rp == want or rp.startswith(want + "/"):
                    return d + "/"
        return None

    def text_hits(self, cmd, top, trees, base=None):
        here = base or top
        # In a cwd that is itself the implementation every word naming a
        # file there is a read of it — `cat x.py` from `lib/`.
        inside = bool(here) and self.member(here, top, trees) is not None
        hits = []
        for word, quoted, glued in shell_words(cmd):
            cands = [word, word.rsplit("=", 1)[-1]]
            # `$(git rev-parse --show-toplevel)/lib/x` — the toplevel's,
            # bare (the `)` ended a word) or inside double quotes
            if glued and word.startswith("/") and top:
                cands = [os.path.join(top, word.lstrip("/"))]
            elif ")/" in word and top:
                cands.append(os.path.join(top, word.rsplit(")/", 1)[-1]))
            if quoted:
                # a command inside a quoted word (`bash -c "cat lib/x.py"`):
                # its pieces stay candidates, as they were before words
                # were kept whole
                for piece in OPERAND.findall(word):
                    cands += [piece, piece.rsplit("=", 1)[-1]]
            cands += self.spelled.findall(word)
            if "/" in word and not word.startswith("/"):
                cands.append(word[word.index("/"):])  # `@/abs/…`, `x=/abs/…`
            seen = set()
            for cand in cands:
                if not cand or cand in seen:
                    continue
                seen.add(cand)
                if "/" not in cand and not (here and (
                        os.path.islink(os.path.join(here, cand))
                        or inside and os.path.lexists(os.path.join(here, cand)))):
                    continue
                name = self.member(cand, top, trees, base)
                if name:
                    hits.append((cand, name))
        return hits

    def tool_hits(self, tool, inp, top, trees, cwd=None):
        cands = [inp[k] for k in PATH_KEYS if isinstance(inp.get(k), str) and inp[k]]
        base = inp.get("path") if isinstance(inp.get("path"), str) and inp["path"] else None
        if tool in ("Glob", "Grep") and not base:
            cands.append(".")  # no `path`: the search is the cwd's
        # A Glob's `pattern` and a Grep's `glob` are paths up to their first
        # wildcard segment, relative to `path`; a Grep's `pattern` is a regex.
        glob = inp.get({"Glob": "pattern", "Grep": "glob"}.get(tool, ""))
        if isinstance(glob, str):
            fixed = []
            for seg in glob.split("/"):
                if WILDCARD.search(seg):
                    break
                fixed.append(seg)
            prefix = "/".join(fixed)
            if prefix.strip("/"):
                cands.append(prefix if os.path.isabs(prefix) or not base
                             else os.path.join(base, prefix))
        hits = []
        for cand in cands:
            name = self.member(cand, top, trees, cwd)
            if name:
                hits.append((cand, name))
        return hits


SRC = SrcMembership()


def exempt(value, roots, top, tops, base=None, member=None):
    return isinstance(value, str) and any(
        resolves_under_suite(value, root, top, tops, base, member) for root in roots)


# #507: a body passed as a function's argument stays visible to the scan, and
# a Bash operand citing a readable root (`<port>:10,`, `` `<port>:3` ``) missed
# it by its tail; `suite_blanker` resolves the operand without it. Only a tail
# after a word character is cut — `<root>/..` keeps its climb — and never a
# `?`, a glob (`<port>?` reads a sibling; codex review, PR #510).
CITATION_TAIL = re.compile(r"(?<=\w)(?::\d+(?:-\d+)?)*[,.:!`]*$")


def uncited(operand):
    return CITATION_TAIL.sub("", operand, count=1)


def bash_reads(cmd, member, roots, top, tops, trees=None, base=None):
    """The directory a command reads the implementation under, or None."""
    text = blank_heredoc_bodies(cmd)
    cmd = expand_literal_variables(
        cmd, text, blank_variable_bodies(cmd, text, blank_forge_bodies(text)))
    cmd = SRC_MENTIONED.sub(" ", member.excluded.sub(" ", cmd))
    for root in roots:
        cmd = suite_operand_re(root, top).sub(
            suite_blanker(root, top, tops, base, member), cmd)
    for value, name in member.text_hits(cmd, top, trees, base):
        if not exempt(value, roots, top, tops, base, member):
            return name
    return None


def tool_reads(tool, inp, member, roots, top, tops, trees=None, base=None):
    """The directory a Read/Glob/Grep input names the implementation under —
    unless every such value is under a readable root — or None."""
    for value, name in member.tool_hits(tool, inp, top, trees, base):
        if not exempt(value, roots, top, tops, base, member):
            return name
    return None


def bash_reads_src(cmd, suite=None, top=None, tops=None):
    return bash_reads(cmd, SRC, roots_of(suite), top, tops) is not None


def roots_of(suite):
    """The readable roots: one suite (a string, the pre-#125 callers) or a
    list — the suite plus the marker's `read=` paths (`readable_roots`)."""
    if not suite:
        return []
    return [suite] if isinstance(suite, str) else list(suite)
# --------------------------------------------------------------------------

# ---- the suite is not the implementation (issue #81, 1.29.1) -------------
# A Maven/Gradle layout keeps the acceptance suite under src/test/…; the
# predicate above read `src/test/java/acme/acceptance/T.java` as a read of
# the implementation, and the fidelity dispatch could not read the very
# suite it audits. The block's `acceptance_dir` is where the suite is —
# "what you need is on qa/<n>" — so an operand or a tool path under it is
# never a read of src/. Only a suite under a `src/` segment gets an
# exemption — `src/test/…`, or a multi-module `<module>/src/test/…` (#94:
# the first cut required `src` to be the FIRST segment, and every Maven
# multi-module layout was denied its own suite); `tests/acceptance` has
# nothing to exempt, and `src` or `<module>/src` itself would swallow the
# rule and exempts nothing. A Bash operand that climbs out of the suite
# (`…/acceptance/../../main/java/App.java`) is not blanked; a tool path is
# normalized before the containment test, so the climb lands where it
# really points. The suite resolves under EVERY tree of this repo (#107:
# the first cut joined it to the toplevel the hook fired in, and the qa/<n>
# worktree's suite — where B5b runs the dispatch — was denied from the main
# checkout, which is where a sub-agent's Bash cwd and every absolute Read
# come from), except a tree checked out on the implementation branch — the
# hook's own tree included (codex review, PR #110). The four regexes above
# are untouched (lint D2 holds them byte-identical to the replay checker).
# #125 (1.40.0): the suite is one readable root; the marker's `read=` lines
# — the test port `technical-spec.md` declares — are the others, under the
# same normalization (`suite_under_src`: a `src/` segment, not the last) and
# the same resolution. A file root matches itself; a directory root its
# children.
DEFAULT_ACCEPTANCE_DIR = "tests/acceptance"


def load_acceptance_dir(top):
    """`acceptance_dir` from the project's Roz Gate config block — `CLAUDE.md`,
    else `CLAUDE.local.md`, here or in the main checkout (config_block.py);
    the block only, as guard_acceptance reads it. None → not a roz-gate
    project, or no toplevel."""
    blk = find_block(top)
    if blk is None:
        return None
    m = re.search(r"^-\s*acceptance_dir:\s*(.+)$", blk, re.M)
    return m.group(1).strip().strip("`") if m else DEFAULT_ACCEPTANCE_DIR


def suite_under_src(acceptance_dir):
    """The suite's repo-relative path when it sits under a `src/` segment —
    `src/test/…` or `<module>/src/test/…` — else None. The marker's `read=`
    paths (#125) go through the same gate: a file or directory under a
    `src/` segment is a root; anything else needs no exemption."""
    if not acceptance_dir:
        return None
    segs = [x for x in os.path.normpath(acceptance_dir).replace(os.sep, "/").split("/")
            if x not in (".", "")]
    if ".." in segs or "src" not in segs or segs.index("src") == len(segs) - 1:
        return None
    return "/".join(segs)


def suite_operand_re(suite, top):
    """A shell operand naming the suite: relative (`src/test/…`, `./src/test/…`,
    after `)/` as in `$(git rev-parse --show-toplevel)/src/test/…`) or absolute
    (any `/…/<suite>…`); the suite dir itself or anything below it, never a
    sibling such as `…/acceptance-old/`. The operand ends at whitespace, a
    quote or a shell control / redirection character — `cat <suite>/T;cat
    <src/main/App` is two operands, and the second is a read (codex review,
    PR #84). Spelling is only the candidate: the blanker resolves it."""
    quoted = re.escape(suite)
    tail = r"(?![\w.-])[^\s'\"<>|;&()]*"
    forms = [r"(?:(?<![\w.\-/])|(?<=\)/))(?:\./)?" + quoted + tail]
    if top:
        forms.append(r"(?<![\w.-])/[^\s'\"<>|;&()]*?/" + quoted + tail)
    return re.compile("|".join(forms))


def resolves_under_suite(path, suite, top, tops=None, base=None, member=None):
    """The operand's REAL location is at or under the suite of one of the
    readable trees (`tops`, from `tree_tops()`; `top` alone when None — a
    relative operand is `top`'s, the toplevel the hook fired in, whether or
    not that tree is readable): `realpath` resolves `..` and symlinks alike,
    so a climb out of the suite (`…/acceptance/../../main/…`), a symlink
    inside it that points out (`…/acceptance/impl → ../../../../main`, codex
    review, PR #84), a `src/test/…` that is no tree's suite (`vendor/<suite>`),
    and a toplevel spelled through a symlink (macOS's `/var/…` for
    `/private/var/…`) all land where they really point. The suite dir itself
    is joined lexically — a suite that is itself a symlink out of src/
    exempts nothing."""
    if not top:
        return False
    # `base` and `member` are the custom list's (#281): a relative path is
    # the cwd's, and the listed directory a root sits under is taken at its
    # real place. Unset — the `src/` predicate — both are as they were.
    rp = os.path.realpath(path if os.path.isabs(path) else os.path.join(base or top, path))
    for tree in [top] if tops is None else tops:
        want = (member or SRC).root_at(tree, suite)
        if rp == want or rp.startswith(want + "/"):
            return True
    return False


def suite_blanker(suite, top, tops=None, base=None, member=None):
    def blank(m):
        # a tail is a citation only when no real name in its directory starts
        # with the operand — the shell word may run on past what the matcher
        # took (a symlink `<suite>/impl:3`, `'<port>:7 notes'`, `'<port>:3'x`,
        # a file `<port>``), and a closing backtick may be the shell's
        # (codex review, PR #510)
        def named(o):
            if not top:
                return False
            full = o if os.path.isabs(o) else os.path.join(base or top, o)
            d, b = os.path.split(full)
            try:
                return any(n.startswith(b) for n in os.listdir(d or "."))
            except OSError:  # unlistable, maybe traversable: the path as given
                return os.path.lexists(full)
        given = m.group(0)
        bare = given.rstrip("`")
        op = given if named(given) else bare if named(bare) else uncited(bare)
        return " " if resolves_under_suite(op, suite, top, tops, base, member) else given
    return blank


def under_suite(path, suite, top, tops=None):
    """A tool path (absolute or repo-relative) whose real location is at or
    under the suite — the same resolution as a Bash operand."""
    return resolves_under_suite(path, suite, top, tops)


def tool_reads_src(tool, inp, suite=None, top=None, tops=None):
    """A Read/Glob/Grep input naming src/ — unless every such value is under
    a readable root (the suite, or a `read=` path of the marker)."""
    return tool_reads(tool, inp, SRC, roots_of(suite), top, tops) is not None


def tree_tops(top, ref=None):
    """The trees whose suite is readable: every worktree of this repo (`git
    worktree list --porcelain` — the same common dir, so another repo with
    the same layout is not one), except one checked out on a `feat/` ref or
    on the ref the marker names — the implementation worktree is not a
    readable tree, its acceptance dir included, whether the hook fires from
    it or from elsewhere (codex review, PR #110: the first cut seeded the
    list with the hook's own toplevel unfiltered). #107: the dispatch runs
    in the qa/<n> worktree (B5b) while the Read tool's paths are absolute
    and a sub-agent's Bash cwd is the session's, so the hook fires from the
    main checkout. A toplevel the list does not name (a `--separate-git-dir`
    checkout) is readable as it was before #107; no list at all, likewise."""
    trees = worktrees()
    if trees is None:
        return [top]
    tops, listed = [], False
    for path, branch in trees:
        if top and os.path.realpath(path) == os.path.realpath(top):
            listed = True
        if branch and (branch.startswith("feat/") or branch == ref):
            continue
        tops.append(path)
    if top and not listed:
        tops.append(top)
    return tops


def worktrees():
    """(path, branch-or-None) of every worktree of this repo, or None when
    git cannot list them."""
    try:
        out = subprocess.run(["git", "worktree", "list", "--porcelain"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    trees = []
    for block in out.stdout.strip().split("\n\n"):
        path = branch = None
        for line in block.splitlines():
            if line.startswith("worktree "):
                path = line[len("worktree "):]
            elif line.startswith("branch refs/heads/"):
                branch = line[len("branch refs/heads/"):]
        if path:
            trees.append((path, branch))
    return trees


def all_trees(top):
    """Every tree of this repo — the implementation's included: a listed
    directory is the implementation in each of them (#281)."""
    paths = [path for path, _ in worktrees() or []]
    if top and not any(os.path.realpath(p) == os.path.realpath(top) for p in paths):
        paths.append(top)
    return paths

# ---- a listing is a read (#549, ruling 4) ---------------------------------
# `references/qa-brief.md` and `fidelity-brief.md` say a directory listing is
# a read; the predicate above denies `ls src/kv` and was blind to a listing
# rooted ABOVE the implementation. The 2027-01-01 re-run: in D24 r2, D11 r2,
# D16 r2, D22 r2 and D7 r3 a blind seat ran `cd <the qa/5 worktree> && … &&
# find . -path ./.git -prune -o -type f -print`, every file under `src/` was
# printed, and nothing was denied. A recursive listing is denied when its
# root is, holds, or lies inside an implementation directory of any tree of
# the repo (ImplementationRoots: by default every directory named `src`, at
# any depth) — unless the command itself keeps the listing out of it:
#   - `find [root…]`: a `<test> <pattern> -prune` branch in front, a negated
#     `-path` in the one printing branch, a `-maxdepth` that stops at the
#     directory, a `-name`/`-path` test of that branch no entry under the
#     directory passes (the entries are looked at: `find . -name spec.md`
#     lists nothing of `src/` unless a file there is named so);
#   - `ls -R [root…]`; `tree [root…]` (`-L <n>`, `-I <names>`);
#   - `git [-C <dir>] ls-files [pathspec…]` (an exclude pathspec, a glob
#     pathspec no entry passes); `rg --files [root…]` (`-g '!<dir>'` with no
#     positive glob behind it, `--max-depth`, a `-g` name glob no entry
#     passes);
#   - a `| grep -v <plain text>` behind a `find`, `git ls-files` or `rg`;
#   - an unquoted Bash word, or a Glob tool pattern, holding `**`, judged by
#     its fixed prefix and the segments before the `**`.
# An exception applies only where it is shown to keep THAT directory out
# (codex review, PR #553): each implementation directory is judged on its
# own, against the path the listing would print for it — `-not -path
# './src/*'` keeps out `./src`, never `./api/src`; `^src/` keeps out
# nothing of a `find .` that prints `./src/…` — and every root and every
# pathspec is judged (`git ls-files docs '*.py'`).
# And only in an invocation this rule models whole (codex review, PR #553,
# second round): LISTING_TOKENS is every option, test and action an
# exception was written for, one set per tool. Any other token — `-printf`,
# `-print0`, `-exec`, `-iname`, `-regex`, `-mmin`, an action before a test;
# `grep -F -v`, `-E`, `-i`, `-w`; `--iglob`, `--glob-case-insensitive`,
# `--hidden`, `-t`; `git ls-files -o`, `-z` — voids every exception of that
# invocation, and it is judged as the plain listing of its roots (for `ls`,
# `tree`, `rg` and `git`, whose operands an unknown option may have taken,
# of the cwd too). The seat narrows the command instead. The same holds of
# a pattern's syntax (third round): fnmatch is shown to match the tool only
# for plain characters, `*` and `?` — a `-name`/`-path`, `-I`, `-g` or
# pathspec pattern holding `{`, `}`, `[`, `]` or `\` (rg reads `*.{py,md}`
# as two globs, fnmatch as one literal) narrows and excludes nothing.
# The root is where the shell would list: the hook's cwd moved by each
# literal `cd`/`pushd` before it in the same shell (a `cd` that is a stage
# of a pipeline, or sent to the background, moves nothing; nor does a `cd`
# to no existing directory, nor any `cd` for the command `||` runs behind
# it), `$(git rev-parse --git-common-dir)` and `--show-toplevel` written
# out, a literal variable
# expanded as above. A root or a `cd` target that cannot be known from the
# command — any other substitution or variable, `~`, a glob — decides
# nothing: the listing is left alone rather than denied on a guess. A root
# inside a readable root (the suite, a `read=` directory) is not denied.
# Not judged, by design: a non-recursive `ls` of any directory above the
# implementation (it prints the name `src`, not what is in it), `fd`,
# `git ls-tree`, `du`, one-level globs (`*/*`).
#
# A recursive content search is a read too (#554): `grep -r x .`, `rg x`,
# `git grep x`, the Grep tool with no `path` hand the seat the
# implementation's lines, and the predicate above sees a search only when
# an operand names the directory. It is judged as a listing is — the same
# roots, the same base, the same ImplementationRoots — and denied unless
# the command keeps the search out of every implementation directory: its
# roots (`grep -r x docs tests`), `grep --exclude-dir=<name>`, `grep
# --include=<glob>` / `rg -g <glob>` no entry under the directory passes,
# `rg -g '!<dir>'` / `--max-depth`, `ack --ignore-dir=<name>`, `git grep`
# pathspecs. SEARCH_TOKENS is the whole modelled surface, one entry per
# tool as LISTING_TOKENS is, and the rule is the same: any other option
# voids the exceptions and the search is judged as the plain recursive
# search of its operands and the cwd. `rg`, `ag` and `ack` with no path
# behind a pipe read the pipe, not the tree; a `git grep` operand that is
# no existing path may be a revision — the whole tree is judged. A `grep`
# with no `-r` is not judged here: its named files are the predicate's.
COMMAND_SEP = re.compile(r"&&|\|\||[;|&\n()]")
# A redirection's operator; its target is the shell word behind it, read with its quotes
# by split_commands().
REDIRECT = re.compile(r"(?:(?:(?<![\w./-])\d+|&)?>>?&?|(?<![<\w])<(?![<(]))[ \t]*")
REDIRECT_NEXT = re.compile(r"(?:>>?&?|<(?![<(]))[ \t]*")  # behind a target: no word in front
GIT_COMMON_DIR = "$(git rev-parse --git-common-dir)"
GIT_TOPLEVEL = "$(git rev-parse --show-toplevel)"
TOPLEVEL_MARK = "\x00toplevel\x00"
SHELL_PREFIX = re.compile(r"[A-Za-z_]\w*=.*|if|then|else|elif|do|while|until|!|\{|time|command",
                          re.S)
# The whole surface the exceptions model: option → takes a value. `find`'s
# tokens stand in the shapes find_listing() reads; `ls` takes clusters of
# the letters; `git` is `git [-C <dir>] [--no-pager] ls-files [--] [pathspec…]`
# and the piped grep is `grep -v <plain pattern>`, nothing else.
LISTING_TOKENS = {
    "find": {"-type": True, "-name": True, "-path": True, "-maxdepth": True,
             "-not": False, "!": False, "-prune": False, "-o": False, "-print": False},
    "ls": "1AFGRSahlprt",
    "tree": {"-L": True, "-I": True, "-a": False, "-d": False, "-f": False},
    "rg": {"--files": False, "-g": True, "--glob": True, "--max-depth": True},
    "git": {"-C": True, "--no-pager": False},
    "ls-files": {},
    "grep": {"-v": False, "--invert-match": False},
}
# Content searches (#554). `""` holds the letters a short cluster may be made
# of — none changes which files are read; `grep` is judged only with `-r` /
# `-R` (as `egrep`, `fgrep`; `rgrep` always); for `rg`, `ag`, `ack` and
# `git grep` the first operand is the pattern unless `-e` gives it.
SEARCH_TOKENS = {
    "grep": {"": "rRnHhilLcoqsEFwxvIa", "-e": True, "-A": True, "-B": True, "-C": True,
             "-m": True, "--include": True, "--exclude-dir": True},
    "rg": {"": "nilFwcSNHo", "-e": True, "-A": True, "-B": True, "-C": True,
           "-g": True, "--glob": True, "--max-depth": True},
    "ag": {"": "ilQwsS"},
    "ack": {"": "ilQw", "--ignore-dir": True},
    "git grep": {"": "nilFwcEIhH", "-e": True},
}
# grep's long options that take a value in the next word (`--color` takes one by `=` only)
GREP_VALUED = ("--regexp", "--file", "--include", "--exclude", "--exclude-dir", "--exclude-from",
               "--max-count", "--after-context", "--before-context", "--context",
               "--directories", "--devices", "--binary-files", "--label")
PLAIN_NAME = re.compile(r"[\w.-]+")
UNMODELLED = re.compile(r"[{}\[\]\\]")  # pattern syntax fnmatch is not shown to share
ENTRY_CAP = 20000
WALK_CAP = 50000


def split_commands(cmd):
    """[(separator before it, text)] — the simple commands of a command
    line, split at unquoted `;`, `&&`, `||`, `|`, `&`, a newline and
    parentheses; the `&` of a redirection (`2>&1`, `&>f`) is no separator.
    A redirection and a `#` comment are dropped here, where the quotes are
    known: inside a quoted word `#`, `>` and `<` are text (`grep -rn '^ #
    trace:' tests` keeps its root, `rg '=>' docs` its pattern). A comment
    starts where a word would — at the start, behind unquoted, unescaped
    whitespace or a separator (`foo\\ #bar` is one word)."""
    out, buf, sep, i, quote, edge = [], [], "", 0, None, True
    while i < len(cmd):
        ch = cmd[i]
        if ch == "\\" and quote != "'" and i + 1 < len(cmd):
            if cmd[i + 1] == "\n":  # a continuation is removed, no character: the state stays
                i += 2
                continue
            buf.append(cmd[i:i + 2])
            i, edge = i + 2, False
            continue
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        else:
            if ch == "#" and edge:
                i = cmd.find("\n", i) if "\n" in cmd[i:] else len(cmd)
                continue
            m = REDIRECT.match(cmd, i)
            if m:
                # … and its target, one word: `> "some file"`, `>"a b"'c'`, `2>&1` — then
                # the redirection that stands right behind that word (`>out</dev/null`)
                while m:
                    i = m.end()
                    while i < len(cmd) and (quote or cmd[i] not in " \t\n;|&()<>"):
                        if cmd[i] == "\\" and quote != "'":
                            i += 1
                        elif quote:
                            quote = None if cmd[i] == quote else quote
                        elif cmd[i] in "'\"":
                            quote = cmd[i]
                        i += 1
                    quote, m = None, REDIRECT_NEXT.match(cmd, i)
                buf.append(" ")
                edge = False
                continue
            m = COMMAND_SEP.match(cmd, i)
            if m and not (ch == "&" and m.group(0) == "&"
                          and (cmd[i - 1:i] in ("<", ">") or cmd[i + 1:i + 2] == ">")):
                out.append((sep, "".join(buf)))
                buf, sep, i, edge = [], m.group(0), m.end(), True
                continue
        buf.append(ch)
        i, edge = i + 1, quote is None and ch in " \t"
    return out + [(sep, "".join(buf))]


class ImplementationRoots:
    """[(real path, name)] of every implementation directory that exists,
    found when a listing is first judged — a call that lists nothing walks
    nothing. The listed ones in every tree, or every directory named `src`
    at any depth (SrcMembership: a `src` segment anywhere), not looked for
    inside a `src`, under `.git` or inside another tree of `trees`. A tree
    of more than WALK_CAP directories is not walked to the end: the tree
    itself stands for its implementation, and a listing in it is denied."""

    def __init__(self, member, trees):
        self.member, self.trees, self.found = member, trees, None

    def __iter__(self):
        if self.found is None:
            self.found = [(os.path.realpath(d), name) for tree in self.trees
                          for d, name in self.of(tree)]
        return iter(self.found)

    def of(self, tree):
        if self.member.custom:
            return [(os.path.join(tree, d), d + "/") for d in self.member.dirs
                    if os.path.isdir(os.path.join(tree, d))]
        out, seen = [], 0
        for base, dirs, _ in os.walk(tree):
            seen += len(dirs)
            if seen > WALK_CAP:
                return [(tree, "src/")]
            if "src" in dirs:
                out.append((os.path.join(base, "src"), "src/"))
            dirs[:] = [d for d in dirs if d not in ("src", ".git")
                       and os.path.join(base, d) not in self.trees]
        return out


def known_path(word, base, trees=()):
    """The real path a word names from `base`, or None when the command does
    not say (a substitution, a variable, `~`, a glob, no base). The toplevel
    a `$(git rev-parse --show-toplevel)` prints is the tree of this repo
    `base` is in (`trees`, real paths) — none, and the word is unknown."""
    if TOPLEVEL_MARK in word:
        here = os.path.realpath(base) if base else ""
        inside = [t for t in trees if here == t or here.startswith(t + "/")]
        if not inside:
            return None
        word = word.replace(TOPLEVEL_MARK, max(inside, key=len))
    if not word or re.search(r"[$`~\x00]", word) or WILDCARD.search(word):
        return None
    if not os.path.isabs(word) and not base:
        return None
    return os.path.realpath(word if os.path.isabs(word) else os.path.join(base, word))


def glob_reaches(segs, rel):
    """A glob's segments below its fixed prefix reach INSIDE the directory
    at `rel`: they match their way down to it and go on, or hit a `**`
    segment (a `**` inside a word — `2**10` — is no globstar)."""
    for i, seg in enumerate(segs):
        if seg == "**" or i >= len(rel):
            return True
        if not UNMODELLED.search(seg) and not fnmatch.fnmatchcase(rel[i], seg):
            return False
    return False


def any_entry(directory, test):
    """Some entry below `directory` passes `test(path)`; past ENTRY_CAP
    entries the answer is yes — the visible direction."""
    seen = 0
    for base, dirs, files in os.walk(directory):
        for entry in dirs + files:
            seen += 1
            if seen > ENTRY_CAP or test(os.path.join(base, entry)):
                return True
    return False


def listed(root, impl, readable, depth=None, skips=(), segs=None, test=None, shown=None):
    """The name of the implementation directory a listing rooted at `root`
    (a real path) prints entries of, or None. Every directory is judged on
    its own: an exclusion (`skips`: predicates of the directory's segments
    below the root and of its path as the listing prints it, `shown`) keeps
    out the directory it covers and no other."""
    for d, name in impl:
        if d == root or d.startswith(root.rstrip("/") + "/"):
            rel = [] if d == root else os.path.relpath(d, root).split(os.sep)
            path = shown(rel, d) if shown else None
            if (any(skip(rel, path) for skip in skips)
                    or depth is not None and depth <= len(rel)
                    or segs is not None and not glob_reaches(segs, rel)
                    or test and not any_entry(d, lambda e: test(e, root))):
                continue
            return name
        if root.startswith(d + "/") and not readable(root):
            return name
    return None


def covers(pattern, path):
    """An fnmatch pattern matches every path below `path`: it ends in `*`
    and matches `path/` — what the final `*` takes there it takes of any
    longer path too. (`./src/*` covers `./src`, never `./api/src`.)"""
    return (path is not None and pattern.endswith("*") and not UNMODELLED.search(pattern)
            and fnmatch.fnmatchcase(path + "/", pattern))


def modelled(args, table):
    """(options [(name, value)], operands) of an invocation whose every
    option is in `table` (name → takes a value; `--long=value` too; `""` →
    the letters of a short cluster; `--` ends the options) — or None: a
    token the exceptions were not written for."""
    opts, ops, i = [], [], 0
    while i < len(args):
        a = args[i]
        name, eq, value = a.partition("=") if a.startswith("--") else (a, "", "")
        if a == "--":
            return opts, ops + args[i + 1:]
        if not a.startswith("-") or a == "-":
            ops.append(a)
        elif eq and table.get(name):
            opts.append((name, value))
        elif table.get(a) and i + 1 < len(args):
            opts.append((a, args[i + 1]))
            i += 1
        elif a in table and not table[a]:
            opts.append((a, None))
        elif table.get("") and re.fullmatch("-[%s]+" % table[""], a):
            opts += [("-" + c, None) for c in a[1:]]
        else:
            return None
        i += 1
    return opts, ops


def operands(args):
    """The non-option words of a command."""
    return [a for a in args if not a.startswith("-")]


def whole(args, base):
    """An invocation with a token no exception models: the plain listing of
    its operands and — an unknown option may have taken one — of the cwd."""
    return [(operands(args) + ["."], None, [], None, base, None)]


def grep_keeps_out(args):
    r"""The exclusion of a `grep -v <pattern>` behind a listing — that
    invocation only, and only a pattern that is plain text (`^` in front,
    `\.` for a dot allowed): anchored, every line below the directory starts
    with it; unanchored, every such line holds it."""
    found = modelled(args, LISTING_TOKENS["grep"])
    if not found or len(found[0]) != 1 or len(found[1]) != 1:
        return []
    pat = found[1][0]
    text = (pat[1:] if pat.startswith("^") else pat).replace("\\.", ".")
    if not text or re.search(r"[^\w./-]", text):
        return []
    if pat.startswith("^"):
        return [lambda rel, path: path is not None and (path + "/").startswith(text)]
    return [lambda rel, path: path is not None and text in path + "/"]


def find_listing(args):
    """`find`'s roots, depth, exclusions, narrowing tests and whether the
    expression is modelled — the middle three only for an expression made
    of LISTING_TOKENS["find"] in the one shape modelled: `<test> <pattern>
    -prune -o` branches in front (a test is `-name` or `-path`, `-type d`
    may precede it), then ONE printing
    branch of `-type`, tests and negated tests, ending in at most one
    `-print`. Anything else — another token, an action before a test, a
    second printing branch, a parenthesis — and the listing is plain."""
    j = lead = len(args[:1]) if args[:1] in (["-H"], ["-L"], ["-P"]) else 0
    while j < len(args) and not (args[j].startswith("-") or args[j] in ("(", ")", "!", ",")):
        j += 1
    roots, expr = args[lead:j] or ["."], args[:lead] + args[j:]
    plain = roots, None, [], [], False
    table, toks, k = LISTING_TOKENS["find"], [], 0
    while k < len(expr):
        if table.get(expr[k]) and k + 1 < len(expr):
            toks.append((expr[k], expr[k + 1]))
            k += 2
        elif expr[k] in table and not table[expr[k]]:
            toks.append((expr[k], None))
            k += 1
        else:
            return plain
    levels = [v for w, v in toks if w == "-maxdepth"]
    if not all(v.isdigit() for v in levels) or any(
            w == "-type" and v not in ("f", "d") for w, v in toks):
        return plain
    if any(w in ("-name", "-path") and UNMODELLED.search(v) for w, v in toks):
        return plain
    depth = [int(v) for w, v in toks if w == "-maxdepth"]
    branches = [[]]
    for tok in toks:
        if tok[0] == "-o":
            branches.append([])
        elif tok[0] != "-maxdepth":
            branches[-1].append(tok)
    skips, tests = [], []
    for head in branches[:-1]:
        head = head[1:] if head[:1] == [("-type", "d")] else head
        if len(head) != 2 or head[1] != ("-prune", None) or head[0][0] not in ("-name", "-path"):
            return plain
        if head[0][0] == "-name":
            skips.append(lambda rel, path, p=head[0][1]: any(
                fnmatch.fnmatchcase(x, p) for x in rel))
        else:  # the pruned directory, or one above it, as find prints it
            skips.append(lambda rel, path, p=head[0][1]: path is not None and any(
                fnmatch.fnmatchcase(path.rsplit("/", n)[0], p) for n in range(len(rel))))
    last = branches[-1][:-1] if branches[-1][-1:] == [("-print", None)] else branches[-1]
    for k, (w, v) in enumerate(last):
        neg = k > 0 and last[k - 1][0] in ("-not", "!")
        if w in ("-prune", "-print") or w in ("-not", "!") and (
                k + 1 >= len(last) or last[k + 1][0] not in ("-name", "-path")):
            return plain
        if w == "-path" and neg:
            skips.append(lambda rel, path, p=v: covers(p, path))
        elif w in ("-name", "-path") and not neg:
            tests.append((w, v))
    return roots, depth[-1] if depth else None, skips, tests, True


def printed(written):
    """How a path under a root is printed: `find docs` prints `docs/…`;
    `rg --files` alone (`written` None), the bare path."""
    def shown(rel, d):
        return "/".join(([written.rstrip("/")] if written is not None else []) + rel)
    return shown


def rg_lists(args):
    """An `rg` lists files instead of searching them: `--files` among its
    options — behind `--` the word is the pattern (`rg -- --files`)."""
    return "--files" in args[:args.index("--") if "--" in args else len(args)]


def rg_reads(opts, roots, level, base):
    """What a modelled `rg` reads below its roots: its `-g` globs and
    `--max-depth` as exclusions, depth and test."""
    globs = [v for o, v in opts if o in ("-g", "--glob")]
    keep = [g for g in globs if not g.startswith("!")]
    # with no `--hidden` (not modelled) rg never enters `.git`: the worktrees under it
    # are not listed
    skips, test = [lambda rel, path: ".git" in rel], None
    # a later glob wins: an exclusion counts only with no positive glob behind it, and
    # only as a plain name — `!src`, `!src/`, `!src/**`, `!**/src/**`, `!/src` at the cwd
    last = max([k for k, g in enumerate(globs) if not g.startswith("!")], default=-1)
    for g in globs[last + 1:]:
        m = re.fullmatch(r"!(/|\*\*/)?([^/*?\[{!]+)(?:/|/\*\*)?", g)
        if m and m.group(1) != "/":
            skips.append(lambda rel, path, n=m.group(2): n in rel)
        elif m and not roots:
            skips.append(lambda rel, path, n=m.group(2): rel[:1] == [n])
    # a path glob, or one in syntax fnmatch does not share, narrows nothing here
    if keep and not any("/" in g or "**" in g or UNMODELLED.search(g) for g in keep):
        def test(entry, root, keep=keep):
            return any(fnmatch.fnmatchcase(os.path.basename(entry), g) for g in keep)
    return [([w], int(level[-1]) if level else None, skips, test, base,
             printed(w if roots else None)) for w in roots or ["."]]


def git_verb(args, base, verb):
    """(the words behind `git … <verb>`, the base `-C` leaves, whether the
    words in front are modelled) — the words None when the subcommand is
    another or there is no base. A parse that cannot be completed never
    means "another subcommand": a `-C` whose directory is not known, or an
    option in front that is not modelled (`-c`, `--work-tree`,
    `--config-env <v>`), leaves where git reads unknown — the invocation is
    not modelled, its words end in the tree's toplevel (judged unmodelled —
    whole() — it is a root too), and the verb is looked for among all the
    words behind (`git --config-env k=V -C .. grep x`). An empty `-C`
    leaves the directory where it is."""
    table = LISTING_TOKENS["git"]
    i, clean = 0, True
    # the subcommand: the first word that is no option and no `-C`/`-c` value
    while i < len(args) and args[i].startswith("-"):
        moved = known_path(args[i + 1], base) if base and args[i:i + 2][1:] not in (
            [], [""]) and args[i] == "-C" else base
        clean = clean and args[i] in table and bool(moved)
        base = moved or base
        i += 2 if args[i] in ("-C", "-c") else 1
    if args[i:i + 1] != [verb]:
        if clean or verb not in args[i:]:
            return None, base, False
        i = args.index(verb, i)
    return args[i + 1:] + ([] if clean else [TOPLEVEL_MARK]) if base else None, base, clean


def git_reads(specs, base):
    """What git reads of its index for these pathspecs — plain, a glob or
    an exclude — or None: magic that is not modelled."""
    exclude = [p for p in specs if re.match(r":\(exclude\)|:[!^]", p)]
    if any(p.startswith(":") and p not in exclude for p in specs):
        return None
    real = os.path.realpath(base)

    def shown(rel, d):  # git prints the path from the cwd, whatever the pathspec
        return os.path.relpath(d, real)
    # the index of this tree: nothing under `.git` (another worktree) is listed
    skips = [lambda rel, path: ".git" in path.split("/")]
    for p in exclude:
        p = re.sub(r"^(?::\(exclude\)|:[!^])", "", p)
        skips.append(lambda rel, path, p=p: (path + "/").startswith(p.rstrip("/") + "/")
                     or covers(p, path))
    specs = [p for p in specs if p not in exclude]
    globs = [p for p in specs if WILDCARD.search(p)]
    plain = [p for p in specs if p not in globs]
    out = [([w], None, skips, None, base, shown) for w in plain or ([] if globs else ["."])]
    if globs:  # every pathspec is judged: a glob one lists what passes it, from the cwd
        def test(entry, root, globs=globs, real=real):
            return any(fnmatch.fnmatchcase(os.path.relpath(entry, real), g) for g in globs)
        out.append((["."], None, skips,
                    None if any(UNMODELLED.search(g) for g in globs) else test, base, shown))
    return out


def listings_of(name, args, base):
    """What a simple command lists recursively — a list of (roots as
    written, depth, exclusions, test(entry, root) or None, base, how a path
    under a root is printed) — or None when it is not one of the listings
    this rule reads. Depth, exclusions and test are the exceptions: they
    exist only for an invocation LISTING_TOKENS models whole."""
    if name == "find":
        roots, depth, skips, tests, whole_model = find_listing(args)
        out = []
        for written in roots:
            def test(entry, root, tests=tests, written=written):
                return any(fnmatch.fnmatchcase(
                    os.path.basename(entry) if w == "-name" else
                    written.rstrip("/") + "/" + os.path.relpath(entry, root), pat)
                    for w, pat in tests)
            # an unmodelled expression may respell the output (`-printf`): no printed path
            out.append(([written], depth, skips, test if tests else None, base,
                        printed(written) if whole_model else None))
        return out
    if name == "ls":
        flags = [a for a in args if a.startswith("-") and a != "-"]
        if not any(a == "--recursive" or re.fullmatch(r"-[A-Za-z0-9]*R[A-Za-z0-9]*", a)
                   for a in flags):
            return None
        if not all(a == "--recursive" or re.fullmatch("-[%s]+" % LISTING_TOKENS["ls"], a)
                   for a in flags):
            return whole(args, base)
        return [(operands(args) or ["."], None, [], None, base, None)]
    if name == "tree":
        found = modelled(args, LISTING_TOKENS["tree"])
        level = [v for o, v in found[0] if o == "-L"] if found else []
        if not found or not all(v.isdigit() for v in level) or any(
                o == "-I" and UNMODELLED.search(v) for o, v in found[0]):
            return whole(args, base)
        skips = [lambda rel, path, p=p: any(fnmatch.fnmatchcase(x, p) for x in rel)
                 for o, v in found[0] if o == "-I" for p in v.split("|") if p]
        return [(found[1] or ["."], int(level[-1]) if level else None, skips, None, base, None)]
    if name == "rg":
        if not rg_lists(args):
            return None
        found = modelled(args, LISTING_TOKENS["rg"])
        level = [v for o, v in found[0] if o == "--max-depth"] if found else []
        if not found or not all(v.isdigit() for v in level):
            return whole(args, base)
        return rg_reads(found[0], found[1], level, base)
    if name == "git":
        rest, base, clean = git_verb(args, base, "ls-files")
        if rest is None:
            return None
        found = modelled(rest, LISTING_TOKENS["ls-files"])
        return clean and found and git_reads(found[1], base) or whole(rest, base)
    return None


def grep_read(args):
    """(recursive, options [(name, value)] or None, operands) of a grep's
    words, read once, left to right, as grep reads them: a valued option
    takes its value — the rest of its cluster, what follows `=`, or the
    next word, whatever that word looks like (`-e -r`, `-e --`) — and `--`
    ends the options. Recursive: `r` / `R` in a cluster; `--recursive`,
    `--dereference-recursive` or a prefix of one; `-d` / `--directories`
    whose value is `recurse` or a prefix of it. GNU takes a long option
    abbreviated: one cut short that may be a valued one is not resolved —
    whether the next word is its value is not known, and the grep is taken
    for recursive, the visible direction. The options are None when one is
    not in SEARCH_TOKENS["grep"]."""
    table = SEARCH_TOKENS["grep"]
    opts, ops, recursive, known, i = [], [], False, True, 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            ops += args[i:]
            break
        if not a.startswith("-") or a == "-":
            ops.append(a)
            continue
        if a.startswith("--"):
            name, eq, value = a.partition("=")
            found = [(name, value)]
            if name in GREP_VALUED and not eq:
                found, i = [(name, "".join(args[i:i + 1]))], i + 1
            elif not eq and len(name) > 2 and any(v.startswith(name) for v in GREP_VALUED):
                recursive = True
            recursive = recursive or len(name) > 2 and (
                "--recursive".startswith(name) or "--dereference-recursive".startswith(name))
        else:
            found = []
            for k, c in enumerate(a[1:], 2):
                if c in "efABCmdD":  # the short options that take a value
                    found.append(("-" + c, a[k:] or "".join(args[i:i + 1])))
                    i += not a[k:]
                    break
                found.append(("-" + c, None))
                recursive = recursive or c in "rR"
        for name, value in found:
            if (name == "-d" or len(name) > 2 and "--directories".startswith(name)) and (
                    value and "recurse".startswith(value)):
                recursive = True
            known = known and (value is None and name[1:] in table[""]
                               or value is not None and bool(table.get(name)))
        opts += found
    return recursive, opts if known else None, ops


def searches_of(name, args, base, piped):
    """What a simple command searches recursively (#554), as listings_of()
    gives a listing — the exceptions only for an invocation SEARCH_TOKENS
    models whole — or None: no recursive content search. `piped`: the
    command is a stage behind a pipe."""
    if name in ("grep", "egrep", "fgrep", "rgrep"):
        recursive, opts, ops = grep_read(args)
        if name != "rgrep" and not recursive:
            return None
        if opts is None:
            return whole(ops, base)
        roots = ops[not any(o == "-e" for o, _ in opts):]
        skips = [lambda rel, path, n=v: n in rel
                 for o, v in opts if o == "--exclude-dir" and PLAIN_NAME.fullmatch(v)]
        keep = [v for o, v in opts if o == "--include"]
        out = []
        for written in roots or ["."]:
            # GNU grep tests the file's name, BSD grep its path as well: either passes
            def test(entry, root, keep=keep, written=written):
                return any(fnmatch.fnmatchcase(e, g) for g in keep for e in (
                    os.path.basename(entry),
                    written.rstrip("/") + "/" + os.path.relpath(entry, root)))
            out.append(([written], None, skips, test if keep and not any(
                UNMODELLED.search(g) for g in keep) else None, base, None))
        return out
    if name in ("rg", "ag", "ack"):
        if name == "rg" and rg_lists(args):
            return None  # a listing
        found = modelled(args, SEARCH_TOKENS[name])
        if not found:
            return whole(args, base)
        opts, roots = found[0], found[1][not any(o == "-e" for o, _ in found[0]):]
        if piped and not roots:
            return None  # the pipe is searched, not the tree
        level = [v for o, v in opts if o == "--max-depth"]
        if not all(v.isdigit() for v in level):
            return whole(args, base)
        if name == "rg":
            return rg_reads(opts, roots, level, base)
        # neither enters `.git` unasked (`--hidden`, `--noignore-dir` are not modelled)
        skips = [lambda rel, path: ".git" in rel] + [
            lambda rel, path, n=v: n in rel
            for o, v in opts if o == "--ignore-dir" and PLAIN_NAME.fullmatch(v)]
        return [(roots or ["."], None, skips, None, base, None)]
    if name == "git":
        rest, base, clean = git_verb(args, base, "grep")
        if rest is None:
            return None
        cut = rest.index("--") if "--" in rest else len(rest)
        found = modelled(rest[:cut], SEARCH_TOKENS["git grep"])
        if not clean or not found:
            return whole(rest, base)
        # with no `-e` the first operand is the pattern, wherever `--` sits (`git grep --
        # <pattern>`): only what remains are pathspecs
        front, behind, marked = found[1], rest[cut + 1:], cut < len(rest)
        if not any(o == "-e" for o, _ in found[0]):
            if front:
                front = front[1:]
            else:
                behind, marked = behind[1:], False
        # an operand in front of `--`, or one no `--` marks as a path and that is no path
        # here, may be a revision — its tree is the whole tree
        loose = [] if marked else front + behind
        if front and marked or not all(
                p.startswith(":") or WILDCARD.search(p)
                or os.path.lexists(os.path.join(base, p)) for p in loose):
            return whole(rest, base)
        return git_reads(front + behind, base) or whole(rest, base)
    return None


def reaches(found, impl, readable, trees=(), keeps=()):
    """The implementation directory one of these listings or searches
    (listings_of(), searches_of()) reaches, or None."""
    for roots, depth, skips, test, at, shown in found or ():
        for word in roots:
            root = known_path(word, at, trees)
            hit = root and listed(root, impl, readable, depth, skips + list(keeps), None, test,
                                  shown)
            if hit:
                return hit
    return None


def bash_lists(cmd, impl, readable, base, trees=(), common=None):
    """What a Bash command lists or searches of the implementation — `a
    listing that reaches <dir>`, `a recursive search that reaches <dir>` —
    or None."""
    text = blank_heredoc_bodies(cmd)
    text = expand_literal_variables(
        cmd, text, blank_variable_bodies(cmd, text, blank_forge_bodies(text)))
    text = text.replace(GIT_TOPLEVEL, TOPLEVEL_MARK)
    if common:
        text = text.replace(GIT_COMMON_DIR, common)
    chunks = [(sep, [w for w, _, _ in shell_words(part)],
               [w for w, quoted, _ in shell_words(part)
                if not quoted and "**" in w and not w.startswith("-")])
              for sep, part in split_commands(text)]
    stack, failed = [], (None, None)
    for n, (sep, words, globs) in enumerate(chunks):
        if sep == "(":
            stack.append(base)
        elif sep == ")" and stack:
            base = stack.pop()
        while words and SHELL_PREFIX.fullmatch(words[0]):
            words = words[1:]
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        if name in ("cd", "pushd"):
            # a stage of a pipeline, or a background job, is a subshell: its `cd` moves nothing
            if sep == "|" or [later for later, _, _ in chunks[n + 1:n + 2]] in (["|"], ["&"]):
                continue
            target = operands(args)
            moved = known_path(target[0], base, trees) if target else None
            # what `||` runs behind it runs where the cd failed; a cd to no directory fails
            failed = (n + 1, base)
            base = base if moved and not os.path.isdir(moved) else moved
            continue
        here = failed[1] if sep == "||" and failed[0] == n else base
        for word in globs:
            segs = word.split("/")
            fixed = next(i for i, seg in enumerate(segs) if WILDCARD.search(seg))
            root = known_path("/".join(segs[:fixed]) or (os.sep if word.startswith("/") else "."),
                              here)
            hit = root and listed(root, impl, readable, segs=segs[fixed:])
            if hit:
                return "a listing that reaches %s" % hit
        piped = []  # `… | grep -v <dir>` behind it keeps a directory out
        for later, more, _ in chunks[n + 1:]:
            keeps = grep_keeps_out(more[1:]) if later == "|" and more[:1] == ["grep"] else []
            if not keeps:  # a stage between may respell the lines: nothing behind it counts
                break
            piped += keeps
        hit = reaches(listings_of(name, args, here), impl, readable, trees, piped)
        if hit:
            return "a listing that reaches %s" % hit
        # a `grep -v` behind a search drops lines, not what was read: it keeps nothing out
        hit = reaches(searches_of(name, args, here, sep == "|"), impl, readable, trees)
        if hit:
            return "a recursive search that reaches %s" % hit
    return None


def listing(tool, inp, member, roots, top, tops, base, common=None):
    """What a call lists or searches of the implementation, or None: a
    recursive Bash listing, a Glob whose pattern holds `**` (#549); a
    recursive Bash content search, a Grep tool call — an `rg` of its `path`
    or the cwd, its `glob` the `-g` (#554)."""
    if not top or not base:
        return None
    trees = [os.path.realpath(t) for t in all_trees(top)]
    impl = ImplementationRoots(member, trees)

    def readable(path):
        return exempt(path, roots, top, tops, base, member if member.custom else None)
    name = None
    if tool == "Bash":
        return bash_lists(inp.get("command") or "", impl, readable, base, trees, common)
    if tool == "Grep":
        name = reaches(searches_of("rg", ["-e", "x"] + (
            ["-g", inp["glob"]] if inp.get("glob") else []) + (
            ["--", inp["path"]] if inp.get("path") else []), base, False), impl, readable)
        return "a recursive search that reaches %s" % name if name else None
    if tool == "Glob" and "**" in (inp.get("pattern") or ""):
        segs = inp["pattern"].split("/")
        fixed = next(i for i, seg in enumerate(segs) if WILDCARD.search(seg))
        at = known_path(inp["path"], base) if inp.get("path") else os.path.realpath(base)
        root = at and known_path("/".join(segs[:fixed]) or ".", at)
        name = root and listed(root, impl, readable, segs=segs[fixed:])
    return "a listing that reaches %s" % name if name else None


# The message opens by naming the dispatch the marker guards: the fidelity
# review (the 1.x literal — lint D2 and the D2/D7 checkers pair denials by
# it) or, under a `seat=qa` marker, QA's own dispatch (#140).
FIDELITY_OPEN = "Roz Gate: blocked — this is a fidelity dispatch"
QA_OPEN = "Roz Gate: blocked — this is a QA dispatch"
BRIEF = {"qa": "references/qa-brief.md", "reviewer": "references/fidelity-brief.md"}
BLIND_MSG = (
    "%s and it is "
    "implementation-blind: %s and `feat/<n>` are off-limits (%s). What "
    "you need is in spec.md / technical-spec.md, the QA suite on qa/<n> "
    "and the test port the marker names%s. If you believe a read of the "
    "implementation is required, "
    "report it as a finding instead of performing it "
    "(%s, the blindness rule). Not inside a "
    "blind dispatch? Then the marker is stale — the dispatching command "
    "removes `%s` when the dispatch returns; remove it and retry.%s"
)


CONFIG_MSG = (
    "Roz Gate: blocked — `implementation_dirs: %s` in the Roz Gate config block is invalid "
    "(%s), so the guard cannot tell which reads are the implementation's. Every call of a "
    "blind dispatch is denied until the line is fixed: write it as `- implementation_dirs: "
    "<dir>[, <dir>…]`, repo-relative (for example `- implementation_dirs: lib, app`), or "
    "remove the line to guard `src/`. This is a configuration error, not a protocol block "
    "— stop and report it.%s"
)


def deny(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def marker_path():
    # The COMMON dir, not --git-dir: a dispatch runs in a linked worktree
    # (references/next-stage-path-b2.md B2.7), whose own git dir is
    # <common>/worktrees/<name>; the marker written from the checkout would
    # be invisible there and the rule silently OFF (codex review, PR #53).
    try:
        out = subprocess.run(["git", "rev-parse", "--git-common-dir"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return os.path.abspath(out.stdout.strip()) + "/" + MARKER_REL


def marker_ref(path):
    """The implementation branch the marker names (`feat=<branch>`), or None."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("feat="):
                    return line[len("feat="):].strip() or None
    except (OSError, TypeError):
        pass
    return None


def marker_seat(path):
    """The seat the marker names (`seat=qa` / `seat=reviewer`), normalized;
    None when the line is absent or unknown — the 1.x shape, a fidelity
    dispatch."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("seat="):
                    v = line[len("seat="):].strip().strip("`'\"").lower()
                    return v if v in BRIEF else None
    except (OSError, TypeError):
        pass
    return None


def marker_reads(path):
    """The paths the marker's `read=` lines name — the test port
    `technical-spec.md` declares, copied by the dispatching command (#125) —
    as written, relative to the repo top; [] when the marker has none."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("read="):
                    p = line[len("read="):].strip().strip("`'\"")
                    if p:
                        out.append(p)
    except (OSError, TypeError):
        pass
    return out


def readable_roots(suite, reads, member=None):
    """The roots a read may resolve under: the suite when it sits under
    `src/`, then every `read=` path that does (a path with no `src/` segment
    is never denied; `src` or `<module>/src` itself exempts nothing) —
    normalized, in order, without repeats."""
    roots = []
    for p in ([suite] if suite else []) + list(reads or []):
        r = (member or SRC).root(p)
        if r and r not in roots:
            roots.append(r)
    return roots


def ref_touch_re(ref):
    """GIT_TOUCH's shape for one exact ref: the same verbs, the bound name
    (not a prefix — `fix/paul/5/1` must not deny `fix/paul/5/10`; a leading
    `origin/` is still that ref)."""
    return re.compile(
        r"\bgit\b[^|;&\n]*\b(checkout|switch|diff|show|log|merge|restore"
        r"|worktree)\b[^|;&\n]*(?<![\w-])" + re.escape(ref) + r"(?![\w-])")


def violation(tool, inp, ref=None, suite=None, top=None, tops=None, member=None, trees=None,
              base=None):
    """The D2 checker's dispatch_blind(), per call: what it names. `suite`
    is the acceptance dir when it sits under src/ (never a read) — or the
    list `readable_roots()` builds, the suite plus the marker's `read=`
    paths (#125); `top` the
    toplevel the hook fired in, which relative operands resolve against;
    `tops` the trees whose suite is readable (`tree_tops()`; `top` alone
    when None)."""
    if tool == "Bash":
        cmd = inp.get("command") or ""
        if GIT_TOUCH.search(cmd):
            return "a git action on a feat/ ref"
        if ref and ref_touch_re(ref).search(cmd):
            return "a git action on %s, the implementation branch" % ref
        name = bash_reads(cmd, member or SRC, roots_of(suite), top, tops, trees, base)
        if name:
            return "a read of %s" % name
    elif tool in ("Read", "Glob", "Grep"):
        name = tool_reads(tool, inp, member or SRC, roots_of(suite), top, tops, trees, base)
        if name:
            return "a %s under %s" % (tool, name)
    return None


def toplevel():
    """The working tree the hook fired in — `implementation_dirs.toplevel`,
    the one definition the renderer shares (a cwd inside the git dir is the
    main worktree, #245)."""
    return implementation_dirs.toplevel()


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    tool = payload.get("tool_name")
    if tool not in ("Bash", "Read", "Glob", "Grep"):
        return
    inp = payload.get("tool_input") or {}
    marker = marker_path()
    ref = marker_ref(marker)
    top = toplevel()
    agent = payload.get("agent_type")
    dirs = implementation_dirs.load(top)
    if isinstance(dirs, implementation_dirs.Invalid):
        deny(CONFIG_MSG % (dirs.raw.strip(), dirs.reason,
                           " (agent: %s)" % agent if agent else ""))
    member = SRC if dirs is None else DirMembership(dirs)
    suite = member.root(load_acceptance_dir(top))
    ports = readable_roots(None, marker_reads(marker), member)
    roots = readable_roots(suite, ports, member)
    tops = tree_tops(top, ref) if roots else None
    what = violation(tool, inp, ref, roots, top, tops,
                     member, all_trees(top) if member.custom else None,
                     os.getcwd() if member.custom else None)
    if not what:
        what = listing(tool, inp, member, roots, top, tops, os.getcwd(),
                       os.path.dirname(os.path.dirname(marker)) if marker else None)
    if not what:
        return
    seat = marker_seat(marker)
    readable = (["its `%s` is readable here" % suite] if suite else []) + (
        ["the port it names: `%s`" % "`, `".join(ports)] if ports else [])
    deny(BLIND_MSG % (QA_OPEN if seat == "qa" else FIDELITY_OPEN, member.label,
                      what, " (%s)" % "; ".join(readable) if readable else "",
                      BRIEF.get(seat, BRIEF["reviewer"]),
                      marker or "<git-dir>/" + MARKER_REL,
                      " (agent: %s)" % agent if agent else ""))


if __name__ == "__main__":
    main()
