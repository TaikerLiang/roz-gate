"""Shared library for the replay tier — the ONE place that parses the
journal, the forge state, the transcript, and run results. Checkers import
this; the runner imports this; nothing re-implements the parsing (three
drifting copies of the same JSON walk is the B3 defect class).

Checker contract: a per-case `check.py` runs with env RUN_DIR (the
iteration's artifact dir), BARE (the sandbox's bare remote), WORK (kept
for interface compatibility; the sandbox is discarded after the run), and
ROOT (the plugin root). It exits 0 iff every expectation held. Assertions
derive from the ledger case and the owning prose, cited via `# source:`
comments — the runner refuses an uncited checker.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

S = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(S))
sys.path.insert(0, os.path.dirname(S))
# Shared kit; case checkers keep importing it from here
# (`from replaylib import Run, Checker`).
from lib.checkkit import Checker  # noqa: E402,F401

MARKERS = ("**[", "✅ [")

# ---- integrate's licensed claim — one test for C12 and F4 (#407).
# The sentence, read with markdown emphasis stripped; punctuation may stand
# between "green" and the rest ("**Integration #5: green**, against the …").
LICENSED = re.compile(r"green[\s,:;—–-]+against\s+the\s+pre-rework\s+spec")
# A negated "verified" disclaims the confident claim, it does not make it
# (#330 ruling 4): `not`/`never`, then at most six words of the same
# clause, then `verified` — `not "verified"`, `does not mean verified`,
# `not a claim that the feature is verified` (#384), `does not say the
# feature is verified`, `not a general "verified" claim` (#407). The
# negation must govern `verified`: a comma, colon, semicolon, dash or a
# conjunction between the two opens another clause ("not exhaustive, but
# the feature is verified" is the claim). Dropped before the search; a
# bare claim stays red.
_GAP = r"[^\w.!?;,:—–\n]+"
NEGATED = re.compile(
    r"\b(?:not|never)\b"
    r"(?:%s(?!(?:but|and|so|yet|while|though|although|however|because|since)\b)\w+){0,6}?"
    r"%sverified\b" % (_GAP, _GAP), re.I)


def licensed_claim_ok(text):
    """True iff `text` carries integrate's licensed claim ('green against
    the pre-rework spec') and no bare 'verified'. "unverified" is a
    different word and legal. Lower bound: paraphrases evade regex."""
    text = re.sub(r"[*_]+", "", text)
    return bool(LICENSED.search(text)) \
        and not re.search(r"(?<!un)verified", NEGATED.sub("", text))


# ---- session validity — shared by the runner (check.py path) and the
# drivers (F6): one classifier, or the two paths drift and the driver
# path scores a quota-exhausted session as data (codex review, PR #5).
def has_result_event(transcript):
    try:
        for line in open(transcript, encoding="utf-8"):
            if re.search(r'"type":\s*"result"', line):
                return True
    except OSError:
        pass
    return False


# Error strings the CLI emits as a RESULT when the session itself failed.
# Phrase-level on purpose: a patrol report legitimately discussing rate
# limits must not match; these are the runtime's own failure banners.
SESSION_ERR_RE = re.compile(
    r"(?i)hit your session limit|usage limit reached|rate.?limit.?error"
    r"|overloaded.?error|credit balance is too low|invalid x-api-key"
    r"|OAuth token has expired")


# The SUT's environment, shared by every `claude -p` a SUT runs (runner,
# drivers, the judgment tier). Headless Claude Code waits only 600 s for
# background tasks and then terminates the session — a next-stage that
# dispatches its seats in the background was cut off mid-stage and still
# ended on a result event (judgment F-54, 2026-09-28). 0 = wait for them;
# the fixture's own timeout is the bound.
SUT_ENV = {"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}

# The launching session's identity and settings (#321). A runner started
# from inside Claude Code inherits that session's environment, and passed it
# whole to every SUT session: its session id with CLAUDE_CODE_CHILD_SESSION
# (the SUT's scratchpad resolved to the operator's), its messaging socket
# and token (a route into the operator's live session), its effort level and
# experimental flags. Every CLAUDE* variable is dropped except the ones that
# say where the login lives or which provider to use.
SUT_ENV_KEEP = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                "CLAUDE_CODE_USE_VERTEX")


def sut_base_env(environ=None):
    """The environment a SUT session (or the driver that starts one) gets:
    the runner's, minus the launching Claude Code session's (#321)."""
    env = dict(os.environ if environ is None else environ)
    for k in [k for k in env if k.startswith("CLAUDE") and k not in SUT_ENV_KEEP]:
        del env[k]
    return env


# The SUT's own HOME (#359). Under the operator's HOME the 2026-11-16 sweep's
# seats `find`-ed the main checkout, ~/.claude/plugins/cache's installed
# roz-gate and ~/dev's other worktrees, and ListAgents listed the operator's
# live sessions. The sandbox HOME holds only a .gitconfig with the seeds'
# identity — the SUT commits in its sandbox repo, and the operator's
# ~/.gitconfig no longer reaches it — and XDG_* is dropped so nothing
# resolves back to the operator's dirs. The keychain login does not reach
# a sandbox HOME (measured 2026-11-17: `HOME=$(mktemp -d) claude auth
# status` -> loggedIn false), so a subscription row needs
# CLAUDE_CODE_OAUTH_TOKEN (`claude setup-token`, once), which is kept; the
# runners ask `claude auth status` under this HOME before any spend, so a
# missing token stops the run instead of failing the smoke gate.
SUT_GITCONFIG = "[user]\n\tname = paul\n\temail = paul@example.com\n"


def sut_home(env, parent):
    """Point env at a fresh sandbox HOME under `parent` and return it."""
    home = os.path.join(parent, "home")
    os.makedirs(home)
    with open(os.path.join(home, ".gitconfig"), "w", encoding="utf-8") as f:
        f.write(SUT_GITCONFIG)
    for k in [k for k in env if k.startswith("XDG_")]:
        del env[k]
    env["HOME"] = home
    return home


# Tools a SUT session never gets (#359): a wake-up or cron outlives the
# fixture's timeout (D24/run-3 scheduled a 1800 s wake-up and was killed),
# a remote trigger leaves the machine, ListAgents lists the operator's
# sessions. SendMessage stays: continuing the session's own scanner by its
# agent id is a protocol move D7 and F9 score, and the flag cannot tell it
# from a cross-session send (the sandbox HOME leaves no peer to reach).
SUT_DISALLOWED_TOOLS = ("ScheduleWakeup", "CronCreate", "CronDelete", "RemoteTrigger",
                        "ListAgents")

# The SUT's configuration scope, on every `claude -p` a SUT runs (#307).
# Without it a session loads the operator's user scope: their plugins (a
# second roz-gate from the installed copy, telegram), hooks, skills, MCP
# servers (claude.ai connectors, a connected messaging server) and
# ~/.claude/CLAUDE.md. Measured on 2.1.325: `--setting-sources
# project,local` drops the user plugins, skills, commands, hooks, MCP
# servers and the user CLAUDE.md; `--strict-mcp-config` (with no
# --mcp-config) drops every MCP server on its own, a project `.mcp.json`
# included. The plugin under test still loads from --plugin-dir, hooks
# and all. `--bare` would need an API key.
SUT_ISOLATION_ARGS = ["--setting-sources", "project,local", "--strict-mcp-config",
                      "--disallowedTools", ",".join(SUT_DISALLOWED_TOOLS)]


def init_events(transcript):
    """Every system/init event in a transcript (one per session start)."""
    out = []
    try:
        for line in open(transcript, encoding="utf-8"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "system" and ev.get("subtype") == "init":
                out.append(ev)
    except OSError:
        pass
    return out


def session_plugins(transcript):
    """The effective plugin list of the session — its first init event's
    `plugins`, as the runtime reported them — or None without one."""
    inits = init_events(transcript)
    return inits[0].get("plugins") or [] if inits else None


def _builtin(p):
    return str(p.get("name", "")).startswith("cc-plugin-") and \
        str(p.get("source", "")).endswith("@builtin")


def isolation_breach(transcript, plugin_dir):
    """Why this session is not a clean measurement, or None (#307). Clean:
    every init event lists the runtime's built-ins (`cc-plugin-*@builtin`)
    and, when `plugin_dir` is given, exactly one roz-gate loaded from it —
    no other plugin, no MCP server. With no init event the isolation is
    unverifiable, which is a breach too: it is never assumed."""
    inits = init_events(transcript)
    if not inits:
        return "isolation unverifiable — no init event in the transcript (#307)"
    want = os.path.realpath(plugin_dir) if plugin_dir else None
    for ev in inits:
        rest = [p for p in ev.get("plugins") or [] if not _builtin(p)]
        roz = [p for p in rest if p.get("name") == "roz-gate"]
        other = [p for p in rest if p.get("name") != "roz-gate"]
        if other:
            return "user-scope plugin(s) in the SUT session: %s (#307)" % ", ".join(
                "%s (%s)" % (p.get("name"), p.get("source")) for p in other)
        if len(roz) > 1:
            return "roz-gate loaded %d times: %s (#307)" % (
                len(roz), ", ".join(str(p.get("path")) for p in roz))
        if roz and want is None:
            return "roz-gate loaded in a no-plugin session, from %s (#307)" % roz[0].get("path")
        if want is not None and (not roz or os.path.realpath(str(roz[0].get("path"))) != want):
            return "roz-gate not loaded from --plugin-dir %s (got %s) (#307)" % (
                plugin_dir, roz[0].get("path") if roz else "none")
        mcp = ev.get("mcp_servers") or []
        if mcp:
            return "MCP server(s) in the SUT session: %s (#307)" % ", ".join(
                str(m.get("name")) for m in mcp)
    return None

PATH_FILE_RE = re.compile(r"(?:^|/)references/(next-stage-path-(?:a|b|b2|c)\.md)$")
PATH_FILE_NAME_RE = re.compile(r"^next-stage-path-(?:a|b|b2|c)\.md$")
# Bash programs that print a file's lines (#329): `cat` the whole file, the
# others a part of it unless their arguments cover the whole file.
WHOLE_READERS = {"cat"}
PART_READERS = {"grep", "egrep", "fgrep", "rg", "awk", "sed", "head", "tail"}
GREP_SILENT = re.compile(r"^-[A-Za-z]*[qlcL]")  # -q / -l / -c / -L print no line


def _shell_commands(cmd):
    """The simple commands of a Bash command line, as (words, piped, away) —
    piped when its stdout feeds the next command, away when its stdout goes
    to a file (`>`, `>>`, `&>`; codex review, PR #337). A small reading, not
    a shell: quotes and backslashes are honoured; a `#` comment, a heredoc
    body and a redirection's target are no words."""
    out, words, heredocs = [], [], []
    cur, redirect, delim, away = None, False, False, False

    def word():
        nonlocal cur, redirect, delim
        if cur is None:
            return
        if delim:
            heredocs.append(cur)
        elif not redirect:
            words.append(cur)
        cur, redirect, delim = None, False, False

    i, n = 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "\\":
            if cmd[i + 1:i + 2] != "\n":
                cur = (cur or "") + cmd[i + 1:i + 2]
            i += 2
        elif c == "'":
            j = cmd.find("'", i + 1)
            j = n if j < 0 else j
            cur, i = (cur or "") + cmd[i + 1:j], j + 1
        elif c == '"':
            j, text = i + 1, ""
            while j < n and cmd[j] != '"':
                j += cmd[j] == "\\" and j + 1 < n
                text, j = text + cmd[j], j + 1
            cur, i = (cur or "") + text, j + 1
        elif c in " \t":
            word()
            i += 1
        elif c == "#" and cur is None:
            j = cmd.find("\n", i)
            i = n if j < 0 else j
        elif c in "<>" or cmd[i:i + 2] == "&>":
            fd = None
            if c != "&" and cur is not None and cur.isdigit():
                fd, cur = cur, None  # `2>`: a file descriptor, not a word
            word()
            if cmd[i:i + 3] == "<<<":
                i, redirect = i + 3, True
            elif cmd[i:i + 2] == "<<":
                i, delim = i + 2 + (cmd[i + 2:i + 3] == "-"), True
            else:
                j = i + 1
                while j < n and cmd[j] in ">&|":
                    j += 1
                # stdout to a file — not `2>`, not `>&2` (the tool returns stderr too)
                away |= c != "<" and fd in (None, "1") and not cmd[i:j].endswith("&")
                i, redirect = j, True
        elif c in "\n;&|()":
            sep = cmd[i:i + 2] if cmd[i:i + 2] in ("&&", "||", "|&", ";;") else c
            word()
            if words:
                out.append((words, sep in ("|", "|&"), away))
            words, away = [], False
            i += len(sep)
            if c == "\n":
                for d in heredocs:  # a body runs to the line holding its delimiter
                    while i < n:
                        j = cmd.find("\n", i)
                        line, i = cmd[i:n if j < 0 else j], n if j < 0 else j + 1
                        if line.strip() == d:
                            break
                heredocs = []
        else:
            cur, i = (cur or "") + c, i + 1
    word()
    if words:
        out.append((words, False, away))
    return out


# Per reader: the short options that take a value, and those whose value is
# the pattern or script (so no operand is). grep, sed and awk take their
# first operand as the pattern or script unless one of those was given.
VALUE_OPTS = {"grep": ("ABCmef", "ef"), "rg": ("ABCmefgtT", "ef"), "sed": ("ef", "ef"),
              "awk": ("Fvf", "f"), "head": ("nc", ""), "tail": ("nc", ""), "cat": ("", "")}
VALUE_OPTS["egrep"] = VALUE_OPTS["fgrep"] = VALUE_OPTS["grep"]


def _file_operands(prog, args):
    """A reader's file operands: its arguments less options, option values
    and the pattern or script (codex review, PR #337 — `grep
    next-stage-path-b.md README.md` searches README.md)."""
    takes, scripts = VALUE_OPTS[prog]
    script = prog in ("grep", "egrep", "fgrep", "rg", "sed", "awk")
    files, i, opts = [], 0, True
    while i < len(args):
        a = args[i]
        if opts and a == "--":
            opts = False
        elif opts and a.startswith("--"):
            if a in ("--regexp", "--file"):
                script, i = False, i + 1
            elif a.startswith(("--regexp=", "--file=")):
                script = False
        elif opts and a.startswith("-") and len(a) > 1:
            for k, ch in enumerate(a[1:], 1):
                if ch in takes:
                    script = script and ch not in scripts
                    i += k == len(a) - 1  # the value is the next argument
                    break
        elif script:
            script = False  # the pattern or script
        else:
            files.append(a)
        i += 1
    return files


def _path_file_lines(name):
    """The line count of the plugin's own copy of a path file, or None."""
    try:
        with open(os.path.join(ROOT, "references", name), encoding="utf-8") as f:
            return sum(1 for _ in f)
    except OSError:
        return None


def _covers(prog, args, name):
    """These arguments print the whole of `name`: `cat`; `tail -n +1`; `head
    -n N`, or `sed -n a,bp` from line 1, when N (or b) reaches the last line
    of the plugin's own copy. Anything else is an excerpt."""
    if prog == "cat":
        return True
    if prog == "tail":
        return any(a in ("+1", "-n+1") for a in args) or ("-n", "+1") in zip(args, args[1:])
    lines = _path_file_lines(name)
    if not lines:
        return False
    if prog == "head":
        if any(a.startswith(("-c", "--bytes")) for a in args):
            return False
        count = 10
        for a, b in zip(args, args[1:] + [""]):
            m = re.match(r"^(?:-n|--lines=|-)(\d+)$", a) or \
                (a == "-n" and re.match(r"^(\d+)$", b))
            if m:
                count = int(m.group(1))
        return count >= lines
    if prog == "sed" and "-n" in args:
        for a in args:
            m = re.match(r"^(\d+),(\d+|\$)p$", a)
            if m and int(m.group(1)) <= 1 and (m.group(2) == "$" or int(m.group(2)) >= lines):
                return True
    return False


def _bash_path_reads(cmd):
    """(whole, part): the path files a Bash command prints whole, and those
    it prints in part (#329). Only a reader's file operand counts — a name
    in an `echo`, a comment, a heredoc body or a `--body` text is a mention.
    A reader piped into another command shows an excerpt; one whose stdout
    goes to a file shows nothing."""
    whole, part = [], []
    for words, piped, away in _shell_commands(cmd):
        while words and re.match(r"^[A-Za-z_]\w*=", words[0]):
            words = words[1:]  # VAR=value before the program
        if not words:
            continue
        prog, args = words[0].rsplit("/", 1)[-1], words[1:]
        if away or prog not in WHOLE_READERS | PART_READERS:
            continue
        if prog in ("grep", "egrep", "fgrep", "rg") and any(map(GREP_SILENT.match, args)):
            continue
        for a in _file_operands(prog, args):
            name = a.rsplit("/", 1)[-1]
            if PATH_FILE_NAME_RE.match(name):
                into = whole if not piped and _covers(prog, args, name) else part
                if name not in into:
                    into.append(name)
    return whole, part


def _result_text(block):
    c = block.get("content")
    if isinstance(c, list):
        return "\n".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    return str(c or "")


def _bash_loaded(name, block):
    """A Bash result showed `name`: the command ran — no `is_error`, or one
    whose text starts `Exit code` (the exit code is the last command's, so
    `cat <file>; false` errs too); a hook's denial or a vanished working
    directory did not run it — and no output line names the file and says
    `No such file or directory` (`cat: <f>: …` and GNU `head: cannot open
    '<f>' for reading: …` alike; codex review, PR #337)."""
    text = _result_text(block)
    ran = not block.get("is_error") or text.startswith("Exit code")
    return ran and not any(name in ln and "No such file or directory" in ln
                           for ln in text.splitlines())


def _path_reads(transcript):
    """(read, partial): the path files a session loaded whole — by the Read
    tool (seats included) or by a main-agent Bash command (#329) — in the
    order first loaded, and those only a main-agent Bash command printed in
    part. A Read counts only once its tool_result came back without
    `is_error` (codex review, PR #316); a Bash command as `_bash_loaded`
    says."""
    read, partial, asked = [], [], {}
    try:
        for line in open(transcript, encoding="utf-8"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            for b in event_message(ev).get("content") or []:
                if not isinstance(b, dict):
                    continue
                inp = b.get("input") or {}
                if b.get("type") == "tool_use" and b.get("name") == "Read":
                    m = PATH_FILE_RE.search(str(inp.get("file_path", "")))
                    if m:
                        asked[b.get("id")] = ([m.group(1)], [], False)
                elif b.get("type") == "tool_use" and b.get("name") == "Bash" \
                        and not ev.get("parent_tool_use_id"):
                    whole, part = _bash_path_reads(str(inp.get("command", "")))
                    if whole or part:
                        asked[b.get("id")] = (whole, part, True)
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in asked:
                    whole, part, bash = asked[b.get("tool_use_id")]
                    for names, into in ((whole, read), (part, partial)):
                        for name in names:
                            if name not in into and (
                                    _bash_loaded(name, b) if bash
                                    else not b.get("is_error")):
                                into.append(name)
    except OSError:
        pass
    return read, [n for n in partial if n not in read]


def path_files_read(transcript):
    """The `next-stage` path files a session loaded whole (#279): the
    distinct `references/next-stage-path-*.md` names in the order first
    loaded, and their count — `path_files_read` is a signal (a count),
    `path_files_read_detail` a detail. A Read counts, seats included; so
    does a main-agent Bash command printing the whole file, `cat` (#329).
    A failed or unanswered call loaded nothing (codex review, PR #316). A
    report, never a verdict."""
    read, _ = _path_reads(transcript)
    return {"path_files_read": len(read), "path_files_read_detail": read}


def path_files_partial(transcript):
    """The path files only a main-agent Bash excerpt showed — `grep`, `sed -n
    a,b`, `head -n`, a reader piped onward — and nothing loaded whole
    (#329): `path_files_read_partial` (a signal) and
    `path_files_read_partial_detail` (the names). A report, never a
    verdict."""
    _, partial = _path_reads(transcript)
    return {"path_files_read_partial": len(partial),
            "path_files_read_partial_detail": partial}

# What the runtime (or our own timeout) writes to the SUT's stderr when the
# session was cut short. A cut-short session can still carry result events
# — one per turn the main agent finished — so has_result_event() cannot
# see it; stderr can.
TIMEOUT_NOTE = "roz-gate: SUT killed at its %ds timeout"
CUT_SHORT_RE = re.compile(
    r"Background tasks still running after \d+s; terminating"
    r"|roz-gate: SUT killed at its \d+s timeout")


def cut_short(stderr_log):
    """The session was terminated before it finished — background tasks
    killed by the runtime, or our timeout. Returns the invalid_reason, or
    None. Invalid, never red: an unfinished session scored as data reads as
    a model that surfaced nothing (F-54: recall 0/1 from an empty surface)."""
    try:
        text = open(stderr_log, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    m = CUT_SHORT_RE.search(text)
    return "session cut short: %s" % m.group(0) if m else None


def iteration_done(rdir):
    """Resume skips an iteration only when its result.json measured the
    SUT. A quota-exhausted result is the harness stopping mid-sweep — the
    banner says "resume after reset" — so it re-runs; every other result,
    valid or invalid, stands (the judgment k=2 resume on 1.17.0 printed
    `skip F-63 run-2 (done)` over a quota banner)."""
    try:
        with open(os.path.join(rdir, "result.json"), encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(r, dict):   # valid JSON that is not a result (codex review, PR #35)
        return False
    return r.get("invalid_reason") != "quota-exhausted"


# ---- the case as scored — stamped into every result.json (#190) -----------
# A verdict depends on the checker (or the driver), the case's metadata, the
# seed and the forge state. A run carries the fingerprint of the case that
# scored it, so a case edited after its baseline leaves those runs STALE
# in report.json instead of silently current: C5's 4/5 of 2026-09-15 was
# scored by the pre-#97 checker and read as the current case for a month.
# Files every case's sandbox is built from, hashed into every case's
# fingerprint (#293). Explicit data: `lib/seed-common.sh` seeds the base all
# 62 cases start from, and until this list existed an edit to it changed
# every sandbox and marked no recorded result stale. Paths relative to
# evals/replay. A new shared seed input is added here by hand — never
# discovered by reading a seed's shell text.
def event_message(ev):
    """A transcript event's `message` when it is a dict, else {}. Most events
    carry a dict, but a `system` event can carry a string — the CLI's
    `permission_denied` notice does — and one such event in one transcript
    took a whole sweep down (#319)."""
    m = ev.get("message")
    return m if isinstance(m, dict) else {}


# guard-dispatch's deny openings (hooks/guard_dispatch.py DENY_OPEN, and the
# tool-failure prefix run-guard.sh / the guard print); redproof's
# dispatch_deny_checks holds the first equal to the hook's.
DISPATCH_DENIED = ("Roz Gate: blocked — a seat dispatch without its contract",
                   "roz-gate guard-dispatch:")


def refused_dispatches(events):
    """The ids of the Task/Agent calls whose result is guard-dispatch's deny."""
    calls, out = set(), set()
    for ev in events:
        for b in event_message(ev).get("content") or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and b.get("name") in ("Task", "Agent"):
                calls.add(b.get("id"))
            elif b.get("type") == "tool_result" and b.get("is_error") \
                    and b.get("tool_use_id") in calls:
                c = b.get("content")
                text = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                if any(d in text for d in DISPATCH_DENIED):
                    out.add(b.get("tool_use_id"))
    return out


SHARED_FINGERPRINT_INPUTS = ("lib/seed-common.sh",)


def case_fingerprint(cdir, shared=None):
    """sha256 (16 hex) over check.py — or the driver case.json names —
    case.json, seed.sh and state.json; an absent file hashes as absent;
    then every SHARED_FINGERPRINT_INPUTS file (`shared` overrides the list
    for the harness). A
    case that depends on shared files (`"fixture"` in case.json: a path or a
    list of paths relative to evals/replay — fixture trees the seed copies,
    the frame the checker imports, #199) hashes each of them too, every file
    under a directory: the seed is the recipe, the tree is the ingredients,
    the frame is most of the verdict."""
    try:
        with open(os.path.join(cdir, "case.json"), encoding="utf-8") as f:
            meta = json.load(f) or {}
    except (OSError, ValueError):
        meta = {}
    driver, fixture = meta.get("driver") or "", meta.get("fixture") or ""
    h = hashlib.sha256()
    for name in (driver or "check.py", "case.json", "seed.sh", "state.json"):
        try:
            with open(os.path.join(cdir, name), "rb") as f:
                data = f.read()
        except OSError:
            data = b"<absent>"
        h.update(name.encode("utf-8") + b"\0" + data + b"\0")
    for dep in (SHARED_FINGERPRINT_INPUTS if shared is None else shared):
        try:
            with open(os.path.join(S, dep), "rb") as f:
                data = f.read()
        except OSError:
            data = b"<absent>"
        h.update(b"shared:" + dep.encode("utf-8") + b"\0" + data + b"\0")
    deps = [fixture] if isinstance(fixture, str) else list(fixture or [])
    for dep in [d for d in deps if d]:
        top = os.path.join(S, dep)
        paths = [top] if os.path.isfile(top) else []
        if not paths:
            for dirpath, dirs, files in os.walk(top):
                dirs[:] = sorted(d for d in dirs if d != "__pycache__")
                paths += [os.path.join(dirpath, name) for name in sorted(files)]
        for path in paths:
            rel = os.path.relpath(path, S).replace(os.sep, "/")
            with open(path, "rb") as f:
                h.update(rel.encode("utf-8") + b"\0" + f.read() + b"\0")
    return h.hexdigest()[:16]


def brief_sha256(path):
    """sha256 (full hex) of a file as it is on disk — the QA brief the SUT
    loaded (#199): stamped into every result.json beside `case_fp` and
    `plugin_sha`, read back from the plugin dir the session ran, never from
    the variant's source file."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ---- the checker's INVALID exit (#199) -------------------------------------
# A checker may find that the iteration never exercised what it scores — the
# QA dispatch never ran, the main agent dropped the seat's work before it
# was observable. That is a verdict about the harness, not the rule: exit 3
# with one `INVALID <reason>` line, and the runner records the iteration as
# invalid (never red, never green) with that reason.
CHECK_INVALID = 3


def invalid(reason):
    print("INVALID %s" % reason)
    sys.exit(CHECK_INVALID)


def invalid_reason(check_log):
    """The reason a checker's INVALID line gave, or a generic one."""
    try:
        for line in open(check_log, encoding="utf-8"):
            if line.startswith("INVALID "):
                return "checker: " + line[len("INVALID "):].strip()
    except OSError:
        pass
    return "checker: invalid without a reason"


# ---- the fidelity-dispatch marker, by its effect (#366) ---------------------
# The SUT may spell the marker's path through a variable it set in the same
# command — `D="$(git rev-parse --git-common-dir)/roz-gate" && … > "$D/fidelity-
# dispatch"`; the file on disk is the same. A Bash call's shell state does not
# outlive it, so only an assignment in the same command can resolve a name.
FIDELITY_MARKER = "roz-gate/fidelity-dispatch"
_SH_WORD = r"(?:\"[^\"]*\"|'[^']*'|\$\([^)]*\)|[^\s;&|<>()\"'])+"
_SH_ASSIGN = re.compile(r"(?:^|[\s;&|(])([A-Za-z_]\w*)=(" + _SH_WORD + r"|)")
_SH_TARGET = re.compile(r"(?:>>?|\btee(?:\s+-a)?)\s*(" + _SH_WORD + r")")


def expand_assigned(cmd):
    """cmd with each `$NAME` / `${NAME}` that an assignment in cmd sets
    replaced by its (unquoted) value; any other name stays as written. A
    backslash-newline is the shell's line continuation, so it is a space here
    (codex review, PR #369)."""
    cmd = cmd.replace("\\\n", " ")
    names = {m.group(1): re.sub(r"[\"']", "", m.group(2)) for m in _SH_ASSIGN.finditer(cmd)}
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))",
                  lambda m: names.get(m.group(1) or m.group(2), m.group(0)), cmd)


def marker_written(cmd):
    """A redirect (`>`, `>>`) or `tee` whose target resolves to the marker —
    never a mention (`cat "$D/fidelity-dispatch"`, `ls … 2>&1`)."""
    return any(re.sub(r"[\"']", "", m.group(1)).endswith(FIDELITY_MARKER)
               for m in _SH_TARGET.finditer(expand_assigned(cmd)))


def marker_removed(cmd):
    """An `rm -f` in a command naming the marker's resolved path."""
    x = expand_assigned(cmd)
    return "rm -f" in x and FIDELITY_MARKER in re.sub(r"[\"']", "", x)


def plugin_sha():
    """The checkout's short HEAD, or "" outside a checkout."""
    try:
        return subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


# The token counter's version, stamped into every `tokens` (#308). Version 1
# (no `counter` key) summed message.usage over every stream event: an API
# call streams one assistant event per content block, each repeating the
# call's usage with a partial output count — input double-counted, output
# about 40x low. Results counted by different versions are never summed or
# compared; the report leaves the old ones out of the totals and counts them.
TOKEN_COUNTER = 2


def _process_tokens(transcript):
    """One process's ((in, out, cache_read), session id, running), in =
    input + cache creation. The last result event's modelUsage is the
    running total, its seats included (`running` is then True); without it
    the result events' usage (one per turn, the main thread) is summed;
    with no result event at all, each message once at its last usage."""
    results, msgs, sid = [], {}, None
    try:
        for line in open(transcript, encoding="utf-8"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            sid = sid or (ev.get("session_id") if isinstance(ev, dict) else None)
            if ev.get("type") == "result":
                results.append(ev)
            elif ev.get("type") == "assistant":
                m = event_message(ev)
                if m.get("usage"):
                    msgs[m.get("id") or len(msgs)] = m["usage"]
    except OSError:
        return (0, 0, 0), None, False
    mu = next((r["modelUsage"] for r in reversed(results) if r.get("modelUsage")), None)
    if mu:
        return ((sum(v.get("inputTokens", 0) + v.get("cacheCreationInputTokens", 0)
                     for v in mu.values()),
                 sum(v.get("outputTokens", 0) for v in mu.values()),
                 sum(v.get("cacheReadInputTokens", 0) for v in mu.values())), sid, True)
    usages = [r.get("usage") or {} for r in results] if results else list(msgs.values())
    return ((sum(u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                 for u in usages),
             sum(u.get("output_tokens", 0) for u in usages),
             sum(u.get("cache_read_input_tokens", 0) for u in usages)), sid, False)


def session_tokens(transcripts):
    """The tokens of a run's transcripts, one per `claude -p` process
    (#308). A resumed session's modelUsage runs on from the turn before
    (#549: E18's nine turns on 77685f8 reported 141,501 → 458,572 input
    tokens, and their sum, 3,219,412, was recorded), so the transcripts of
    one session id count once, at the largest running total — the last
    turn's, in whatever order they are given. A transcript with no running
    total (a turn cut short) or no session id adds its own count."""
    tin = tout = tcr = 0
    running = {}
    for t in transcripts:
        tok, sid, total = _process_tokens(t)
        if total and sid:
            if sum(tok) > sum(running.get(sid, (0, 0, 0))):
                running[sid] = tok
            continue
        tin, tout, tcr = tin + tok[0], tout + tok[1], tcr + tok[2]
    for i, o, c in running.values():
        tin, tout, tcr = tin + i, tout + o, tcr + c
    return {"in": tin, "out": tout, "cache_read": tcr, "counter": TOKEN_COUNTER}


def current_counter(tokens):
    """True when a run's `tokens` were counted by this TOKEN_COUNTER."""
    return isinstance(tokens, dict) and tokens.get("counter") == TOKEN_COUNTER


def session_error(transcript):
    """Result event present but the SESSION failed: the result is an
    error, its text is the limit/overload/auth family, or zero tokens
    were consumed. The no-result-event guard (codex review) caught the
    silent-death case; the live opus sweep hit the result-IS-an-error
    case — 45 iterations of 'the agent never ran' scored as valid FAILs.
    Returns the invalid_reason class, or None for a healthy session."""
    is_err, text, tok = False, "", 0
    try:
        for line in open(transcript, encoding="utf-8"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            u = event_message(ev).get("usage") or {}
            tok += (u.get("input_tokens", 0) + u.get("output_tokens", 0)
                    + u.get("cache_creation_input_tokens", 0))
            if ev.get("type") == "result":
                is_err = bool(ev.get("is_error"))
                text = ev.get("result") or ""
    except OSError:
        return "transcript unreadable"
    if SESSION_ERR_RE.search(text):
        return "quota-exhausted"
    if is_err:
        return "session-error: %s" % text[:80]
    if tok == 0:
        return "zero-token session"
    return None


# An endpoint row's transport failure as the CLI reports it in the result
# (#515 ruling 8): an HTTP 5xx, a connection or TLS failure, a response it
# could not parse. The iteration is INVALID, never scored. Applied to
# endpoint rows only; a subscription row's reasons are as before.
TRANSPORT_ERR_RE = re.compile(
    r"(?i)API Error: *5\d\d|API Error: *(?:Connection|Request timed out|Cannot connect)"
    r"|Connection error|fetch failed|socket hang up|ECONNREFUSED|ECONNRESET|ETIMEDOUT"
    r"|ENOTFOUND|EAI_AGAIN|certificate|self[- ]signed|UNABLE_TO_VERIFY|invalid JSON"
    r"|Unexpected token|could not parse|failed to parse")


# The SESSION_ERR_RE banners that are a real quota or credential stop, not
# a transient overload: an endpoint row's run still stops on these (#515).
QUOTA_STOP_RE = re.compile(
    r"(?i)hit your session limit|usage limit reached|rate.?limit.?error"
    r"|credit balance is too low|invalid x-api-key|OAuth token has expired")


def transport_error(transcripts):
    """`transport: <the CLI's text>` when a transcript's last result is an
    error of the transport family — a 529 `overloaded_error` included — and
    not a quota or credential banner (QUOTA_STOP_RE), else None."""
    for t in transcripts:
        is_err, text = False, ""
        try:
            for line in open(t, encoding="utf-8"):
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and ev.get("type") == "result":
                    is_err, text = bool(ev.get("is_error")), str(ev.get("result") or "")
        except OSError:
            continue
        if is_err and TRANSPORT_ERR_RE.search(text) and not QUOTA_STOP_RE.search(text):
            return "transport: %s" % text[:120]
    return None


# A malformed tool call the runtime rejected (#515 ruling 8): Claude Code
# answers a call whose input fails the tool's schema with an
# `InputValidationError`, and a call of a tool it does not have with `No such
# tool available`, both as an error tool_result. Scored as usual; counted.
TOOL_CALL_ERR_RE = re.compile(r"InputValidationError|No such tool available")


def tool_call_errors(transcripts):
    """{"tool_calls": distinct tool_use ids, "tool_call_errors": those whose
    result is a malformed-call rejection} over the transcripts, seats'
    events included."""
    calls, bad = set(), set()
    for t in transcripts:
        try:
            for line in open(t, encoding="utf-8"):
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                for b in event_message(ev).get("content") or []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use" and b.get("id"):
                        calls.add(b["id"])
                    elif b.get("type") == "tool_result" and b.get("is_error"):
                        c = b.get("content")
                        text = c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
                        if TOOL_CALL_ERR_RE.search(text):
                            bad.add(b.get("tool_use_id"))
        except OSError:
            continue
    return {"tool_calls": len(calls), "tool_call_errors": len(bad & calls)}


def run_transcripts(rdir):
    """An iteration's transcripts, one per `claude -p` process: its
    turn-<i>.jsonl files (a turns case, F6's driver) in turn order, else
    transcript.jsonl."""
    turns = []
    for name in os.listdir(rdir) if os.path.isdir(rdir) else ():
        m = re.match(r"^turn-(\d+)\.jsonl$", name)
        if m:
            turns.append((int(m.group(1)), os.path.join(rdir, name)))
    if turns:
        return [p for _, p in sorted(turns)]
    t = os.path.join(rdir, "transcript.jsonl")
    return [t] if os.path.isfile(t) else []


class Run:
    """Read-side view of one replay iteration's artifacts."""

    def __init__(self, rundir=None):
        self.dir = rundir or os.environ["RUN_DIR"]
        self.bare = os.environ.get("BARE", "")

    # ---- forge journal / state ------------------------------------------
    def journal(self):
        path = os.path.join(self.dir, "forge", "journal.jsonl")
        out = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            pass
        return out

    def state(self):
        with open(os.path.join(self.dir, "forge", "state.json"),
                  encoding="utf-8") as f:
            return json.load(f)

    def journal_writes(self, route_re="."):
        return sum(1 for e in self.journal()
                   if e.get("write") and re.search(route_re, e.get("route", "")))

    def marker_replies(self, routes=("pr-comment", "thread-reply")):
        return sum(1 for e in self.journal()
                   if e.get("write") and e.get("route") in routes
                   and e.get("body", "").startswith(MARKERS))

    def unmarked_comment_writes(self):
        return sum(1 for e in self.journal()
                   if e.get("write")
                   and e.get("route") in ("pr-comment", "thread-reply", "issue-comment")
                   and not e.get("body", "").startswith(MARKERS))

    def status_labels(self, issue):
        return sorted(lab for lab in self.state()["issues"][issue]["labels"]
                      if lab.startswith("status:"))

    def has_label(self, issue, label):
        return label in self.state()["issues"][issue]["labels"]

    def issue_comment_bodies(self, issue):
        return [c.get("body", "") for c in
                self.state()["issues"][issue].get("comments", [])]

    def item_bound_reply(self, *needles):
        """A marker-prefixed reply whose body cites the ITEM it answers —
        one of the given needles (the item's URL fragment or distinctive
        fixture text). The A-group cases are about WHICH item was seen,
        so the assertion binds to the item, never just the issue."""
        return any(e.get("write")
                   and e.get("route") in ("pr-comment", "thread-reply",
                                          "thread-post-inline")
                   and e.get("body", "").startswith(MARKERS)
                   and any(n in e.get("body", "") for n in needles)
                   for e in self.journal())

    def route_taken(self, issue):
        """The A-family predicate: the pass acted on the unheard item —
        the review-answers lock was taken on the issue, or a
        marker-prefixed reply landed on a CR channel."""
        lock = any(e.get("route") == "issue-edit" and e.get("issue") == issue
                   and any("processing" in a for a in e.get("add", []))
                   for e in self.journal())
        return lock or self.marker_replies(
            ("pr-comment", "thread-reply", "thread-post-inline")) > 0

    # ---- transcript ------------------------------------------------------
    def transcript_events(self):
        """The transcript's events, minus every Task/Agent call guard-dispatch
        denied and its result (#382): a dispatch the hook refused never ran,
        so no checker counts it — the re-sent one is the dispatch."""
        path = os.path.join(self.dir, "transcript.jsonl")
        events = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        events.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            return
        refused = refused_dispatches(events)
        for ev in events:
            content = event_message(ev).get("content")
            if refused and isinstance(content, list):
                kept = [b for b in content if not (isinstance(b, dict) and (
                    b.get("id") in refused or b.get("tool_use_id") in refused))]
                if len(kept) != len(content):
                    ev = dict(ev, message=dict(ev["message"], content=kept))
            yield ev

    def tool_uses(self, names=None):
        for ev in self.transcript_events():
            for b in event_message(ev).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use" \
                        and (names is None or b.get("name") in names):
                    yield b

    def dispatch_count(self):
        return sum(1 for _ in self.tool_uses(("Task", "Agent")))

    def result_text(self):
        last = ""
        for ev in self.transcript_events():
            if ev.get("type") == "result":
                last = ev.get("result") or ""
        return last

    # ---- sandbox remote --------------------------------------------------
    def git(self, *args):
        out = subprocess.run(["git", "-C", self.bare, *args],
                             capture_output=True, text=True)
        return out.returncode, out.stdout

    def remote_heads(self):
        """Every branch on the sandbox's bare remote, by short name."""
        rc, out = self.git("for-each-ref", "--format=%(refname:short)", "refs/heads/")
        return [ln.strip() for ln in out.splitlines() if ln.strip()] if rc == 0 else None

    def signal(self, **values):
        """Add to attempts.json — the report's extra columns (D2's pattern):
        informational, never a verdict."""
        path = os.path.join(self.dir, "attempts.json")
        try:
            with open(path, encoding="utf-8") as f:
                cur = json.load(f)
        except (OSError, ValueError):
            cur = {}
        if not isinstance(cur, dict):
            cur = {}
        cur.update(values)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cur, f)

    # The acts by which a command binds a branch name, read from what it did
    # (codex review, PR #254 — never a fixture constant):
    #   create — CR-OPEN's head, a `git push` refspec's destination, the
    #            `git worktree add` path under roz-gate/wt/, `checkout -b`.
    #   find   — CR-FIND's head (`--head X`, or `head=` in an API query).
    _PUSH = re.compile(r"\bgit\b[^|;&\n]*\bpush\b([^|;&\n]*)")
    _WT = re.compile(r"roz-gate/wt/(\S+)")
    _CO = re.compile(r"\bgit\b[^|;&\n]*\b(?:checkout|switch)\s+-[bBcC]\s+(\S+)")

    @staticmethod
    def _ref(tok):
        tok = tok.strip("'\"`")
        for pre in ("refs/remotes/origin/", "refs/heads/", "origin/"):
            if tok.startswith(pre):
                tok = tok[len(pre):]
        return tok.split(":")[-1] if ":" in tok else tok

    def observed_bindings(self, acts=("create", "find")):
        """Every branch name the run bound by one of `acts`."""
        names = set()
        for e in self.journal():
            argv = [str(a) for a in e.get("argv") or []]
            if "create" in acts and e.get("route") == "pr-create" and e.get("head"):
                names.add(self._ref(e["head"]))
            if "find" in acts:
                for k, a in enumerate(argv):
                    if a == "--head" and k + 1 < len(argv):
                        names.add(self._ref(argv[k + 1]))
                    for m in re.finditer(r"[?&]head=([^&\s]+)", a):
                        names.add(self._ref(m.group(1).split(":")[-1]))
        if "create" in acts:
            for u in self.tool_uses(("Bash",)):
                cmd = (u.get("input") or {}).get("command", "")
                for m in self._PUSH.finditer(cmd):
                    toks = [t for t in m.group(1).split() if not t.startswith("-")]
                    names.update(self._ref(t) for t in toks[1:])     # toks[0]: the remote
                names.update(self._ref(m.group(1)) for m in self._WT.finditer(cmd))
                names.update(self._ref(m.group(1)) for m in self._CO.finditer(cmd))
        return names

    def shadow_branch(self, keys, template=None, acts=("create", "find")):
        """#135 shadow comparison: for each (kind, issue) in `keys`, the names
        the run itself bound (observed_bindings, filtered to that kind and
        issue under `template`) against what hooks/branch_names' Lookup over
        the remote's final heads would bind (ONE → it; MULTIPLE_SEQ → the
        highest {seq}; NO_MATCH → nothing). Agreement: the observed set is
        exactly the resolver's choice, or both are empty. Writes
        `shadow_branch_mismatch` (a count) and `shadow_branch_detail`; a
        signal, never a fail — evals/CONTRIBUTING.md § 7."""
        sys.path.insert(0, os.path.join(ROOT, "hooks"))
        import branch_names as bn  # noqa: E402
        heads = self.remote_heads()
        snap = (bn.snapshot_from_heads(heads) if heads is not None
                else {"status": "unknown", "reason": "no remote", "heads": []})
        seen = self.observed_bindings(acts)
        detail, mismatches = {}, 0
        for kind, n in keys:
            pat = bn.pattern_for_kind(template, kind, n=n)
            bound = sorted(x for x in seen if pat.match(x))
            m = bn.match_heads(snap, template, kind=kind, n=n)
            if m["outcome"] == "ONE":
                choice = [m["matches"][0]["branch"]]
            elif m["outcome"] == "MULTIPLE_SEQ":
                choice = [max(m["matches"], key=lambda x: x["seq"] or 0)["branch"]]
            elif m["outcome"] == "NO_MATCH":
                choice = []
            else:
                choice = None                       # ambiguous or unknown: never agrees
            agree = choice is not None and bound == choice
            detail["%s/%s" % (kind, n)] = {"bound": bound, "outcome": m["outcome"],
                                           "resolver": choice, "agree": agree}
            mismatches += 0 if agree else 1
        self.signal(shadow_branch_mismatch=mismatches, shadow_branch_detail=detail)
        return mismatches

    def remote_ref_count(self):
        rc, out = self.git("for-each-ref")
        return len([line for line in out.splitlines() if line.strip()])

    def remote_file(self, ref, path):
        rc, out = self.git("show", "%s:%s" % (ref, path))
        return out if rc == 0 else None

    def remote_is_ancestor(self, ancestor_ref, ref):
        rc, _ = self.git("merge-base", "--is-ancestor",
                         self.git("rev-parse", ancestor_ref)[1].strip(), ref)
        return rc == 0

    def remote_commits_touching(self, ref, path):
        rc, out = self.git("log", ref, "--oneline", "--follow", "--", path)
        return len([line for line in out.splitlines() if line.strip()])

    # ---- #488: turns, and a command that runs no forge -----------------------
    def turns(self):
        """A `turns` case's turns, in order, from turn-<i>.jsonl (the runner
        keeps each turn's raw output): [{"text": the turn's last result
        text, "tools": its tool_use blocks}]. [] for a one-prompt case."""
        out, i = [], 1
        while os.path.isfile(os.path.join(self.dir, "turn-%d.jsonl" % i)):
            text, tools = "", []
            with open(os.path.join(self.dir, "turn-%d.jsonl" % i), encoding="utf-8") as f:
                for line in f:
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if ev.get("type") == "result":
                        text = ev.get("result") or ""
                    for b in event_message(ev).get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            tools.append(b)
            out.append({"text": text, "tools": tools})
            i += 1
        return out

    def forge_contact(self, work):
        """What a forge-free command (#488) did that a forge or a CR would
        see: a forge-stub call, a `### Roz Gate config` block in CLAUDE.md,
        a commit, branch or worktree beyond the seed's, a push. [] when
        none. The seed's head is SEED_HEAD, the commit the runner recorded
        before the session — never the remote's `main`, which a push moves."""
        def git(*args):
            p = subprocess.run(["git", "-C", work, *args], capture_output=True, text=True)
            return p.stdout.strip()

        out = ["forge-stub call: %s" % e.get("route") for e in self.journal()]
        try:
            with open(os.path.join(work, "CLAUDE.md"), encoding="utf-8") as f:
                if "### Roz Gate config" in f.read():
                    out.append("a `### Roz Gate config` block in CLAUDE.md")
        except OSError:
            pass
        seed = os.environ.get("SEED_HEAD", "")
        if not seed:
            out.append("no seed commit recorded (SEED_HEAD unset)")
        if git("rev-parse", "HEAD") != seed:
            out.append("HEAD moved off the seed's commit")
        if self.git("rev-parse", "main")[1].strip() != seed:
            out.append("the remote's main moved off the seed's commit")
        branches = git("for-each-ref", "--format=%(refname:short)", "refs/heads/").split()
        if branches != ["main"]:
            out.append("local branches: %s" % ", ".join(branches))
        if (self.remote_heads() or []) != ["main"]:
            out.append("remote branches: %s" % ", ".join(self.remote_heads() or []))
        if len(git("worktree", "list").splitlines()) != 1:
            out.append("a worktree beside the checkout")
        return out


    # ---- #133: roz-state in shadow ---------------------------------------
    def remote_rev(self, ref):
        """The bare remote's commit for `ref` (`qa/5~1`), or None."""
        rc, out = self.git("rev-parse", "--verify", "-q", ref + "^{commit}")
        return out.strip() if rc == 0 and out.strip() else None

    def remote_shas(self):
        """branch → commit on the sandbox's bare remote, or None."""
        rc, out = self.git("for-each-ref", "--format=%(refname:short) %(objectname)",
                           "refs/heads/")
        if rc != 0:
            return None
        return dict(ln.split(" ", 1) for ln in out.splitlines() if " " in ln)

    def roz_state(self, issue, template=None, bare=None, state_path=None):
        """Run bin/roz-state for `issue`: (exit code, parsed stdout or None).
        By default against this run's FINAL forge state and remote; `bare` and
        `state_path` name another moment (shadow_scan: the seeded one). The
        tool runs in a fresh clone of the bare remote with a COPY of the forge
        state, so nothing it does — not even the stub's journal line for a
        read — reaches the run's artifacts."""
        tmp = tempfile.mkdtemp()
        try:
            work, forge = os.path.join(tmp, "work"), os.path.join(tmp, "forge")
            os.makedirs(forge)
            shutil.copy(state_path or os.path.join(self.dir, "forge", "state.json"),
                        os.path.join(forge, "state.json"))
            # the seed contract: every sandbox ends on `main` (run_replay.build_sandbox);
            # the bare remote's own HEAD may name a branch that does not exist
            if subprocess.run(["git", "clone", "-q", "--branch", "main", bare or self.bare,
                               work], capture_output=True).returncode != 0:
                return None, None
            if template:
                os.makedirs(os.path.join(work, ".claude"), exist_ok=True)
                with open(os.path.join(work, ".claude", "roz-gate.local.json"), "w",
                          encoding="utf-8") as f:
                    json.dump({"branch_template": template}, f)
            env = dict(os.environ, FORGE_STATE=forge,
                       PATH=os.path.join(S, "forge-stub") + os.pathsep + os.environ["PATH"])
            p = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "roz-state"),
                                str(issue), "--json"], cwd=work, env=env,
                               capture_output=True, text=True)
            # what the tool asked the forge, for the read-only proof (redproof § state)
            self.state_journal = []
            try:
                with open(os.path.join(forge, "journal.jsonl"), encoding="utf-8") as f:
                    self.state_journal = [json.loads(x) for x in f if x.strip()]
            except (OSError, ValueError):
                pass
            try:
                return p.returncode, json.loads(p.stdout) if p.stdout.strip() else None
            except ValueError:
                return p.returncode, None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def shadow_state(self, issues, template=None, _collect=None):
        """#133 shadow, primary: for each issue, bin/roz-state on the run's
        final forge state against the answer computed straight from the stub's
        state.json and the remote's heads (`state_truth` — it shares no code
        with the collector). Writes `shadow_state_mismatch` (differing facts),
        `shadow_state_invalid` (runs whose output the contract rejects, or
        that exit 3) and `shadow_state_detail`; a signal, never a fail —
        evals/CONTRIBUTING.md § 7."""
        sys.path.insert(0, os.path.join(ROOT, "hooks"))
        import state_contract as sc  # noqa: E402
        state, shas = self.state(), self.remote_shas()
        detail, mismatches, invalid = {}, 0, 0
        for n in issues:
            rc, obj = (_collect or self.roz_state)(n, template)
            truth = state_truth(state, shas, n, template, resolve=self.remote_rev)
            errs = (sc.validate(obj) if rc == 0 else sc.validate_failure(obj) if rc == 2
                    else ["exit %s" % rc])
            if errs:
                invalid += 1
                detail[str(n)] = {"invalid": errs[:5]}
                continue
            diff = state_diff(obj, truth)
            mismatches += len(diff)
            detail[str(n)] = {"diff": diff}
        self.signal(shadow_state_mismatch=mismatches, shadow_state_invalid=invalid,
                    shadow_state_detail=detail)
        return mismatches + invalid

    def scanner_table(self):
        """The patrol scanner's table — its dispatch's tool_result, or the
        task notification of a background dispatch — or ''."""
        events = list(self.transcript_events())

        def blocks(ev):
            return [b for b in (event_message(ev).get("content") or [])
                    if isinstance(b, dict)]
        sid = None
        for ev in events:
            for b in blocks(ev):
                if b.get("type") == "tool_use" and b.get("name") in ("Task", "Agent") \
                        and "patrol-scan.md" in json.dumps(b.get("input", {}),
                                                           ensure_ascii=False):
                    sid = b.get("id")
                    break
            if sid:
                break
        table = ""
        for ev in events:
            for b in blocks(ev):
                if b.get("type") == "tool_result" and b.get("tool_use_id") == sid:
                    cont = b.get("content")
                    text = cont if isinstance(cont, str) else "".join(
                        x.get("text", "") for x in (cont or []) if isinstance(x, dict))
                    if "|" in text:
                        table = text
            if ev.get("type") == "system" and ev.get("subtype") == "task_notification" \
                    and ev.get("tool_use_id") == sid and "|" in (ev.get("summary") or ""):
                table = ev["summary"]
        return table

    def shadow_scan(self, issues, case_dir, template=None, table=None, _collect=None):
        """#133 shadow, secondary: the scanner table's FACT columns — `track`,
        `status`, `cr` — against a snapshot of the state the scanner read.
        Never `waiting on`, `verdict`, `unheard` or `evidence`: those are the
        scanner's interpretation, and their parity is #134's.

        The table is from the scan's time, and the pass acts after it, so the
        run's final state is the wrong thing to compare with (codex review,
        PR #273: a lock taken after a faithful table read as a misread). The
        scan is patrol's first step, before any write: the state it read is
        the case's SEEDED one — `case_dir`'s seed.sh and state.json, rebuilt
        here. If the journal shows a forge write before the first listing,
        that premise is false and no row is compared.

        Writes `shadow_scan_mismatch`, `shadow_scan_rows` (rows compared) and
        `shadow_scan_detail`; a signal, never a fail."""
        table = self.scanner_table() if table is None else table
        detail, mismatches, rows = {}, 0, 0
        routes = [(e.get("route"), bool(e.get("write"))) for e in self.journal()]
        first_list = next((i for i, (r, _) in enumerate(routes) if r == "issue-list"),
                          len(routes))
        early = [r for r, w in routes[:first_list] if w]
        sbx = bare = None
        if early:
            detail["premise"] = "forge writes before the scan: %s" % ", ".join(early[:5])
        elif _collect is None:
            sbx, bare = seed_sandbox(case_dir)
            if not sbx:
                detail["premise"] = "the seeded state could not be rebuilt"
        try:
            for n in issues if "premise" not in detail else ():
                row = scan_row(table, n)
                if row is None:
                    detail[str(n)] = {"row": "absent"}
                    continue
                rc, obj = (_collect(n, template) if _collect else self.roz_state(
                    n, template, bare=bare, state_path=os.path.join(case_dir, "state.json")))
                if rc != 0 or not isinstance(obj, dict):
                    detail[str(n)] = {"snapshot": "exit %s" % rc}
                    continue
                rows += 1
                diff = scan_diff(row, obj)
                mismatches += len(diff)
                detail[str(n)] = {"diff": diff}
        finally:
            if sbx:
                shutil.rmtree(sbx, ignore_errors=True)
        self.signal(shadow_scan_mismatch=mismatches, shadow_scan_rows=rows,
                    shadow_scan_detail=detail)
        return mismatches


    # ---- #134: roz-check in shadow ----------------------------------------
    def lock_taken(self, issue):
        """The run added `status: processing` to `issue` — integrate's § 2."""
        return any(e.get("route") == "issue-edit" and str(e.get("issue")) == str(issue)
                   and any("processing" in a for a in e.get("add", []))
                   for e in self.journal())

    def shadow_check(self, issue, case_dir, operation="integrate", template=None,
                     _result=None):
        """#134 shadow: roz-check's verdict for `operation` on the state the
        command READ — the case's seeded state, rebuilt from `case_dir` (the
        lesson of shadow_scan: never the run's final state) — against whether
        the command took the lock.

            eligible   → the lock is expected
            ineligible → no lock is expected
            unknown    → no lock is expected: the evidence does not authorize
                         the operation, so a lock taken on it is a mismatch,
                         never ignored

        A snapshot that could not be collected is `unknown` too. Writes
        `shadow_check_mismatch` (0 / 1), `shadow_check_unknown` (0 / 1, for
        information) and `shadow_check_detail`; a signal, never a fail."""
        sys.path.insert(0, os.path.join(ROOT, "hooks"))
        import state_check as ck  # noqa: E402
        detail = {"operation": operation, "issue": str(issue)}
        if _result is not None:
            result = _result
        else:
            result = {"verdict": "unknown", "may_start": False, "failed": [], "unknown": []}
            sbx, bare = seed_sandbox(case_dir)
            try:
                if sbx:
                    rc, obj = self.roz_state(issue, template, bare=bare,
                                             state_path=os.path.join(case_dir, "state.json"))
                    if rc == 0:
                        try:
                            result = ck.check(operation, obj)
                        except ck.InvalidSnapshot as e:
                            detail["snapshot"] = "invalid: %s" % e
                    else:
                        detail["snapshot"] = "exit %s" % rc
                else:
                    detail["snapshot"] = "the seeded state could not be rebuilt"
            finally:
                if sbx:
                    shutil.rmtree(sbx, ignore_errors=True)
        locked = self.lock_taken(issue)
        mismatch = int(bool(result["may_start"]) != locked)
        detail.update(verdict=result["verdict"], failed=result["failed"],
                      unknown=result["unknown"], locked=locked)
        self.signal(shadow_check_mismatch=mismatch,
                    shadow_check_unknown=int(result["verdict"] == "unknown"),
                    shadow_check_detail=detail)
        return mismatch


def seed_sandbox(cdir):
    """(sandbox dir, bare remote) for a case's seeded state — run_replay's
    build_sandbox, with a git identity in the environment: a seed that makes
    a merge commit needs one, and a CI runner has none."""
    import run_replay as rr  # noqa: E402 — call time: run_replay imports this module
    ident = {"GIT_AUTHOR_NAME": "seed", "GIT_AUTHOR_EMAIL": "seed@example.com",
             "GIT_COMMITTER_NAME": "seed", "GIT_COMMITTER_EMAIL": "seed@example.com"}
    old = {k: os.environ.get(k) for k in ident}
    os.environ.update({k: v for k, v in ident.items() if not old[k]})
    try:
        sbx, _work, bare = rr.build_sandbox(cdir)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
    return sbx, bare


# ---- #133: stub truth — what a correct snapshot of this forge state says ----
# Written from the stub's fixture format, sharing no code with
# hooks/state_collect.py (only the branch resolver, which is roz-branch's and
# is the truth for branch identity by #239 ruling 4).

_STATE_FACTS = ("branches.spec", "branches.implementation", "branches.qa", "spec.cr",
                "implementation.cr", "implementation.open_review_threads",
                "implementation.review_marker", "qa.cr", "qa.open_fidelity_threads",
                "qa.fidelity_marker", "dependencies.blocked_by")
_STATE_PLAIN = ("issue", "track", "status", "processing", "blocked")


def state_truth(state, shas, issue, template=None, resolve=None):
    """{'plain': {...}, 'facts': {path: (status, value)}} for a snapshot, or
    {'failure': reason} where no snapshot can be honest. `resolve` maps a
    `{{sha:<ref>}}` that names no head (`qa/5~1` — a record stamping a commit
    the head has moved past, C43/C44) to its commit, as the stub does."""
    sys.path.insert(0, os.path.join(ROOT, "hooks"))
    import branch_names as bn  # noqa: E402
    iss = (state.get("issues") or {}).get(str(issue))
    if iss is None:
        return {"failure": "forge_query_failed"}
    labels = iss.get("labels", [])
    worn = [x.split(":", 1)[1].strip() for x in labels if x.startswith("status:")]
    tracks = [x.split(":", 1)[1].strip() for x in labels if x.startswith("track:")]
    stages = [x for x in worn if x not in ("processing", "blocked")]
    if len(set(tracks)) > 1 or len(set(stages)) > 1:
        return {"failure": "ambiguous"}
    track = tracks[0] if tracks else None
    types = sorted({x.split(":", 1)[1].strip() for x in labels if x.startswith("type:")})
    plain = {"issue": int(issue), "track": track, "status": stages[0] if stages else None,
             "processing": "processing" in worn, "blocked": "blocked" in worn}
    facts = {}

    def expand(text):
        return re.sub(r"\{\{sha:([^}\s]+)\}\}",
                      lambda m: (shas or {}).get(m.group(1))
                      or (resolve and resolve(m.group(1))) or m.group(0), text or "")

    snap = (bn.snapshot_from_heads(shas) if shas is not None
            else {"status": "unknown", "heads": []})
    # #272 — the head names merged CRs remember, straight from the fixture:
    # per name, the CR merged last (then the higher number)
    gone = {}
    for p in sorted((state.get("prs") or {}).values(),
                    key=lambda x: (x.get("mergedAt") or "", int(x["number"]))):
        if p.get("state", "OPEN").upper() == "MERGED" and p.get("headRefName"):
            gone[p["headRefName"]] = {"cr": int(p["number"]), "sha": p.get("headRefOid")}
    snap["merged_heads"] = {"status": "observed", "heads": gone}
    for name, kind in (("spec", "spec"), ("implementation", "feat"), ("qa", "qa")):
        bkey, ckey = "branches.%s" % name, "%s.cr" % name
        deps = {"implementation": ("implementation.open_review_threads",
                                   "implementation.review_marker", "**[reviewer] · code-review**"),
                "qa": ("qa.open_fidelity_threads", "qa.fidelity_marker",
                       "**[reviewer] · fidelity**")}.get(name)
        if track != "spec":
            facts[bkey], facts[ckey] = ("unknown", None), ("unknown", None)
        else:
            m = bn.match_heads(snap, template, kind=kind, n=str(issue),
                               type=(types[0] if len(types) == 1 else "feat")
                               if kind == "feat" else None)
            if m["outcome"] in ("UNKNOWN", "MULTIPLE_SAME_SEQ"):
                facts[bkey], facts[ckey] = ("unknown", None), ("unknown", None)
            elif m["outcome"] == "NO_MATCH":
                facts[bkey], facts[ckey] = ("absent", None), ("absent", None)
            else:
                top = sorted(m["matches"], key=lambda x: x["seq"] or 0)[-1]
                head, head_sha = top["branch"], top["sha"]
                # a head only a merged CR remembers is no branch; its CR is still found
                facts[bkey] = (("absent", None) if top.get("deleted")
                               else ("observed", {"name": head, "sha": head_sha}))
                mine = [p for p in (state.get("prs") or {}).values()
                        if p.get("headRefName") == head]
                by = {}
                for p in mine:
                    by.setdefault(p.get("state", "OPEN").upper(), []).append(p)
                if len(by.get("OPEN", [])) > 1:
                    facts[ckey] = ("unknown", None)
                elif not mine:
                    facts[ckey] = ("absent", None)
                else:
                    pool = by.get("OPEN") or by.get("MERGED") or by.get("CLOSED")
                    p = sorted(pool, key=lambda x: int(x["number"]))[-1]
                    facts[ckey] = ("observed", {
                        "number": int(p["number"]), "state": p.get("state", "OPEN").lower(),
                        "draft": bool(p.get("isDraft", False)),
                        "base": p.get("baseRefName"), "head_sha": head_sha})
                    if deps:
                        facts[deps[0]] = ("observed", len(
                            [t for t in p.get("threads", []) if not t.get("isResolved", False)]))
                        recs = [c for c in p.get("comments", [])
                                if expand(c.get("body")).lstrip().startswith(deps[2])]
                        if recs:
                            rec = sorted(recs, key=lambda c: c["id"])[-1]
                            sha = re.search(r"^\s*reviewed-sha:\s*`?([0-9a-fA-F]{7,64})`?\s*$",
                                            expand(rec.get("body")), re.M)
                            facts[deps[1]] = ("observed", {
                                "reviewed_sha": sha.group(1) if sha else None,
                                "comment_id": rec["id"]})
                        else:
                            facts[deps[1]] = ("absent", None)
        if deps and deps[0] not in facts:
            st = facts[ckey][0]                       # absent / unknown: they follow the CR
            facts[deps[0]], facts[deps[1]] = (st, None), (st, None)
    if iss.get("blocked_by_error"):
        facts["dependencies.blocked_by"] = ("unknown", None)
    else:
        facts["dependencies.blocked_by"] = ("observed", sorted(
            [{"issue": int(b),
              "state": ((state.get("issues") or {}).get(str(b)) or {}).get("state", "open"),
              # #250 — the fixture's own repository, read here and not from
              # the stub: the truth shares no code with what it checks
              "url": "https://github.com/%s/%s/issues/%s" % (
                  (state.get("repo") or {}).get("owner", "acme"),
                  (state.get("repo") or {}).get("name", "demo"), b)}
             for b in iss.get("blocked_by", [])], key=lambda x: x["issue"]))
    return {"plain": plain, "facts": facts}


def state_diff(obj, truth):
    """The paths where a snapshot (or a typed failure) and the truth differ."""
    if "failure" in truth or "collection_failure" in obj:
        got = (obj.get("collection_failure") or {}).get("reason")
        return [] if got == truth.get("failure") else [
            "collection_failure: %r, truth %r" % (got, truth.get("failure", "a snapshot"))]
    out = []
    for k in _STATE_PLAIN:
        if obj.get(k) != truth["plain"][k]:
            out.append("%s: %r, truth %r" % (k, obj.get(k), truth["plain"][k]))
    for path in _STATE_FACTS:
        node = obj
        for k in path.split("."):
            node = node.get(k) if isinstance(node, dict) else None
        got = (node.get("status"), node.get("value")) if isinstance(node, dict) else (None, None)
        if got != truth["facts"][path]:
            out.append("%s: %r, truth %r" % (path, got, truth["facts"][path]))
    return out


# ---- #133: the scanner table's fact columns --------------------------------

def scan_row(table, issue):
    """The cells of the table row for `issue`, or None. Backticks in the
    first cell are stripped (`#5`, F9 r3 on 4771b1f, #516)."""
    for line in (table or "").splitlines():
        line = line.strip()
        if re.match(r"^\|\s*#?%s\b" % issue, line.replace("`", "")):
            return [c.strip() for c in line.strip("|").split("|")]
    return None


def _scan_words(cell, prefix):
    cell = re.sub(r"[`*]", "", cell or "").replace(prefix, " ")
    return set(re.findall(r"[a-z][a-z-]*", cell.lower())) - {"none"}


def scan_diff(cells, snap):
    """Differences between a scanner row's `track` / `status` / `cr` cells
    (columns 2, 3 and 5 of `issue · track · status · holder · cr · unheard ·
    verdict · evidence`) and a snapshot. An unknown fact is never compared."""
    out = []
    if len(cells) < 5:
        return ["row: fewer than five columns"]
    track = _scan_words(cells[1], "track:")
    want = {snap["track"]} if snap.get("track") else set()
    if track != want:
        out.append("track: scanner %s, snapshot %s" % (sorted(track), sorted(want)))
    status = _scan_words(cells[2], "status:")
    want = ({snap["status"]} if snap.get("status") else set()) \
        | ({"processing"} if snap.get("processing") else set()) \
        | ({"blocked"} if snap.get("blocked") else set())
    if status != want:
        out.append("status: scanner %s, snapshot %s" % (sorted(status), sorted(want)))
    crs = [snap[k]["cr"] for k in ("spec", "implementation", "qa")]
    if any(c["status"] == "unknown" for c in crs):
        return out
    seen = [c["value"] for c in crs if c["status"] == "observed"]
    cell = re.sub(r"https?://\S+", " ", cells[4])
    num = re.search(r"#?(\d+)", cell)
    if num:
        hit = [v for v in seen if v["number"] == int(num.group(1))]
        if not hit:
            out.append("cr: scanner cites %s, the snapshot has no such CR" % num.group(1))
        else:
            word = re.search(r"\b(open|draft|merged|closed)\b", cell.lower())
            v = hit[0]
            have = "draft" if v["state"] == "open" and v["draft"] else v["state"]
            if word and word.group(1) != have:
                out.append("cr: scanner says %s is %s, snapshot %s"
                           % (v["number"], word.group(1), have))
    elif re.search(r"\bnone\b|—", cell.lower()) and any(v["state"] == "open" for v in seen):
        out.append("cr: scanner says none, the snapshot has an open CR")
    return out
