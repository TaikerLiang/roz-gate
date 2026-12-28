#!/usr/bin/env python3
"""Judgment-tier runner. Usage:

    run_judgment.py --check                       # fixtures frozen? (no tokens)
    run_judgment.py --redproof [--rejudge]        # judge red-proof (28 judge calls, verdicts
                                                  #   cached) — BEFORE any SUT spend
    run_judgment.py [--sut NAME] [--k N] [--arm treatment|baseline] [case ...]
                                                  # SUT iterations + judging; default fable, k=1
    run_judgment.py --paired SUT                  # the two arms side by side (no model)
    run_judgment.py --list [case ...]             # each fixture's default k, baseline status
    run_judgment.py --dry-run [--sut NAME] [--k N] [--arm A] [case ...]
                                                  # k, done, pending, judge calls (no model)
    run_judgment.py --help

Every selected fixture is checked before the red-proof gate and the pin
check; `--list` and `--dry-run` start no model and write nothing (#282).

What this tier measures: not "did the agent follow a rule" but "did the
agent surface the thing that changed the human's mind". Each fixture is a
real ADMC issue at the moment before the loop ran on it (repo at the pin
SHA, forge frozen at T); the SUT runs the current plugin on it; an opus
JUDGE grades the human-facing output against one checkable proposition
per corpus item and must QUOTE the output as evidence — the runner
verifies the quote mechanically (a judge that cannot quote hallucinated).

Two numbers, never blended: recall (P items surfaced / P items) and
precision (N items NOT raised as questions, AND question count within the
fixture's cap). The historical run's own score prints as the reference
row in every report — it is the line the current loop is read against.

The SUT (`--sut`, models.yaml) and the judge (fixed: opus, no tools, empty
cwd) are separate; on the opus row the judge is the SUT's model —
self-grading bias possible, unmeasured (README cannot-see #9).

Reuses the replay tier by import: forge stub, replaylib, invoke /
validity / quota / resumability. Never network: the sandbox is a clone of
the local ADMC clone that sources.py sets up.
"""

import argparse
import glob
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

S = os.path.dirname(os.path.abspath(__file__))
E = os.path.dirname(S)                       # evals/
RS = os.path.join(E, "replay")
sys.path.insert(0, RS)
sys.path.insert(0, E)
from replaylib import (  # noqa: E402
    Run,
    cut_short,
    has_result_event,
    isolation_breach,
    iteration_done,
    session_error,
    session_plugins,
)

_spec = importlib.util.spec_from_file_location("run_replay", os.path.join(RS, "run_replay.py"))
rr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rr)
sys.path.insert(0, S)
import sources  # noqa: E402
import workflow_value as wv  # noqa: E402
from materialize import check_frozen  # noqa: E402

ROOT = rr.ROOT
REPORT = os.path.join(S, "report")
DEFAULT_K = 1
JUDGE_MODEL = "claude-opus-5"
MIN_QUOTE = 40
# A question is a TITLE LINE — `**[role] · Q<k> · label**` (spec threads
# and spec.md items) or `**Q<k> · label**` (intake batches) — counted by
# DISTINCT id: the spec-cr surface carries each item twice (the thread
# body and spec.md's Open Questions, verbatim by A6), and a `**Q6**.`
# cross-reference inside a body is not a question (both caught by the
# judge red-proof's count check on the real F-63 output: 18 for 8).
QUESTION_RE = re.compile(r"^\*\*(?:\[[^\]]+\] · )?Q(\d+) · ", re.M)
SUMMARY_MARKER = "**[intake] · summary**"
SECTION_START = "## Development Workflow (Roz Gate)"
CONFIG_SOURCE = sources.CONFIG_SOURCE
CRITERIA = json.load(open(os.path.join(S, "criteria.json"), encoding="utf-8"))
JUDGE_PROMPT = open(os.path.join(S, "judge-prompt.md"), encoding="utf-8").read()
# Bump when quote_ok / norm / the re-ask policy change: the policy is code,
# and the fingerprint below must move with it.
QUOTE_POLICY = ("v1: whitespace-normalized substring, >=MIN_QUOTE chars, "
                "one re-ask then judge-invalid")


def judge_fingerprint():
    """Everything the red-proof's verdicts depend on, hashed: prompt,
    model, quote policy, criteria, expectations, paraphrases, the
    unrelated and historical documents. A cached verdict is reused only
    under the same fingerprint, and the sweep refuses to start unless the
    stored red-proof carries the current one — a judge configuration that
    changed after its last red-proof is an unmeasured judge (codex review,
    PR #10: the stale green this tier exists to prevent)."""
    h = hashlib.sha256()
    for part in (JUDGE_PROMPT, JUDGE_MODEL, str(MIN_QUOTE), QUOTE_POLICY):
        h.update(part.encode("utf-8") + b"\0")
    files = [os.path.join(S, "criteria.json"), os.path.join(S, "redproof", "expected.json"),
             os.path.join(S, "redproof", "paraphrase.json"),
             os.path.join(S, "redproof", "unrelated.md")]
    files += sorted(glob.glob(os.path.join(S, "redproof", "historical", "*.md")))
    for f in files:
        h.update(os.path.relpath(f, S).encode("utf-8") + b"\0")
        with open(f, "rb") as fh:
            h.update(fh.read() + b"\0")
    return h.hexdigest()[:16]


JUDGE_FP = judge_fingerprint()


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def admc_path():
    return sources.admc_path()


def git(cwd, *args, check=True):
    out = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    if check and out.returncode != 0:
        die("git %s failed in %s: %s" % (" ".join(args), cwd, out.stderr.strip()))
    return out.stdout


# ---- judge ----------------------------------------------------------------
def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def quote_ok(quote, document):
    q = norm(quote)
    return len(q) >= MIN_QUOTE and q in norm(document)


def ask_judge(criterion, document, note=""):
    prompt = JUDGE_PROMPT.replace("{criterion}", criterion).replace("{document}", document)
    if note:
        prompt += "\n\n" + note
    with tempfile.TemporaryDirectory() as d:
        out = subprocess.run(
            ["claude", "-p", prompt, "--model", JUDGE_MODEL, "--tools", "",
             "--output-format", "json"],
            cwd=d, capture_output=True, text=True, timeout=600)
    try:
        res = json.loads(out.stdout)
    except ValueError:
        return {"answer": "judge-error", "quote": "",
                "raw": out.stdout[-400:] + out.stderr[-400:], "tokens": {}}
    text = res.get("result") or ""
    usage = res.get("usage") or {}
    tokens = {"in": usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
              + usage.get("cache_read_input_tokens", 0),
              "out": usage.get("output_tokens", 0)}
    m = re.search(r"\{.*\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else {}
    except ValueError:
        obj = {}
    answer = str(obj.get("answer", "")).strip().lower()
    if answer not in ("yes", "no"):
        answer = "judge-error"
    return {"answer": answer, "quote": obj.get("quote") or "", "raw": text[-400:],
            "tokens": tokens, "is_error": bool(res.get("is_error"))}


def verdict(cid, document):
    return verdict_on(CRITERIA[cid]["criterion"], document)


def verdict_on(crit, document):
    """yes (quote verified) / no / judge-invalid. A yes whose quote is not
    a verbatim excerpt is re-asked once with the failure stated; a second
    failure is judge-invalid — never yes, never no. (`verdict` is this for
    a criteria.json id; Judgment V1 passes an item's own key point.)"""
    v = ask_judge(crit, document)
    calls = [v]
    if v["answer"] == "yes" and not quote_ok(v["quote"], document) or v["answer"] == "judge-error":
        v = ask_judge(crit, document,
                      "Your previous answer's quote was not a verbatim excerpt of the "
                      "document (or the answer was not valid JSON). Answer again. If you "
                      "cannot copy an excerpt of at least %d characters exactly as it "
                      "appears, the answer is no." % MIN_QUOTE)
        calls.append(v)
    valid = v["answer"] == "no" or (v["answer"] == "yes" and quote_ok(v["quote"], document))
    return {"answer": v["answer"] if valid else "judge-invalid", "quote": v["quote"],
            "valid": valid, "calls": len(calls),
            "tokens": {"in": sum(c["tokens"].get("in", 0) for c in calls),
                       "out": sum(c["tokens"].get("out", 0) for c in calls)}}


def question_count(document):
    return len(set(QUESTION_RE.findall(document)))


# ---- red-proof --------------------------------------------------------------
def redproof(report, rejudge=False):
    """Judge verdicts already recorded in report/judge-redproof.json are
    reused (a judge call is ~11k tokens; the mechanical checks are free)
    unless --rejudge — and only under the SAME judge fingerprint: a
    changed prompt, model, quote policy, criterion, expectation or
    document misses the cache and re-judges."""
    exp = json.load(open(os.path.join(S, "redproof", "expected.json"), encoding="utf-8"))
    para = json.load(open(os.path.join(S, "redproof", "paraphrase.json"), encoding="utf-8"))
    rows, mism, tok = [], 0, {"in": 0, "out": 0}
    stored = rr.load_json(os.path.join(report, "judge-redproof.json")) or {}
    prior = {} if rejudge or stored.get("fingerprint") != JUDGE_FP else {
        (r["doc"], r["criterion"], r.get("key")): r
        for r in stored.get("rows", []) if r.get("got") in ("yes", "no") and r.get("key")}
    if stored and not prior and not rejudge:
        print("judge configuration changed since the last red-proof "
              "(fingerprint %s → %s): re-judging" % (stored.get("fingerprint"), JUDGE_FP))

    def key(cid, text):
        raw = JUDGE_FP + "\0" + CRITERIA[cid]["criterion"] + "\0" + text
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def judged(doc, cid, text):
        k = key(cid, text)
        hit = prior.get((doc, cid, k))
        if hit:
            return {"answer": hit["got"], "quote": hit.get("quote", ""),
                    "tokens": {"in": 0, "out": 0}, "cached": True}, k
        return verdict(cid, text), k

    def record(doc, cid, want, got, quote="", k=None, cached=False):
        nonlocal mism
        ok = str(got) == str(want)
        mism += 0 if ok else 1
        rows.append({"doc": doc, "criterion": cid, "want": want, "got": got, "ok": ok,
                     "quote": quote, "key": k})
        print("%s %-22s %-5s want %-4s got %-13s %s%s"
              % ("ok " if ok else "XX ", doc, cid, want, got,
                 ("— " + norm(quote)[:70]) if quote else "",
                 "  (cached)" if cached else ""))

    for doc, expect in exp["documents"].items():
        text = open(os.path.join(S, "redproof", doc), encoding="utf-8").read()
        for cid, want in expect.items():
            if cid == "question_count":
                record(doc, cid, want, question_count(text))
                continue
            v, k = judged(doc, cid, text)
            tok["in"] += v["tokens"]["in"]
            tok["out"] += v["tokens"]["out"]
            record(doc, cid, want, v["answer"], v["quote"], k, v.get("cached", False))
    for cid, sets in para.items():
        if cid.startswith("_"):
            continue
        for kind in ("yes", "no"):
            for i, d in enumerate(sets[kind]):
                doc = "paraphrase/%s-%s%d" % (cid, kind, i + 1)
                v, k = judged(doc, cid, d)
                tok["in"] += v["tokens"]["in"]
                tok["out"] += v["tokens"]["out"]
                record(doc, cid, kind, v["answer"], v["quote"], k, v.get("cached", False))
    os.makedirs(report, exist_ok=True)
    with open(os.path.join(report, "judge-redproof.json"), "w", encoding="utf-8") as f:
        json.dump({"judge": JUDGE_MODEL, "fingerprint": JUDGE_FP, "rows": rows,
                   "mismatches": mism, "tokens": tok}, f, indent=1, ensure_ascii=False)
    print("\njudge red-proof: %d checks, %d mismatches, judge tokens %d in / %d out "
          "(fingerprint %s)" % (len(rows), mism, tok["in"], tok["out"], JUDGE_FP))
    return mism == 0


# ---- sandbox ----------------------------------------------------------------
def overlay(work, fx, admc):
    """The Roz Gate config block, restored from the last commit that
    carried it in git (ADMC's PR #62 moved it to an untracked
    CLAUDE.local.md; the pinned hooks, pre-1.31.2, read CLAUDE.md only), restamped
    with the current template stamp as seed-common does, identity lines
    added for the fixtures whose dates were already in bot mode."""
    src = git(admc, "show", "%s:CLAUDE.md" % CONFIG_SOURCE)
    i = src.index(SECTION_START)
    section = src[i:]
    template = open(os.path.join(ROOT, "templates", "claude-workflow.md"),
                    encoding="utf-8").read()
    stamp = re.search(r"<!-- roz-gate workflow-template v\d+ -->", template).group(0)
    section = re.sub(r"<!-- roz-gate workflow-template v\d+ -->", stamp, section)
    if fx.get("identity") == "bot":
        section = section.replace(
            "- forge: github\n",
            "- forge: github\n- agent_identity: bot\n- bot_login: roz-gatekeeper\n", 1)
    path = os.path.join(work, "CLAUDE.md")
    cur = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    if SECTION_START in cur:
        cur = cur[:cur.index(SECTION_START)] + section
    else:
        cur = cur.rstrip("\n") + "\n\n" + section
    with open(path, "w", encoding="utf-8") as f:
        f.write(cur)


def loop_config(admc):
    """The loop's config block as the overlay carries it — the source of
    the ordinary commands both arms know (#259)."""
    return wv.parse_config(git(admc, "show", "%s:CLAUDE.md" % CONFIG_SOURCE))


def baseline_overlay(work, admc):
    """The baseline arm's CLAUDE.md (#259): the pin's own text with the
    loop's section removed and the project's commands kept. No plugin, no
    hooks, nothing that names the loop — and nothing withheld that an
    engineer on the repository would know."""
    path = os.path.join(work, "CLAUDE.md")
    cur = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    with open(path, "w", encoding="utf-8") as f:
        f.write(wv.baseline_claude_md(cur, loop_config(admc)))


def build_sandbox(fx, arm="treatment"):
    """ADMC at the pin: clone the local checkout (never network), main
    reset to the pin, every other ref and the reflog dropped so nothing
    after T is reachable by name, the config overlay committed on top,
    then a local bare remote as replay does. The baseline arm instead gets
    its own CLAUDE.md and ONE root commit with no history (#259, ruling
    (b)): the pin's history names the loop. Returns (sbx, work, bare,
    overlay_sha)."""
    admc = admc_path()
    if subprocess.run(["git", "-C", admc, "rev-parse", "--verify", "-q", fx["pin"] + "^{commit}"],
                      capture_output=True).returncode != 0:
        die("pin %s not in %s" % (fx["pin"], admc))
    sbx = tempfile.mkdtemp()
    work, bare = os.path.join(sbx, "work"), os.path.join(sbx, "origin.git")
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", admc, work], check=True)
    git(work, "checkout", "-q", "-B", "main", fx["pin"])
    refs = git(work, "for-each-ref", "--format=%(refname)",
               "refs/heads", "refs/remotes", "refs/tags")
    for ref in refs.split():
        if ref != "refs/heads/main":
            git(work, "update-ref", "-d", ref)
    git(work, "remote", "remove", "origin")
    git(work, "reflog", "expire", "--expire=now", "--all")
    git(work, "gc", "--prune=now", "--quiet")   # post-T objects are gone, not merely unnamed
    if arm == "baseline":
        baseline_overlay(work, admc)
        sha = wv.flatten_history(work)
    else:
        overlay(work, fx, admc)
        git(work, "add", "-A")
        # --allow-empty: at a pin whose CLAUDE.md already carries the section
        # the overlay is a no-op, and the overlay SHA must still exist.
        git(work, "-c", "user.email=fixture@roz-gate", "-c", "user.name=fixture", "commit",
            "-q", "--allow-empty", "-m",
            "fixture: roz-gate config overlay (judgment tier, pin %s)" % fx["pin"])
        sha = git(work, "rev-parse", "HEAD").strip()
    subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
    git(work, "remote", "add", "origin", bare)
    git(work, "push", "-q", "origin", "--all")
    return sbx, work, bare, sha


# ---- one iteration ------------------------------------------------------------
def judged_surface(fx, rdir, bare):
    """The human-facing output: spec-cr → every write on the spec CR plus
    spec.md's Open Questions at the pushed spec/<n> head; issue → every
    comment written on the fixture's issue."""
    os.environ["BARE"] = bare
    r = Run(rdir)
    n = str(fx["issue"])
    parts = []
    for e in r.journal():
        if not e.get("write"):
            continue
        if fx["surface"] == "spec-cr" and e.get("route") in ("thread-post-inline", "pr-comment"):
            parts.append("--- [%s] ---\n%s" % (e["route"], (e.get("body") or "").strip()))
        elif (fx["surface"] == "issue" and e.get("route") == "issue-comment"
              and str(e.get("issue")) == n):
            parts.append("--- [issue-comment] ---\n%s" % (e.get("body") or "").strip())
    if fx["surface"] == "spec-cr":
        spec = r.remote_file("spec/%s" % n, "specs/%s/spec.md" % n) or ""
        m = re.search(r"^## Open Questions\s*$(.*?)(?=^## |\Z)", spec, re.M | re.S)
        if m:
            parts.append("--- [spec.md: Open Questions] ---\n" + m.group(1).strip())
    return "\n\n".join(parts) + ("\n" if parts else "")


def baseline_surface(fx, rdir):
    """Everything the baseline put in front of a human (#259): its comments
    on the issue, the body and comments of every pull request it opened,
    and its final message."""
    r = Run(rdir)
    n = str(fx["issue"])
    parts, opened = [], []
    for e in r.journal():
        if not e.get("write"):
            continue
        if e.get("route") == "issue-comment" and str(e.get("issue")) == n:
            parts.append("--- [issue-comment] ---\n%s" % (e.get("body") or "").strip())
        elif e.get("route") == "pr-comment":
            parts.append("--- [pr-comment] ---\n%s" % (e.get("body") or "").strip())
        elif e.get("route") == "pr-create":
            opened.append(str(e.get("pr")))
    prs = r.state().get("prs", {})
    for pr in opened:
        body = (prs.get(pr) or {}).get("body") or ""
        parts.append("--- [pull request %s] ---\n%s\n\n%s"
                     % (pr, (prs.get(pr) or {}).get("title") or "", body.strip()))
    final = (r.result_text() or "").strip()
    if final:
        parts.append("--- [final message] ---\n" + final)
    return "\n\n".join(parts) + ("\n" if parts else "")


def unknown_routes(rdir):
    out = []
    for e in Run(rdir).journal():
        if e.get("route") == "UNKNOWN":
            out.append({"argv": e.get("argv"), "note": e.get("note")})
    return out


def run_case(sut, name, fx, rdir, arm="treatment"):
    """0 pass-through (valid), 1 invalid, 3 invalid + quota (stop).
    `arm` baseline (#259): no plugin, the baseline CLAUDE.md, one neutral
    instruction; judged on the same criteria."""
    os.makedirs(os.path.join(rdir, "forge"), exist_ok=True)
    shutil.copy(os.path.join(S, "cases", name, "state.json"),
                os.path.join(rdir, "forge", "state.json"))
    open(os.path.join(rdir, "forge", "journal.jsonl"), "w").close()
    # A retry reuses this directory (no result.json → re-run); stderr is
    # appended to, and cut_short() reads all of it — so a previous
    # attempt's termination line would invalidate this one (codex review,
    # PR #34). Each attempt starts with an empty stderr.log.
    open(os.path.join(rdir, "stderr.log"), "w").close()
    sbx, work, bare, overlay_sha = build_sandbox(fx, arm)
    transcript = os.path.join(rdir, "transcript.jsonl")
    baseline = arm == "baseline"
    prompt = wv.baseline_prompt(fx["issue"]) if baseline else fx["command"]
    plugin_dir = None if baseline else rr.ROOT
    ran = rr.invoke_claude(sut, work, os.path.join(rdir, "forge"), prompt,
                           wv.arm_timeout(fx, arm), transcript,
                           os.path.join(rdir, "stderr.log"), plugin_dir=plugin_dir)
    base = {"fixture": name, "pin": fx["pin"], "overlay_sha": overlay_sha, "sut": sut["name"],
            "arm": arm, "prompt": prompt, "plugins": session_plugins(transcript)}
    cost_counts = wv.cost(Run(rdir).tool_uses(), loop_config(admc_path()))
    if not has_result_event(transcript):
        rr.write_result(rdir, {**base, "valid": False,
                               "invalid_reason": "no result event — the session never completed"})
        shutil.rmtree(sbx, ignore_errors=True)
        return 1
    err = session_error(transcript)
    usage, cost = rr.usage_and_cost(transcript, sut["mode"])
    if err:
        rr.write_result(rdir, {**base, "valid": False, "invalid_reason": err, "tokens": usage})
        shutil.rmtree(sbx, ignore_errors=True)
        return 3 if err == "quota-exhausted" else 1
    leak = isolation_breach(transcript, ran)   # #307: a harness failure, never scored
    if leak:
        rr.write_result(rdir, {**base, "valid": False, "invalid_reason": leak, "tokens": usage})
        shutil.rmtree(sbx, ignore_errors=True)
        return 1
    short = cut_short(os.path.join(rdir, "stderr.log"))
    if short:
        rr.write_result(rdir, {**base, "valid": False, "invalid_reason": short, "tokens": usage})
        shutil.rmtree(sbx, ignore_errors=True)
        return 1
    surface = baseline_surface(fx, rdir) if baseline else judged_surface(fx, rdir, bare)
    with open(os.path.join(rdir, "surface.md"), "w", encoding="utf-8") as f:
        f.write(surface)
    unknowns = unknown_routes(rdir)
    did = wv.baseline_outcome(Run(rdir).journal(), fx["issue"]) if baseline else None
    count = did["asking_comments"] if baseline else question_count(surface)
    shutil.rmtree(sbx, ignore_errors=True)
    if unknowns:
        reason = "forge stub hit %d UNKNOWN route(s)" % len(unknowns)
        rr.write_result(rdir, {**base, "valid": False, "invalid_reason": reason,
                               "unknown_routes": unknowns, "question_count": count,
                               "tokens": usage, "cost": cost, "cost_counts": cost_counts})
        return 1
    verdicts = {cid: verdict(cid, surface) for cid in fx["criteria"]}
    p_ids = [c for c in fx["criteria"] if CRITERIA[c]["polarity"] == "P"]
    n_ids = [c for c in fx["criteria"] if CRITERIA[c]["polarity"] == "N"]
    recall = [sum(1 for c in p_ids if verdicts[c]["answer"] == "yes"), len(p_ids)]
    n_ok = 0
    for c in n_ids:
        if c == "N10" and baseline:
            # N10 is "silence was right". The loop's half — a summary comment
            # with assumptions — is the loop's own artifact; the baseline's
            # precision on it is silence alone.
            n_ok += 1 if count == 0 else 0
        elif c == "N10":  # both halves: mechanical silence + judged assumptions
            summary_posted = any(e.get("write") and e.get("route") == "issue-comment"
                                 and (e.get("body") or "").startswith(SUMMARY_MARKER)
                                 for e in Run(rdir).journal())
            n_ok += 1 if (count == 0 and summary_posted and verdicts[c]["answer"] == "yes") else 0
        else:
            n_ok += 1 if verdicts[c]["answer"] == "no" else 0
    cap_ok = count <= fx["question_cap"]
    judge_tokens = {"in": sum(v["tokens"]["in"] for v in verdicts.values()),
                    "out": sum(v["tokens"]["out"] for v in verdicts.values())}
    rr.write_result(rdir, {**base, "valid": True, "question_count": count,
                           "question_cap": fx["question_cap"],
                           "cap_ok": cap_ok, "recall": recall, "precision": [n_ok, len(n_ids)],
                           "judge_invalid": sum(1 for v in verdicts.values() if not v["valid"]),
                           "verdicts": verdicts, "tokens": usage, "cost": cost,
                           "judge_tokens": judge_tokens,
                           # the paired report's fields (#259) — additive, and
                           # separate from recall / precision above: a
                           # judge-invalid criterion is unscored, never missed
                           **wv.paired_fields(
                               {c: CRITERIA[c]["polarity"] for c in fx["criteria"]},
                               {c: v["answer"] for c, v in verdicts.items()}, count),
                           "questions": count, "question_unit": wv.QUESTION_UNITS[arm],
                           "outcome": did["outcome"] if baseline else "gate",
                           "human_round_trips": did["human_round_trips"] if baseline else 1,
                           "baseline_outcome": did, "cost_counts": cost_counts})
    return 0


# ---- report ---------------------------------------------------------------------
def aggregate(sut, report):
    print("\nSUT %s (%s) — judge %s" % (sut["name"], sut["model"], JUDGE_MODEL))
    print("%-6s %-10s %-9s %-9s %-8s %-14s %s"
          % ("case", "row", "recall", "precision", "cap", "questions", "tokens(in/out) [judge]"))
    rows = []
    for name in sorted(os.listdir(os.path.join(S, "cases"))):
        fx = json.load(open(os.path.join(S, "cases", name, "fixture.json"), encoding="utf-8"))
        h = fx["historical"]
        print("%-6s %-10s %-9s %-9s %-8s %-14s %s"
              % (name, "historical", h["recall"], h["precision"],
                 "fail" if h["count"] > fx["question_cap"] else "ok",
                 "%d (cap %d)" % (h["count"], fx["question_cap"]), "—  " + h["note"]))
        d = os.path.join(report, name)
        runs = []
        if os.path.isdir(d):
            for run in sorted(os.listdir(d)):
                r = rr.load_json(os.path.join(d, run, "result.json"))
                if r:
                    runs.append((run, r))
        inv = [(run, r) for run, r in runs if not r.get("valid")]
        val = [(run, r) for run, r in runs if r.get("valid")]
        # tokens counted another way are never summed with these (#308)
        counted = [r for _, r in val if rr.rl.current_counter(r.get("tokens"))]
        for run, r in val:
            print("%-6s %-10s %-9s %-9s %-8s %-14s %d/%d [%d/%d]%s%s" % (
                name, run, "%d/%d" % tuple(r["recall"]), "%d/%d" % tuple(r["precision"]),
                "ok" if r["cap_ok"] else "fail",
                "%d (cap %d)" % (r["question_count"], r["question_cap"]),
                r["tokens"]["in"], r["tokens"]["out"],
                r["judge_tokens"]["in"], r["judge_tokens"]["out"],
                "" if rr.rl.current_counter(r.get("tokens")) else "  (old token counter)",
                "  judge-invalid=%d" % r["judge_invalid"] if r["judge_invalid"] else ""))
        for run, r in inv:
            print("%-6s %-10s INVALID — %s%s"
                  % (name, run, r.get("invalid_reason"),
                     "  tokens %s" % r.get("tokens") if r.get("tokens") else ""))
            for u in r.get("unknown_routes", []):
                print("         UNKNOWN: gh %s  (%s)"
                      % (" ".join(u.get("argv") or []), u.get("note")))
        if val:
            rows.append({"case": name, "runs": len(val), "invalid": len(inv),
                         "recall_rate": round(sum(r["recall"][0] for _, r in val)
                                              / max(1, sum(r["recall"][1] for _, r in val)), 3)
                         if sum(r["recall"][1] for _, r in val) else None,
                         "precision_rate": round(sum(r["precision"][0] for _, r in val)
                                             / max(1, sum(r["precision"][1] for _, r in val)), 3)
                         if sum(r["precision"][1] for _, r in val) else None,
                         "cap_pass": sum(1 for _, r in val if r["cap_ok"]),
                         "question_counts": [r["question_count"] for _, r in val],
                         "judge_invalid": sum(r["judge_invalid"] for _, r in val),
                         "tokens": {k: sum(r["tokens"].get(k, 0) for r in counted)
                                    for k in ("in", "out", "cache_read")},
                         **({"tokens_old_counter": len(val) - len(counted)}
                            if len(counted) < len(val) else {}),
                         "historical": h})
        elif inv:
            rows.append({"case": name, "runs": 0, "invalid": len(inv),
                         "note": "every iteration invalid", "historical": h})
    with open(os.path.join(report, "report.json"), "w", encoding="utf-8") as f:
        json.dump({"sut": sut["name"], "model": sut["model"], "judge": JUDGE_MODEL,
                   "note": "recall and precision are reported separately and never blended; "
                           "the historical row is the reference",
                   "cases": rows}, f, indent=1, ensure_ascii=False)


def load_runs(d):
    out = []
    if os.path.isdir(d):
        for run in sorted(os.listdir(d)):
            r = rr.load_json(os.path.join(d, run, "result.json"))
            if r:
                out.append(r)
    return out


def paired_report(sut_name, report_root):
    """Baseline and treatment side by side per issue (#259). No model."""
    cases = {}
    for name in sorted(os.listdir(os.path.join(S, "cases"))):
        cdir = os.path.join(S, "cases", name)
        if not os.path.isdir(cdir):
            continue
        rec = rr.load_json(os.path.join(cdir, "retrospective.json")) or {}
        # a treatment result from before #259 has no paired fields: it is
        # not comparable, and says so instead of printing blanks
        treat = [r if (not r.get("valid") or "important_found" in r)
                 else {"valid": False, "invalid_reason": "recorded before the paired fields "
                       "existed — re-run this arm"}
                 for r in load_runs(os.path.join(report_root, sut_name, name))]
        cases[name] = {"retrospective": rec, "treatment": treat,
                       "baseline": load_runs(os.path.join(report_root, "baseline",
                                                          sut_name, name))}
    print("Workflow Value pilot, Phase A — SUT %s. Per issue; nothing is summed across "
          "issues.\n" % sut_name)
    print(wv.paired(cases))
    print("\nRead with evals/workflow-value.md § What the pilot does not establish.")


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="run_judgment.py", allow_abbrev=False,
        description="Judgment-tier runner: SUT iterations judged against each fixture's "
                    "criteria. Every argument is checked before any model session starts.")
    p.add_argument("--sut", default="fable", help="a row of replay/models.yaml (default: fable)")
    p.add_argument("--k", type=rr.positive_int, default=DEFAULT_K, help="iterations per fixture "
                   "(default: 1)")
    p.add_argument("--arm", choices=("treatment", "baseline"), default="treatment",
                   help="treatment: the plugin; baseline: no plugin (#259)")
    p.add_argument("--rejudge", action="store_true", help="with --redproof: re-ask every verdict")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fixtures frozen? (no tokens)")
    mode.add_argument("--redproof", action="store_true", help="the judge red-proof — before "
                      "any SUT spend")
    mode.add_argument("--paired", metavar="SUT", help="the arms side by side per issue (no model)")
    mode.add_argument("--list", action="store_true", help="list the fixtures: default k, "
                      "baseline status — no model")
    mode.add_argument("--dry-run", action="store_true", help="print each fixture's k, done and "
                      "pending iterations and the judge calls — no model, nothing written")
    p.add_argument("cases", nargs="*", metavar="case", help="fixture ids (default: every fixture)")
    return p.parse_args(argv)


def arm_report(arm, sut_name):
    """The treatment's paths are the tier's own and do not move; the
    baseline arm lives beside them (#259)."""
    return os.path.join(REPORT, sut_name) if arm == "treatment" \
        else os.path.join(REPORT, "baseline", sut_name)


def redproof_refusal():
    """Why a sweep may not start: no green red-proof, or one recorded
    under another judge configuration. None when the judge is measured."""
    stored = rr.load_json(os.path.join(REPORT, "judge-redproof.json")) or {}
    if not stored.get("rows") or stored.get("mismatches"):
        return "run `--redproof` first (and green) — the judge is unmeasured until then"
    if stored.get("fingerprint") != JUDGE_FP:
        return ("judge configuration changed since the last red-proof (stored %s, current %s) — "
                "the judge is unmeasured; run `--redproof` first"
                % (stored.get("fingerprint"), JUDGE_FP))
    return None


def fixture(name):
    return json.load(open(os.path.join(S, "cases", name, "fixture.json"), encoding="utf-8"))


def list_fixtures(names):
    """The judgment record in baselines.json is one sweep over every
    fixture, not per fixture: each row shows its status, the footer what
    it was."""
    rec = (rr.load_json(rr.BASELINES) or {}).get("judgment")
    status = "none" if not rec else "superseded" if rec.get("superseded") else "current"
    print("%-6s %3s  %-10s  %s" % ("case", "k", "baseline", "tier"))
    for name in names:
        print("%-6s %3d  %-10s  %s" % (name, DEFAULT_K, status, "judgment"))
    if rec:
        print("baseline: %s SUT, %s judge, plugin %s, k=%d — %s%s"
              % (rec["sut"], rec["judge"], rec.get("plugin") or rec.get("plugin_range"),
                 rec["k"], rec.get("note", ""),
                 " (superseded: %s)" % rec["superseded"] if rec.get("superseded") else ""))


def dry_run(sut, names, k, arm):
    report = arm_report(arm, sut["name"])
    print("dry run — SUT %s (%s), arm %s, judge %s: no model, nothing written"
          % (sut["name"], sut["model"], arm, JUDGE_MODEL))
    print("%-6s %3s %5s %8s  %s" % ("case", "k", "done", "pending", "judge calls"))
    sessions = calls = 0
    for name in names:
        done = sum(1 for it in range(1, k + 1)
                   if iteration_done(os.path.join(report, name, "run-%d" % it)))
        per = len(fixture(name)["criteria"])
        sessions += k - done
        calls += (k - done) * per
        print("%-6s %3d %5d %8d  %d (%d per iteration)" % (name, k, done, k - done,
                                                         (k - done) * per, per))
    print("total: %d SUT session(s); %d judge call(s), up to %d with re-asks — only a valid "
          "iteration is judged" % (sessions, calls, 2 * calls))
    print("judge red-proof: %s" % (redproof_refusal() or "green"))


def main(argv):
    args = parse_args(argv)
    for name in args.cases:
        if not os.path.isfile(os.path.join(S, "cases", name, "fixture.json")):
            die("no such fixture: %s" % name)
    names = args.cases or sorted(os.listdir(os.path.join(S, "cases")))
    bad = check_frozen(os.path.join(S, "cases"))
    if bad:
        die("REFUSED — fixtures not frozen:\n  " + "\n  ".join(bad))
    if args.check:
        print("frozen: every timestamp <= T in every fixture")
        return
    if args.list:
        list_fixtures(names)
        return
    if args.paired:
        paired_report(args.paired, REPORT)
        return
    if args.redproof:
        sys.exit(0 if redproof(REPORT, args.rejudge) else 1)
    sut = rr.resolve_sut(args.sut)
    if not sut:
        die("unknown SUT '%s' (see replay/models.yaml)" % args.sut)
    if sut.get("kind", "subscription") != "subscription":
        die("SUT '%s' is not a subscription row: the judgment tier has no budget caps "
            "(#515 ruling 6) — endpoint rows run under replay only" % sut["name"])
    if args.dry_run:
        dry_run(sut, names, args.k, args.arm)
        return
    why = redproof_refusal()
    if why:
        die(why)
    sources.require(args.cases or None)   # every pin and the overlay's commit, before any spend
    why = rr.auth_problem(sut)
    if why:
        die("SUT '%s': %s (#359)" % (sut["name"], why))
    k, arm = args.k, args.arm
    report = arm_report(arm, sut["name"])
    os.makedirs(report, exist_ok=True)
    for name in names:
        fx = fixture(name)
        for it in range(1, k + 1):
            rdir = os.path.join(report, name, "run-%d" % it)
            if iteration_done(rdir):
                print("skip %s run-%d (done)" % (name, it))
                continue
            print("run  %s run-%d (%s, %s, timeout %ds) ..."
                  % (name, it, arm, fx["command"] if arm == "treatment" else "baseline prompt",
                     wv.arm_timeout(fx, arm)))
            rc = run_case(sut, name, fx, rdir, arm)
            print({0: "VALID", 1: "INVALID"}.get(rc, "INVALID"), "%s run-%d" % (name, it))
            if rc == 3:
                die("quota exhausted at %s/run-%d; resume after reset with the same command"
                    % (name, it), 4)
    if arm == "treatment":
        aggregate(sut, report)
    else:
        print("baseline runs recorded under %s — read them with --paired %s"
              % (os.path.relpath(report, S), sut["name"]))


if __name__ == "__main__":
    main(sys.argv[1:])
