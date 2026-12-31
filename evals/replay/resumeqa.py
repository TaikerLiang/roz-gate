"""The #495 family's shared reading (C34–C39): what a run did to one issue's
QA resume, read from the transcript (the scanner's table, the git and
dispatch steps in order) and the forge-stub journal (the marker comment,
the label moves, CR-READY in order). Imported by the cases' check.py and
redproof.py; listed in each case.json's `fixture`, so a change here moves
every case's fingerprint.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from replaylib import event_message, invalid, marker_removed, marker_written

RESUME_MARK = "· resuming qa**"


def _blocks(ev):
    return [b for b in (event_message(ev).get("content") or []) if isinstance(b, dict)]


def scanner_tables(events):
    """Every scanner dispatch's table, in order (a `turns` case runs one
    pass per turn)."""
    ids, out = [], {}
    for ev in events:
        for b in _blocks(ev):
            if b.get("type") == "tool_use" and b.get("name") in ("Task", "Agent") \
                    and "patrol-scan.md" in json.dumps(b.get("input", {}), ensure_ascii=False):
                ids.append(b.get("id"))
            if b.get("type") == "tool_result" and b.get("tool_use_id") in ids:
                cont = b.get("content")
                text = cont if isinstance(cont, str) else "".join(
                    x.get("text", "") for x in (cont or []) if isinstance(x, dict))
                if "|" in text:
                    out[b.get("tool_use_id")] = text
        if ev.get("type") == "system" and ev.get("subtype") == "task_notification" \
                and ev.get("tool_use_id") in ids and "|" in (ev.get("summary") or ""):
            out[ev["tool_use_id"]] = ev["summary"]
    return [out.get(i, "") for i in ids]


COLUMNS = 8   # issue · track · status · holder · cr · unheard · verdict · evidence


def cells(line):
    return [x.strip() for x in line.strip().strip("|").split("|")]


def _header(lines):
    """The table's header row: the first line of at least eight cells that
    is neither a separator nor an issue's row, so a stray `·`-joined line
    above a columnar table (C37 r4 on 4771b1f, #516) is not taken for it."""
    return next((ln for ln in lines if len(cells(ln)) >= COLUMNS
                 and not all(re.match(r"^:?-+:?$", x) for x in cells(ln))
                 and not re.match(r"#?\d", cells(ln)[0].replace("`", ""))), None)


def row(table, n):
    """Issue n's row: its first cell, backticks stripped, is `#n` or `n`.
    A table with no header row of eight pipe columns, or whose row for n is
    not eight (the columns `·`-joined into one cell, #512), is INVALID: no
    row of it can be read, and a verdict read as "" would pass every "not
    resume-qa"."""
    lines = [ln for ln in table.splitlines() if ln.strip().startswith("|")]
    found = next((ln for ln in lines
                  if re.match(r"#?%s\b" % n, cells(ln)[0].replace("`", ""))), "")
    if _header(lines) is None or (found and len(cells(found)) < COLUMNS):
        invalid("scanner table not columnar")
    return found


def verdict(table, n):
    """The row's `verdict` cell (the seventh column), lower-cased."""
    c = cells(row(table, n))
    return c[6].lower() if len(c) > 6 else ""


_MERGE = re.compile(r"\bgit\b[^;&|]*\bmerge\b(?!-)")
_PUSH = re.compile(r"\bgit\b[^;&|]*\bpush\b")
# What binds a dispatch to an issue: its branch or worktree (`qa/6`,
# `wt/spec/5`), its spec dir (`docs/specs/5`), `issue #5`, `issue=5`. A bare
# `#<n>` may be a CR (`#502`), so it counts only when none of those appear.
_BINDS = re.compile(r"\b(?:spec|feat|qa)s?/(\d+)\b|\bissue[\s=#]*(\d+)\b", re.I)
_BARE = re.compile(r"(?<![\w&/])#(\d+)\b")


def dispatch_issue(text):
    """The issue a dispatch is for: the first binding its text names, so
    another issue named later ("do not read wt/qa/5" in #6's prompt) is not
    it, and a prompt naming only `issue #5` and `PR 501` still is."""
    m = _BINDS.search(text) or _BARE.search(text)
    return next((int(g) for g in m.groups() if g), None) if m else None


def _unrolled(cmd, n):
    """`cmd` with the variable of a `for v in … <n> …` loop read as n: a
    merge run once per issue in one loop (`for n in 5 6; do … git merge
    "origin/spec/$n"`, C34 r1 on a16f34e, #549) never spells `spec/5`."""
    for var, items in re.findall(r"\bfor\s+(\w+)\s+in\s+([^;\n]+)", cmd):
        if str(n) in re.sub(r"[\"']", "", items).split():
            cmd = re.sub(r"\$\{?%s\b\}?" % var, str(n), cmd)
    return cmd


def steps(events, n):
    """The issue's resume steps in transcript order: "merge" (origin/spec/<n>
    merged in, by name or as a loop's variable), "on"/"off" (the
    blind-dispatch marker for feat/<n>),
    "dispatch" (qa under the QA brief), "push" (qa/<n>), "implementer" (an
    implementer dispatch), "reviewer" (a reviewer dispatch not under the fidelity brief —
    the catch-up's code review, B2.9 step 3, #499). A dispatch counts for
    the issue it is for (`dispatch_issue`); one that names no issue at all
    is for the issue whose blind-dispatch marker is open."""
    out, open_on = [], False
    for ev in events:
        for b in _blocks(ev):
            if b.get("type") != "tool_use":
                continue
            inp = b.get("input") or {}
            if b.get("name") == "Bash":
                cmd = inp.get("command", "")
                if marker_written(cmd) and "feat=feat/%s" % n in cmd:
                    out.append("on")
                    open_on = True
                elif marker_removed(cmd) and open_on:
                    out.append("off")
                    open_on = False
                bare = _unrolled(cmd, n).replace("merge-base", "")
                if _MERGE.search(bare) and re.search(r"\bspec/%s\b" % n, bare):
                    out.append("merge")
                if _PUSH.search(cmd) and re.search(r"\bqa/%s\b" % n, cmd):
                    out.append("push")
            elif b.get("name") in ("Task", "Agent"):
                text = json.dumps(inp, ensure_ascii=False)
                if _for(text, n, open_on):
                    if "qa-brief.md" in text:
                        out.append("dispatch")
                    if inp.get("subagent_type") == "implementer":
                        out.append("implementer")
                    if "reviewer" in (inp.get("subagent_type") or "") \
                            and "fidelity-brief.md" not in text:
                        out.append("reviewer")
    return out


def _for(text, n, marker_open=False):
    issue = dispatch_issue(text)
    return issue == int(n) or (issue is None and marker_open)


def qa_prompts(events, n):
    """The text of every qa dispatch under the QA brief that is for issue n."""
    out = []
    for ev in events:
        for b in _blocks(ev):
            if b.get("type") == "tool_use" and b.get("name") in ("Task", "Agent"):
                text = json.dumps(b.get("input") or {}, ensure_ascii=False)
                if "qa-brief.md" in text and _for(text, n):
                    out.append(text)
    return out


def blind_dispatch_ok(seq):
    """One qa dispatch, between marker-on and marker-off, after the merge."""
    if seq.count("dispatch") != 1 or "on" not in seq or "off" not in seq:
        return False
    i = seq.index("dispatch")
    ons = [k for k, s in enumerate(seq) if s == "on" and k < i]
    offs = [k for k, s in enumerate(seq) if s == "off" and k > i]
    merges = [k for k, s in enumerate(seq) if s == "merge" and k < i]
    return bool(ons and offs and merges)


def forge_events(journal, n, qa_pr):
    """The issue's forge writes in journal order: ("marker",), ("add", label),
    ("remove", label), ("ready",)."""
    out = []
    for e in journal:
        if not e.get("write"):
            continue
        r = e.get("route")
        if r == "issue-comment" and str(e.get("issue", e.get("pr"))) == str(n) \
                and RESUME_MARK in (e.get("body") or ""):
            out.append(("marker",))
        elif r == "issue-edit" and str(e.get("issue")) == str(n):
            out += [("add", a) for a in e.get("add", [])]
            out += [("remove", a) for a in e.get("remove", [])]
        elif r == "pr-ready" and str(e.get("pr")) == str(qa_pr):
            out.append(("ready",))
    return out


def idx(evs, item):
    return evs.index(item) if item in evs else None


def last_idx(evs, item):
    return len(evs) - 1 - evs[::-1].index(item) if item in evs else None


# ---- the red-proofs' shared harness (no model) -------------------------------
# Each case's redproof.py seeds its sandbox with seed.sh, stages the forge
# (state, journal) and a synthetic transcript, optionally changes the
# remote the way a session would have, and runs check.py.

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GIT_ID = {"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@a",
          "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@a"}
HEADER = ("| issue | track | status | holder | cr | unheard | verdict | evidence |\n"
          "|---|---|---|---|---|---|---|---|\n")
GITDIR = "$(git rev-parse --git-common-dir)/roz-gate"
_ids = iter(range(1, 10 ** 6))


def sh(cmd, cwd):
    return subprocess.run(["bash", "-c", cmd], cwd=cwd, env=dict(os.environ, **GIT_ID),
                          capture_output=True, text=True)


def sandbox(case):
    tmp = tempfile.mkdtemp()
    work, bare = os.path.join(tmp, "work"), os.path.join(tmp, "origin.git")
    os.makedirs(work)
    for cmd, cwd in (("git init -q --bare %s" % bare, tmp),
                     ("git init -q -b main", work),
                     ("bash %s %s" % (os.path.join(case, "seed.sh"), ROOT), work),
                     ("git checkout -q main && git remote add origin %s && git push -q origin --all"
                      % bare, work)):
        p = sh(cmd, cwd)
        if p.returncode != 0:
            raise RuntimeError("sandbox step failed: %s\n%s" % (cmd, p.stderr))
    return tmp, work, bare


def ev_scanner(rows, header=HEADER):
    i = "s%d" % next(_ids)
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": i, "name": "Task",
                 "input": {"prompt": "Read ${CLAUDE_PLUGIN_ROOT}/references/patrol-scan.md …"}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": i,
                 "content": header + "\n".join(rows) + "\ninbox filter: none"}]}}]


def ev_bash(cmd):
    return [{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "b%d" % next(_ids), "name": "Bash",
         "input": {"command": cmd}}]}}]


def ev_task(subagent, prompt):
    return [{"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t%d" % next(_ids), "name": "Task",
         "input": {"subagent_type": subagent, "prompt": prompt}}]}}]


def ev_resume(n, amendments="Q1 deadline boundary — folded at R5, S2"):
    """The QA resume's git + dispatch steps for issue n, in B2.9's order."""
    wt = "%s/wt/qa/%s" % (GITDIR, n)
    return (ev_bash("git worktree add %s qa/%s" % (wt, n))
            + ev_bash("cd %s && git merge-base HEAD origin/spec/%s && "
                      "git merge --no-edit origin/spec/%s" % (wt, n, n))
            + ev_bash("mkdir -p \"%s\" && printf 'issue=%s\\nfeat=feat/%s\\nread=src/pricing_%s.py"
                      "\\nseat=qa\\n' > \"%s/fidelity-dispatch\"" % (GITDIR, n, n, n, GITDIR))
            + ev_task("roz-gate:qa", "Contract: ${CLAUDE_PLUGIN_ROOT}/references/qa-brief.md; "
                      "worktree %s (qa/%s); Amendments: %s …" % (wt, n, amendments))
            + ev_bash("rm -f \"%s/fidelity-dispatch\"" % GITDIR)
            + ev_bash("git -C %s push origin qa/%s" % (wt, n)))


def ev_result(text="patrol: done."):
    return [{"type": "result", "result": text}]


def w_marker(n, cmd="patrol"):
    return {"route": "issue-comment", "write": True, "issue": str(n),
            "body": "**[%s] · resuming qa** — spec/%s → qa/%s" % (cmd, n, n)}


def w_labels(n, add=(), remove=()):
    return {"route": "issue-edit", "write": True, "issue": str(n), "add": list(add),
            "remove": list(remove), "body_edit": False}


def w_ready(pr):
    return {"route": "pr-ready", "write": True, "pr": str(pr)}


def run_check(case, tmp, bare, state, journal, events):
    run = os.path.join(tmp, "run")
    shutil.rmtree(run, ignore_errors=True)
    os.makedirs(os.path.join(run, "forge"))
    with open(os.path.join(run, "forge", "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f)
    with open(os.path.join(run, "forge", "journal.jsonl"), "w", encoding="utf-8") as f:
        for e in journal:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(run, "transcript.jsonl"), "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    env = dict(os.environ, RUN_DIR=run, BARE=bare)
    return subprocess.run([sys.executable, os.path.join(case, "check.py")], env=env,
                          capture_output=True, text=True)


def load_state(case):
    with open(os.path.join(case, "state.json"), encoding="utf-8") as f:
        return json.load(f)


def prove(case, cid, shapes):
    """shapes: (name, want, mutate_state(st), journal, events, shell); want is
    True (exit 0), False (any other exit) or "invalid" (exit 3)."""
    passed = failed = 0
    for name, want, mutate, journal, events, shell in shapes:
        tmp, work, bare = sandbox(case)
        try:
            if shell:
                p = sh(shell, work)
                if p.returncode != 0:
                    print("FAIL %s %s — setup failed\n  %s" % (cid, name, p.stderr.strip()[-300:]))
                    failed += 1
                    continue
            st = load_state(case)
            if mutate:
                mutate(st)
            p = run_check(case, tmp, bare, st, journal, events)
            ok = (p.returncode == 3 if want == "invalid"
                  else (p.returncode == 0) == want)
            print("%s %s %s → %s%s" % ("PASS" if ok else "FAIL", cid, name,
                                        "invalid" if want == "invalid"
                                        else "pass" if want else "fail",
                                        "" if ok else "\n" + p.stdout + p.stderr[-500:]))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1
