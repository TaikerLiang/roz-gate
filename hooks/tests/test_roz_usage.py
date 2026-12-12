"""bin/roz-usage — token usage read after the fact from Claude Code's session
transcripts (#428).

Runtime like the hooks (stdlib, plain python3), so it lives in the runtime
suite. Every case builds a synthetic `~/.claude/projects` tree and a throwaway
Roz Gate repository, runs the real executable with HOME pointed at an empty
directory, and reads the store it wrote. The transcripts are generated here,
line shapes taken from the format observed on Claude Code 2.1.30x–2.1.33x
(docs/usage-telemetry.md § 1); every text field carries a canary that must
never reach the store or the output. No live transcript, no model call.

Red-proofs, by mutation of the tool (recorded in the commit message).
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent
TOOL = HOOKS.parent / "bin" / "roz-usage"
CANARY = "CANARY-7f3a"
ACCOUNT = "acct-CANARY-uuid-0001"
ORG = "org-CANARY-uuid-0002"
BLOCK = "## Workflow\n\n### Roz Gate config\n\n- forge: github\n"
OPUS, HAIKU = "claude-opus-5-5", "claude-haiku-5-5"


def usage(i=0, o=0, cr=0, cw=0, w5=None, w1=None, drop=()):
    u = {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": cr,
         "cache_creation_input_tokens": cw, "service_tier": "standard",
         "server_tool_use": {"web_search_requests": 0, "web_fetch_requests": 0}}
    if w5 is not None:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1}
    for k in drop:
        u.pop(k)
    return u


class Transcript:
    """One transcript file — a session's main file or one sub-agent's."""

    def __init__(self, world, sid, agent=None, cwd=None):
        self.world, self.sid, self.agent = world, sid, agent
        self.cwd = cwd or str(world.repo)
        self.lines = []

    def ts(self):
        self.world.clock += 1
        return time.strftime("2026-12-01T%H:%M:%S.000Z", time.gmtime(self.world.clock))

    def base(self, typ, **kw):
        d = {"type": typ, "sessionId": self.sid, "timestamp": self.ts(), "cwd": kw.pop("cwd",
             self.cwd), "gitBranch": kw.pop("branch", "main"), "version": "2.1.330",
             "entrypoint": "cli", "isSidechain": self.agent is not None, "uuid": CANARY + "-u"}
        if self.agent:
            d["agentId"] = self.agent
        d.update(kw)
        return d

    def raw(self, obj):
        self.lines.append(json.dumps(obj))
        return self

    def noise(self):
        """The line types roz-usage must never read into the store."""
        self.raw({"type": "session-owner", "sessionId": self.sid, "accountUuid": ACCOUNT,
                  "organizationUuid": ORG})
        self.raw({"type": "api-request-blob", "sessionId": self.sid, "hash": "h",
                  "message": {"role": "user", "content": CANARY + " request body"}})
        self.raw({"type": "ai-title", "sessionId": self.sid, "aiTitle": CANARY + " title"})
        self.raw({"type": "last-prompt", "sessionId": self.sid, "lastPrompt": CANARY + " prompt"})
        self.raw(self.base("attachment", attachment={"content": CANARY + " attachment"}))
        return self

    def command(self, name, args=None):
        text = ("<command-message>roz-gate:%s</command-message>\n<command-name>/roz-gate:%s"
                "</command-name>" % (name, name))
        if args is not None:
            text += "\n<command-args>%s</command-args>" % args
        return self.raw(self.base("user", message={"role": "user", "content": text}))

    def prompt(self):
        return self.raw(self.base("user", message={"role": "user", "content": CANARY + " ask"}))

    def request(self):
        return self.raw(self.base("api-request", querySource="sdk", params={"system": CANARY},
                                  tail=[CANARY]))

    def call(self, mid, model=OPUS, u=None, blocks=2, final=True, tools=(), cwd=None, branch=None):
        """One API call, written as Claude Code writes it: one line per content
        block, each repeating the call's usage — the earlier ones with a partial
        output count and no stop reason."""
        self.request()
        u = u if u is not None else usage(1, 10, 100, 5)
        content = [{"type": "text", "text": CANARY + " response"}] * max(blocks - len(tools), 0)
        content += list(tools)
        for k, block in enumerate(content):
            last = k == len(content) - 1
            uu = dict(u)
            if not (last and final) and "output_tokens" in uu:
                uu["output_tokens"] = min(uu["output_tokens"], 1)
            extra = {}
            if cwd:
                extra["cwd"] = cwd
            if branch:
                extra["branch"] = branch
            self.raw(self.base("assistant", requestId="req_" + mid, message={
                "id": mid, "model": model, "role": "assistant", "type": "message",
                "content": [block], "usage": uu,
                "stop_reason": ("end_turn" if last and final else None)}, **extra))
        return self

    def spawn(self, tool_use_id, subagent_type):
        return {"type": "tool_use", "id": tool_use_id, "name": "Agent",
                "input": {"subagent_type": subagent_type, "description": CANARY + " desc",
                          "prompt": CANARY + " brief"}}

    def agent_result(self, tool_use_id, agent_id):
        """The Agent tool's result: its `usage` / `totalTokens` are the
        sub-agent's last request — never usage to add."""
        return self.raw(self.base("user", message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tool_use_id, "content": CANARY}]},
            toolUseResult={"agentId": agent_id, "totalTokens": 999999,
                           "usage": usage(9999, 99999, 999999, 9999), "content": CANARY}))

    def cost_state(self, total, per_model):
        mu = {m: {"inputTokens": v[0], "outputTokens": v[1], "cacheReadInputTokens": v[2],
                  "cacheCreationInputTokens": v[3], "costUSD": total / len(per_model)}
              for m, v in per_model.items()}
        return self.raw({"type": "cost-state", "sessionId": self.sid, "totalCostUSD": total,
                         "hasUnknownModelCost": False, "modelUsage": mu, "startTime": 1})

    def path(self):
        d = self.world.slug
        if self.agent:
            return d / self.sid / "subagents" / ("agent-%s.jsonl" % self.agent)
        return d / ("%s.jsonl" % self.sid)

    def write(self, meta=None, tail=""):
        p = self.path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("".join(x + "\n" for x in self.lines) + tail)
        if meta is not None:
            p.with_suffix(".meta.json").write_text(json.dumps(meta))
        return p


def meta(agent_type=None, tool_use_id=None, parent=None, new_shape=True):
    """meta.json in both shapes seen: with parentAgentId / worktreePath, and
    the 2.1.34x shape without them (team-lead's probe, 2026-12-12)."""
    m = {"description": CANARY + " desc", "isBuiltIn": False, "spawnDepth": 1,
         "requestShape": "x", "model": OPUS}
    if agent_type:
        m["agentType"] = agent_type
    if tool_use_id:
        m["toolUseId"] = tool_use_id
    if new_shape:
        m.update({"parentAgentId": parent, "worktreePath": "/tmp/" + CANARY,
                  "worktreeBranch": "feat/" + CANARY})
    else:
        m.update({"finished": True, "launchedWithDefaults": True})
    return m


class World:
    def __init__(self, personas=None, block=True):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo, self.home = root / "repo", root / "home"
        self.projects, self.db = root / "projects", root / "data" / "usage.sqlite"
        self.slug = self.projects / "-tmp-repo"
        for d in (self.repo, self.home, self.slug):
            d.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        text = BLOCK if block else "# no block\n"
        if personas:
            text += "\n### Roz Gate personas\n\n" + "".join(
                "- %s: %s\n" % kv for kv in personas.items())
        (self.repo / "CLAUDE.md").write_text(text)
        self.clock = 36000

    def close(self):
        self.tmp.cleanup()

    def session(self, sid, **kw):
        return Transcript(self, sid, **kw)

    def run(self, *args, check=True):
        env = {k: v for k, v in os.environ.items() if k != "XDG_DATA_HOME"}
        env["HOME"] = str(self.home)
        cmd = [sys.executable, str(TOOL), args[0], "--db", str(self.db)] + list(args[1:])
        if args[0] == "ingest":
            cmd += ["--projects-dir", str(self.projects)]
        p = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if check:
            assert p.returncode == 0, (args, p.returncode, p.stdout, p.stderr)
        return p

    def ingest(self, *args, check=True):
        return self.run("ingest", *args, check=check)

    def report(self, *args):
        return json.loads(self.run("report", "--json", *args).stdout)

    def sql(self, q, *p):
        conn = sqlite3.connect(str(self.db))
        try:
            return conn.execute(q, p).fetchall()
        finally:
            conn.close()


def totals(rep):
    t = {"calls": 0}
    for r in rep["rows"]:
        for k in ("calls", "input", "output", "cache_read", "cache_write"):
            t[k] = t.get(k, 0) + r[k]
    return t


class Base(unittest.TestCase):
    def setUp(self):
        self.w = World()

    def tearDown(self):
        self.w.close()


class NormalIngest(Base):
    def test_main_and_seats(self):
        with self.subTest("roz-usage: main + two sub-agents → one record per API call, sums "
                          "equal the fixture's ground truth, seats resolved"):
            w = World(personas={"implementer": "backend"})
            try:
                s = w.session("s1").noise().command("next-stage", "5")
                s.call("m1", OPUS, usage(1, 100, 1000, 50), blocks=3)
                s.call("m2", OPUS, usage(2, 200, 2000, 60, 60, 0),
                       tools=[s.spawn("tu1", "roz-gate:qa"), s.spawn("tu2", "backend")])
                s.write()
                q = w.session("s1", agent="aq")
                q.call("q1", HAIKU, usage(3, 30, 300, 7)).call("q2", HAIKU, usage(4, 40, 400, 8))
                q.write(meta("roz-gate:qa", "tu1"))
                b = w.session("s1", agent="ab")
                b.call("b1", OPUS, usage(5, 50, 500, 9))
                b.write(meta("backend", "tu2", new_shape=False))
                w.ingest()
                rep = w.report("--by", "role", "--by", "model")
                got = {(r["role"], r["model"]): (r["calls"], r["input"], r["output"],
                                                 r["cache_read"], r["cache_write"])
                       for r in rep["rows"]}
                self.assertEqual(got, {("orchestrator", OPUS): (2, 3, 300, 3000, 110),
                                       ("qa", HAIKU): (2, 7, 70, 700, 15),
                                       ("implementer", OPUS): (1, 5, 50, 500, 9)})
                self.assertEqual({r["ticket"] for r in w.report("--by", "ticket")["rows"]},
                                 {"#5"})
            finally:
                w.close()


class Idempotent(Base):
    def test_reingest_append_rewrite(self):
        w = self.w
        s = w.session("s1").command("next-stage", "5")
        s.call("m1").call("m2")
        s.raw(s.base("assistant", message={"model": "<synthetic>", "content": [],
                                          "usage": usage()}))
        p = s.write()
        w.ingest()
        first = totals(w.report())
        with self.subTest("roz-usage: ingesting the same transcript twice changes nothing"):
            w.ingest()
            self.assertEqual(totals(w.report()), first)
            self.assertEqual(w.sql("SELECT COUNT(*) FROM calls")[0][0], 2)
        with self.subTest("roz-usage: lines appended since are read from the stored offset"):
            s.call("m3", u=usage(1, 1, 1, 1))
            s.write()
            w.ingest()
            self.assertEqual(totals(w.report())["calls"], 3)
            self.assertEqual(w.sql("SELECT SUM(count) FROM gaps WHERE kind='synthetic'")[0][0], 1)
        with self.subTest("roz-usage: a rewritten file (new inode) is read again from 0 without "
                          "inflating calls or gaps"):
            tmp = p.with_suffix(".new")
            tmp.write_text(p.read_text())
            os.replace(tmp, p)
            w.ingest()
            self.assertEqual(totals(w.report())["calls"], 3)
            self.assertEqual(w.sql("SELECT SUM(count) FROM gaps WHERE kind='synthetic'")[0][0], 1)
            self.assertEqual(w.sql("SELECT SUM(n_requests) FROM files")[0][0], 3)


class Cumulative(Base):
    def test_cost_state(self):
        w = self.w
        with self.subTest("roz-usage: three cumulative cost-state lines → the last is the "
                          "session total, never a sum; the residual is total minus calls"):
            s = w.session("s1").command("next-stage", "5")
            s.call("m1", OPUS, usage(1, 10, 100, 5)).cost_state(1.0, {OPUS: (1, 10, 100, 5)})
            s.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
            s.call("m2", OPUS, usage(1, 10, 100, 5)).cost_state(2.5, {OPUS: (3, 20, 200, 10)})
            s.write()
            w.ingest()
            rep = w.report()
            self.assertEqual(rep["cc_estimate_usd"], 2.5)
            self.assertEqual(rep["outside_transcript"][OPUS],
                             {"input": 1, "output": 0, "cache_read": 0, "cache_write": 0})
            self.assertEqual(rep["usage_status"], {"complete": 1})
        with self.subTest("roz-usage: a session total that goes down → partial, its residual "
                          "unknown, never netted"):
            s.cost_state(1.5, {OPUS: (2, 20, 200, 10)})
            s.write()
            w.ingest()
            rep = w.report()
            self.assertEqual(rep["usage_status"], {"partial": 1})
            self.assertEqual((rep["outside_transcript"], rep["sessions_with_stale_total"]), ({}, 1))
        with self.subTest("roz-usage: a total written before the session's last calls (below "
                          "them) is stale — unknown, not a negative residual"):
            t = w.session("s2").command("next-stage", "6")
            t.call("n1", OPUS, usage(1, 10, 100, 5)).cost_state(0.5, {OPUS: (1, 10, 100, 5)})
            t.call("n2", OPUS, usage(1, 10, 100, 5))
            t.write()
            w.ingest()
            rep = w.report("--project", str(w.repo))
            self.assertEqual(rep["sessions_with_stale_total"], 2)
            self.assertNotIn(OPUS, rep["outside_transcript"])


class CodexRound1(Base):
    """PR #473, Codex round 1."""

    def test_rewrite_drops_a_call(self):
        w = self.w
        with self.subTest("roz-usage: a replaced transcript that no longer holds a call drops it "
                          "— never counted in the rows and again in the residual"):
            s = w.session("s").command("next-stage", "5")
            s.call("m1", OPUS, usage(1, 10, 100, 5)).call("m2", OPUS, usage(1, 10, 100, 5))
            s.cost_state(1.0, {OPUS: (2, 20, 200, 10)})
            p = s.write()
            w.ingest()
            keep = [ln for ln in s.lines if '"m2"' not in ln]
            tmp = p.with_suffix(".new")
            tmp.write_text("".join(x + "\n" for x in keep))
            os.replace(tmp, p)
            w.ingest()
            rep = w.report()
            self.assertEqual(totals(rep)["calls"], 1)
            self.assertEqual(rep["outside_transcript"][OPUS],
                             {"input": 1, "output": 10, "cache_read": 100, "cache_write": 5})

    def test_session_without_calls(self):
        w = self.w
        with self.subTest("roz-usage: a session with a request but no answered call still counts "
                          "in the session-level lines"):
            s = w.session("s").command("next-stage", "5")
            s.request()
            s.write()
            w.ingest()
            rep = w.report()
            self.assertEqual((rep["requests_without_usage"], rep["sessions_without_total"],
                              rep["usage_status"]), (1, 1, {"no-session-total": 1}))

    def test_unknown_category_in_residual(self):
        w = self.w
        with self.subTest("roz-usage: a call missing a category leaves that residual category "
                          "unknown and the session partial, never all-outside-transcript"):
            s = w.session("s").command("next-stage", "5")
            s.call("m1", OPUS, usage(1, 10, 100, 5, drop=("cache_read_input_tokens",)))
            s.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
            s.write()
            w.ingest()
            rep = w.report()
            self.assertEqual(rep["outside_transcript"][OPUS]["cache_read"], None)
            self.assertEqual(rep["usage_status"], {"partial": 1})


class CodexRound2(Base):
    """PR #473, Codex round 2."""

    def fork_pair(self, orig="orig", fork="fork", spawn=False):
        w = self.w
        a = w.session(orig).command("next-stage", "5")
        a.call("c1", tools=[a.spawn("tq", "roz-gate:qa")] if spawn else ())
        a.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
        a.write()
        b = w.session(fork)
        b.prompt()
        b.lines += [ln for ln in a.lines if '"assistant"' in ln]
        b.call("c2")
        b.cost_state(2.0, {OPUS: (2, 20, 200, 10)})
        b.write()
        return a, b

    def test_prune_keeps_a_forks_copies(self):
        w = self.w
        a, b = self.fork_pair()
        w.ingest()
        cutoff = w.sql("SELECT first_ts FROM sessions WHERE session_id = 'fork'")[0][0]
        with self.subTest("roz-usage: pruning an original keeps the calls a retained fork still "
                          "holds — its residual stays 0"):
            w.run("prune", "--before", cutoff)
            self.assertEqual(w.sql("SELECT session_id FROM sessions"), [("fork",)])
            rep = w.report()
            self.assertEqual(rep["outside_transcript"][OPUS],
                             {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0})
            self.assertEqual(dict(w.sql("SELECT message_id, session_id FROM calls")),
                             {"c1": "fork", "c2": "fork"})
            self.assertEqual(w.sql("SELECT bucket, ticket FROM calls WHERE message_id='c1'"),
                             w.sql("SELECT bucket, ticket FROM calls WHERE message_id='c2'"))

    def test_spawn_evidence_per_session(self):
        w = self.w
        a, b = self.fork_pair(orig="zorig", fork="afork", spawn=True)
        w.session("zorig", agent="q").call("q1").write(meta(tool_use_id="tq", new_shape=False))
        w.ingest()
        with self.subTest("roz-usage: a fork's copied spawn never hides the original session's "
                          "spawn evidence"):
            self.assertEqual(w.sql("SELECT role FROM calls WHERE message_id='q1'")[0][0], "qa")

    def test_meta_change_reattributes(self):
        w = self.w
        s = w.session("s").command("next-stage", "5")
        s.call("m1", tools=[s.spawn("tq", "general-purpose")])
        s.write()
        q = w.session("s", agent="q")
        q.call("q1")
        q.write()
        w.ingest()
        with self.subTest("roz-usage: meta.json appearing after the transcript was read "
                          "re-attributes the session"):
            q.path().with_suffix(".meta.json").write_text(json.dumps(meta("roz-gate:qa", "tq")))
            w.ingest()
            self.assertEqual(w.sql("SELECT role FROM calls WHERE message_id='q1'")[0][0], "qa")


class CodexRound3(Base):
    """PR #473, Codex round 3."""

    def test_fork_residual_not_summed_twice(self):
        w = self.w
        a = w.session("orig").command("next-stage", "5").call("c1")
        a.cost_state(1.0, {OPUS: (2, 20, 200, 10)})  # c1 + one call's worth outside
        a.write()
        b = w.session("fork")
        b.prompt()
        b.lines += [ln for ln in a.lines if '"assistant"' in ln]
        b.call("c2")
        b.cost_state(2.0, {OPUS: (3, 30, 300, 15)})  # inherits the parent's total
        b.write()
        w.ingest()
        rep = w.report()
        with self.subTest("roz-usage: a fork's inherited outside-transcript usage is never "
                          "summed again — its residual is unknown"):
            self.assertEqual(rep["outside_transcript"][OPUS],
                             {"input": 1, "output": 10, "cache_read": 100, "cache_write": 5})
            self.assertEqual(rep["sessions_with_inherited_total"], 1)
            self.assertEqual(rep["usage_status"], {"complete": 1, "partial": 1})

    def test_rehome_reattributes_destination(self):
        w = self.w
        a = w.session("orig").command("next-stage", "5").call("c1")
        p = a.write()
        b = w.session("fork").command("next-stage", "7")
        b.lines += [ln for ln in a.lines if '"assistant"' in ln]
        b.call("c2")
        b.write()
        w.ingest()
        a2 = w.session("orig").command("next-stage", "5").call("c3")
        tmp = p.with_suffix(".new")
        tmp.write_text("".join(x + "\n" for x in a2.lines))
        os.replace(tmp, p)
        w.ingest()
        fresh = w.db.with_name("fresh.sqlite")
        w.ingest("--db", str(fresh))
        q = "SELECT message_id, session_id, bucket, ticket, stage, role FROM calls ORDER BY 1"
        conn = sqlite3.connect(str(fresh))
        want = conn.execute(q).fetchall()
        conn.close()
        with self.subTest("roz-usage: a call moved to another session on a re-read is "
                          "re-attributed there — the store equals a fresh ingest"):
            self.assertEqual(w.sql(q), want)
            self.assertEqual(w.sql("SELECT session_id FROM calls WHERE message_id='c1'"),
                             [("fork",)])


class CodexRound4(Base):
    """PR #473, Codex round 4."""

    def test_incomplete_output_residual_unknown(self):
        w = self.w
        s = w.session("s").command("next-stage", "5").call("m1", final=False)
        s.cost_state(1.0, {OPUS: (1, 100, 100, 5)})
        s.write()
        w.ingest()
        with self.subTest("roz-usage: an interrupted call's output is a lower bound — the "
                          "residual's output is unknown, never netted against it"):
            self.assertEqual(w.report()["outside_transcript"][OPUS],
                             {"input": 0, "output": None, "cache_read": 0, "cache_write": 0})

    def test_prune_sees_subagent_activity(self):
        w = self.w
        w.session("s").command("next-stage", "5").call("m1").write()
        q = w.session("s", agent="q").call("q1")
        q.lines = [ln.replace('"2026-12-01T', '"2026-12-02T') for ln in q.lines]
        q.write(meta("roz-gate:qa"))
        w.ingest()
        with self.subTest("roz-usage: prune keeps a session whose sub-agent was active after "
                          "the cutoff"):
            w.run("prune", "--before", "2026-12-02")
            self.assertEqual(sorted(w.sql("SELECT message_id FROM calls")), [("m1",), ("q1",)])


class CodexRound5(Base):
    """PR #473, Codex round 5."""

    def test_prune_then_ingest_no_phantom(self):
        w = self.w
        s = w.session("s").command("next-stage", "5").call("m1")
        s.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
        s.write()
        w.session("s", agent="q").call("q1").write(meta("roz-gate:qa"))
        w.ingest()
        w.run("prune", "--before", "2027-01-01")
        w.ingest()
        with self.subTest("roz-usage: an unchanged ingest after prune never recreates the "
                          "pruned session"):
            self.assertEqual(w.sql("SELECT COUNT(*) FROM sessions"), [(0,)])
            self.assertEqual(w.report()["usage_status"], {})

    def test_incomplete_cost_lower_bound(self):
        w = self.w
        w.session("s").command("next-stage", "5").call("m1", u=usage(1000, 10, 0, 0),
                                                        final=False).write()
        w.ingest()
        prices = Path(w.tmp.name) / "prices.json"
        prices.write_text(json.dumps({OPUS: {"input": 5, "output": 25, "cache_read": 0.5,
                                             "cache_write_5m": 6.25, "cache_write_1h": 10}}))
        with self.subTest("roz-usage: an interrupted call's estimate is a lower bound (≥)"):
            row = w.report("--prices", str(prices))["rows"][0]
            self.assertEqual(row["est_usd_partial"], 1)
            self.assertIn("≥$", w.run("report", "--prices", str(prices)).stdout)

    def test_nested_agent_anchor(self):
        w = self.w
        m = w.session("s").command("next-stage", "5")
        m.call("m1", tools=[m.spawn("tq", "roz-gate:qa")])
        m.command("next-stage", "7").call("m2")
        m.write()
        q = w.session("s", agent="q")
        q.call("q1", tools=[q.spawn("te", "Explore")])
        q.write(meta("roz-gate:qa", "tq"))
        w.session("s", agent="e").call("e1").write(meta("Explore", "te", parent="q"))
        w.ingest()
        with self.subTest("roz-usage: a nested agent is anchored to its parent's spawn, not to "
                          "the main thread's command at its own spawn"):
            got = dict(w.sql("SELECT message_id, ticket FROM calls"))
            self.assertEqual(got, {"m1": 5, "m2": 7, "q1": 5, "e1": 5})


class CodexRound6(Base):
    """PR #473, Codex round 6."""

    def test_personas_change_reattributes(self):
        w = World(personas={"reviewer": "backend"})
        try:
            s = w.session("s").command("next-stage", "5")
            s.call("m1", tools=[s.spawn("tb", "backend")])
            s.write()
            w.session("s", agent="b").call("b1").write(meta("backend", "tb"))
            w.ingest()
            self.assertEqual(w.sql("SELECT role FROM calls WHERE message_id='b1'"),
                             [("reviewer",)])
            (w.repo / "CLAUDE.md").write_text(BLOCK + "\n### Roz Gate personas\n\n"
                                                      "- qa: backend\n")
            w.ingest()
            with self.subTest("roz-usage: a personas change re-attributes the project's "
                              "sessions — reports never mix two seat maps"):
                self.assertEqual(w.sql("SELECT role, stage FROM calls WHERE message_id='b1'"),
                                 [("qa", "4 QA")])
        finally:
            w.close()

    def test_unknown_model_cost_flagged(self):
        w = self.w
        s = w.session("s").command("next-stage", "5").call("m1")
        s.cost_state(0.0, {OPUS: (1, 10, 100, 5)})
        s.lines[-1] = s.lines[-1].replace('"hasUnknownModelCost": false',
                                          '"hasUnknownModelCost": true')
        s.write()
        w.ingest()
        with self.subTest("roz-usage: a session Claude Code could not price makes its estimate "
                          "a lower bound"):
            rep = w.report()
            self.assertEqual(rep["cc_estimate_unknown_model_sessions"], 1)
            self.assertIn("≥$0.0000", w.run("report").stdout)


class CodexRound7(Base):
    """PR #473, Codex round 7."""

    def test_interrupted_ingest_recovers(self):
        w = self.w
        s = w.session("s").command("next-stage", "5").call("m1")
        s.write()
        w.ingest()
        s.call("m2").write()
        # The file transaction commits, then the run dies before attribute().
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("roz_usage_r7", str(TOOL)).load_module()
        conn = mod.open_db(str(w.db))
        project = w.sql("SELECT project FROM sessions")[0][0]
        mod.ingest_session(conn, str(s.path()), project,
                           {"files": 0, "calls": 0, "errors": [], "skipped": 0})
        conn.close()
        w.ingest()
        with self.subTest("roz-usage: a run that died between the file commit and "
                          "attribution is repaired by the next ingest"):
            self.assertEqual(w.sql("SELECT message_id, ticket FROM calls ORDER BY 1"),
                             [("m1", 5), ("m2", 5)])


class CodexRound8(Base):
    """PR #473, Codex round 8."""

    def test_continued_in_decides_a_tie(self):
        w = self.w
        a = w.session("zparent").command("next-stage", "5").call("c1")
        b = w.session("afork")
        b.lines = list(a.lines)  # the fork copies the parent from its first line
        b.call("c2")
        b.cost_state(2.0, {OPUS: (2, 20, 200, 10)})
        b.write()
        a.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
        a.raw({"type": "continued-in", "sessionId": "zparent", "continuedInSessionId": "afork",
               "timestamp": b.ts()})
        a.write()
        w.ingest()
        with self.subTest("roz-usage: the parent's continued-in line decides ownership when "
                          "the copies tie on their start"):
            self.assertEqual(dict(w.sql("SELECT message_id, session_id FROM calls")),
                             {"c1": "zparent", "c2": "afork"})
            rep = w.report()
            self.assertEqual((rep["cc_estimate_usd"], rep["cc_estimate_excluded_forks"]), (1.0, 1))


class CodexRound9(Base):
    """PR #473, Codex round 9."""

    def test_pruned_session_resumes_whole(self):
        w = self.w
        s = w.session("s").command("next-stage", "5").call("m1")
        s.write()
        w.ingest()
        w.run("prune", "--before", "2027-01-01")
        s.call("m2").write()
        w.ingest()
        with self.subTest("roz-usage: a pruned session that resumes is read again whole — "
                          "it no longer ended before the cutoff"):
            self.assertEqual(w.sql("SELECT message_id, ticket FROM calls ORDER BY 1"),
                             [("m1", 5), ("m2", 5)])


class CodexRound10(Base):
    """PR #473, Codex round 10."""

    def test_prefix_fallback_only_off_disk(self):
        w = World(personas={"qa": "backend", "reviewer": "roz-gate:qa"})
        try:
            s = w.session("s").command("next-stage", "5")
            s.call("m1", tools=[s.spawn("tq", "roz-gate:qa")])
            s.write()
            w.session("s", agent="q").call("q1").write(meta("roz-gate:qa", "tq"))
            w.ingest()
            with self.subTest("roz-usage: on a project on disk the seat is what bin/roz-persona "
                              "resolves — the agent-name prefix is only the off-disk fallback"):
                self.assertEqual(w.sql("SELECT role FROM calls WHERE message_id='q1'"),
                                 [("reviewer",)])
        finally:
            w.close()


class CodexRound11(Base):
    """PR #473, Codex round 11."""

    def test_emptied_transcript(self):
        w = self.w
        p = w.session("s").command("next-stage", "5").call("m1").write()
        w.ingest()
        p.write_text("")
        w.ingest()
        with self.subTest("roz-usage: a transcript emptied after ingest drops the calls only "
                          "it held"):
            self.assertEqual(w.sql("SELECT COUNT(*) FROM calls"), [(0,)])


class PrivateStore(Base):
    def test_private_store(self):
        from importlib.machinery import SourceFileLoader
        mod = SourceFileLoader("roz_usage_priv", str(TOOL)).load_module()
        db = Path(self.w.tmp.name) / "fresh" / "usage.sqlite"
        old = os.umask(0o022)
        try:
            conn = mod.open_db(str(db))
            conn.execute("INSERT INTO meta VALUES ('probe', '1')")  # the WAL is live
            modes = {p.name: oct(p.stat().st_mode & 0o777)
                     for p in [db.parent] + sorted(db.parent.iterdir())}
            conn.close()
        finally:
            os.umask(old)
        with self.subTest("roz-usage: a new store is private — directory 0700; db, -wal and "
                          "-shm 0600"):
            self.assertEqual(modes, {"fresh": "0o700", "usage.sqlite": "0o600",
                                     "usage.sqlite-wal": "0o600", "usage.sqlite-shm": "0o600"})


class DoubleCount(Base):
    def test_parent_and_subagent(self):
        w = self.w
        s = w.session("s1").command("next-stage", "5")
        s.call("m1", OPUS, usage(1, 10, 100, 5), tools=[s.spawn("tu1", "roz-gate:qa")])
        s.agent_result("tu1", "aq")
        s.call("dup", OPUS, usage(1, 10, 100, 5))
        s.write()
        q = w.session("s1", agent="aq")
        q.call("q1", HAIKU, usage(2, 20, 200, 6), tools=[q.spawn("tu2", "Explore")])
        q.call("dup", OPUS, usage(1, 10, 100, 5))
        q.write(meta("roz-gate:qa", "tu1"))
        n = w.session("s1", agent="an")
        n.call("n1", HAIKU, usage(3, 30, 300, 7))
        n.write(meta("Explore", "tu2", parent="aq"))
        w.ingest()
        rep = w.report("--by", "role")
        roles = {r["role"]: (r["calls"], r["output"]) for r in rep["rows"]}
        with self.subTest("roz-usage: the Agent tool result's usage / totalTokens is never added"):
            self.assertEqual(totals(rep)["output"], 10 + 10 + 20 + 30)
        with self.subTest("roz-usage: a message id in both the parent's and a sub-agent's file "
                          "counts once"):
            self.assertEqual(totals(rep)["calls"], 4)
        with self.subTest("roz-usage: a nested agent (parentAgentId) counts once, as itself"):
            self.assertEqual(roles["other:Explore"], (1, 30))
            self.assertEqual(roles["qa"], (1, 20))


class Models(Base):
    def test_models_and_prices(self):
        w = self.w
        s = w.session("s1").command("next-stage", "5")
        s.call("m1", OPUS, usage(1000, 1000, 1000, 1000, 1000, 0))
        s.call("m2", HAIKU, usage(1, 1, 1, 0))
        s.write()
        w.ingest()
        prices = Path(w.tmp.name) / "prices.json"
        prices.write_text(json.dumps({OPUS: {"input": 5, "output": 25, "cache_read": 0.5,
                                             "cache_write_5m": 6.25, "cache_write_1h": 10}}))
        with self.subTest("roz-usage: each model its own row; a priced model gets an estimate, "
                          "an unpriced one none"):
            rows = {r["model"]: r for r in w.report("--by", "model", "--prices",
                                                    str(prices))["rows"]}
            self.assertAlmostEqual(rows[OPUS]["est_usd"], (5 + 25 + 0.5 + 6.25) * 1000 / 1e6)
            self.assertEqual((rows[HAIKU]["est_usd_priced"], rows[HAIKU]["est_usd_unknown"]),
                             (0, 1))
        with self.subTest("roz-usage: a row mixing priced and unpriced calls prints ≥, an "
                          "unpriced one —"):
            out = w.run("report", "--by", "ticket", "--prices", str(prices)).stdout
            self.assertIn("≥$0.036", out)
            out = w.run("report", "--by", "model", "--prices", str(prices)).stdout
            self.assertRegex(out, r"claude-haiku-5-5 .*—")


class Cache(Base):
    def test_categories(self):
        w = self.w
        s = w.session("s1").command("next-stage", "5")
        s.call("m1", OPUS, usage(1, 2, 30, 40, 25, 15)).call("m2", OPUS, usage(1, 2, 30, 40))
        s.write()
        w.ingest()
        row = w.report("--by", "model")["rows"][0]
        with self.subTest("roz-usage: input, cache write, cache read, output stay apart"):
            self.assertEqual((row["input"], row["cache_write"], row["cache_read"], row["output"]),
                             (2, 80, 60, 4))
        with self.subTest("roz-usage: a cache-write split the transcript lacks is unknown "
                          "(NULL, ≥), never 0"):
            self.assertEqual((row["cache_write_5m"], row["cache_write_5m_unknown"]), (25, 1))
            self.assertIn("≥25/≥15", w.run("report", "--by", "model").stdout)


class Attribution(Base):
    def setUp(self):
        self.w = World(personas={"qa": "my-qa"})

    def test_buckets(self):
        w = self.w
        a = w.session("a").prompt()
        a.call("a1")
        a.write()
        b = w.session("b").command("next-stage", "5")
        b.call("b1", tools=[b.spawn("tb", "roz-gate:em")])
        b.write()
        bs = w.session("b", agent="bx")
        bs.call("bx1", cwd=str(w.repo) + "/.git/roz-gate/wt/spec/7")
        bs.write(meta("roz-gate:em", "tb"))
        c = w.session("c").prompt()
        c.call("c1", branch="feat/9")
        c.write()
        d = w.session("d").command("next-stage", "11")
        d.call("d1").command("integrate", "12")
        d.call("d2", tools=[d.spawn("td", "my-qa"), d.spawn("te", "custom-thing")])
        d.write()
        w.session("d", agent="dq").call("dq1").write(meta(tool_use_id="td", new_shape=False))
        w.session("d", agent="dz").call("dz1").write(meta("custom-thing", "te"))
        w.ingest()
        got = {r[0]: r[1:] for r in w.sql("SELECT message_id, bucket, ticket, role, "
                                          "role_evidence FROM calls")}
        with self.subTest("roz-usage: no command and no location → unattributed"):
            self.assertEqual(got["a1"][:2], ("unattributed", None))
        with self.subTest("roz-usage: command #5 but the call ran in wt/spec/7 → ambiguous, "
                          "both recorded"):
            self.assertEqual(got["bx1"][:2], ("ambiguous", None))
            self.assertIn("#5 vs location:spec/7",
                          w.sql("SELECT ticket_evidence FROM calls WHERE message_id='bx1'")[0][0])
        with self.subTest("roz-usage: no command, a <kind>/<n> branch → the ticket, medium"):
            self.assertEqual(got["c1"][:2], ("ticket", 9))
        with self.subTest("roz-usage: two commands in one session → split at the boundary; a "
                          "sub-agent follows the segment its spawn sits in"):
            self.assertEqual((got["d1"][1], got["d2"][1], got["dq1"][1], got["dz1"][1]),
                             (11, 12, 12, 12))
        with self.subTest("roz-usage: a persona type maps to its seat through roz-persona; "
                          "meta without agentType falls back to the spawn's type"):
            self.assertEqual(got["dq1"][2:], ("qa", "spawn:my-qa"))
        with self.subTest("roz-usage: a type no seat resolves to stays other:<type>"):
            self.assertEqual(got["dz1"][2], "other:custom-thing")

    def test_stage(self):
        w = self.w
        s = w.session("s").command("next-stage", "5")
        s.call("o1", tools=[s.spawn("tq", "my-qa")]).call("o2", cwd=str(w.repo)
                                                          + "/.git/roz-gate/wt/feat/5")
        s.command("integrate", "5").call("o3")
        s.write()
        w.session("s", agent="q").call("q1").write(meta("my-qa", "tq"))
        w.ingest()
        got = dict((m, (st, ev)) for m, st, ev in w.sql("SELECT message_id, stage, "
                                                        "stage_evidence FROM calls"))
        with self.subTest("roz-usage: stage is inferred with its evidence — seat, location, "
                          "command, else unknown"):
            self.assertEqual(got, {"o1": ("unknown", "none"),
                                   "o2": ("3 implementation", "location:feat"),
                                   "q1": ("4 QA", "seat:qa"),
                                   "o3": ("6 integrate", "command:integrate")})


class SharedPatrol(Base):
    def test_patrol(self):
        w = self.w
        s = w.session("p").command("patrol")
        s.call("p1", tools=[s.spawn("t1", "general-purpose"), s.spawn("t2", "roz-gate:qa")])
        s.write()
        w.session("p", agent="x").call("x1", cwd=str(w.repo) + "/.git/roz-gate/wt/spec/3").write(
            meta("general-purpose", "t1"))
        w.session("p", agent="y").call("y1", branch="feat/4").write(meta("roz-gate:qa", "t2"))
        w.ingest()
        with self.subTest("roz-usage: a patrol pass over several issues stays shared:patrol; no "
                          "ticket receives any of it"):
            self.assertEqual({r[0] for r in w.sql("SELECT bucket FROM calls")}, {"shared:patrol"})
            self.assertEqual(w.report("--issue", "3")["rows"], [])
            self.assertEqual(w.report("--issue", "4")["rows"], [])


class Failed(Base):
    def test_interrupted(self):
        w = self.w
        s = w.session("s").command("next-stage", "5")
        s.call("m1", u=usage(1, 50, 10, 1), final=False)
        s.raw(s.base("assistant", message={"model": "<synthetic>", "content": [],
                                          "usage": usage()}))
        s.raw(s.base("assistant", isApiErrorMessage=True, message={
            "id": "e1", "model": OPUS, "content": [], "usage": usage()}))
        s.request()
        s.raw(s.base("system", subtype="compact_boundary"))
        s.write()
        w.ingest()
        rep = w.report("--by", "model")
        with self.subTest("roz-usage: an interrupted call (no stop reason on any line) is kept, "
                          "incomplete, its output a lower bound"):
            self.assertEqual((rep["rows"][0]["incomplete"], rep["rows"][0]["output"]), (1, 1))
            self.assertRegex(w.run("report", "--by", "model").stdout, r"≥1 +1 ")
        with self.subTest("roz-usage: synthetic and API-error lines are excluded and counted"):
            gaps = dict(w.sql("SELECT kind, count FROM gaps"))
            self.assertEqual((gaps["synthetic"], gaps["api_error_message"], gaps["compaction"]),
                             (1, 1, 1))
        with self.subTest("roz-usage: a request with no recorded response is counted"):
            self.assertEqual(rep["requests_without_usage"], 1)


class Incomplete(Base):
    def test_unknowns(self):
        w = self.w
        s = w.session("s").command("next-stage", "5")
        s.call("m1", u=usage(1, 2, 3, 4, drop=("cache_read_input_tokens",)))
        s.write()
        w.ingest()
        rep = w.report("--by", "model")
        with self.subTest("roz-usage: no session total → no-session-total, the residual unknown "
                          "(not 0)"):
            self.assertEqual(rep["usage_status"], {"no-session-total": 1})
            self.assertEqual((rep["outside_transcript"], rep["sessions_without_total"]), ({}, 1))
            self.assertIn("outside-transcript unknown for 1 session(s) without a session total",
                          w.run("report").stdout)
        with self.subTest("roz-usage: a missing usage key is NULL and prints unknown, never 0"):
            self.assertEqual(rep["rows"][0]["cache_read_unknown"], 1)
            self.assertIn("unknown", w.run("report", "--by", "model").stdout)


class Pricing(Base):
    def test_unknown_pricing(self):
        w = self.w
        w.session("s").command("next-stage", "5").call("m1").write()
        w.ingest()
        with self.subTest("roz-usage: no price table → no estimate (—), never $0"):
            out = w.run("report").stdout
            self.assertIn("—", out)
            self.assertNotIn("$0.0000", out)
        with self.subTest("roz-usage: a price table missing a key is a typed failure (exit 2)"):
            bad = Path(w.tmp.name) / "bad.json"
            bad.write_text(json.dumps({OPUS: {"input": 1}}))
            p = w.run("report", "--prices", str(bad), check=False)
            self.assertEqual(p.returncode, 2, p.stderr)


class Consistency(Base):
    def test_reconcile(self):
        w = World(personas={"implementer": "backend"})
        try:
            s = w.session("s").command("next-stage", "5")
            s.call("m1", OPUS, usage(1, 2, 3, 4), tools=[s.spawn("t", "roz-gate:qa")])
            s.command("patrol").call("m2", HAIKU, usage(5, 6, 7, 8, 8, 0))
            s.prompt().call("m3", OPUS, usage(9, 10, 11, 12), branch="qa/6")
            s.write()
            w.session("s", agent="q").call("q1", HAIKU, usage(2, 2, 2, 2)).write(
                meta("roz-gate:qa", "t"))
            w.ingest()
            direct = w.sql("SELECT COUNT(*), SUM(input), SUM(output), SUM(cache_read), "
                           "SUM(cache_write) FROM calls")[0]
            for dim in ("project", "ticket", "stage", "role", "model", "session"):
                with self.subTest("roz-usage: report --by %s sums to the stored calls" % dim):
                    t = totals(w.report("--by", dim))
                    self.assertEqual((t["calls"], t["input"], t["output"], t["cache_read"],
                                      t["cache_write"]), direct)
            with self.subTest("roz-usage: the buckets partition every call"):
                self.assertEqual(sum(n for _, n in w.sql("SELECT bucket, COUNT(*) FROM calls "
                                                         "GROUP BY bucket")), direct[0])
                self.assertEqual(w.sql("SELECT COUNT(*) FROM calls WHERE bucket IS NULL")[0][0], 0)
            with self.subTest("roz-usage: export --jsonl carries every stored call"):
                lines = w.run("export", "--jsonl").stdout.splitlines()
                self.assertEqual(len(lines), direct[0])
        finally:
            w.close()


def tree_digest(root):
    h = hashlib.sha256()
    for base, _dirs, names in sorted(os.walk(root)):
        for n in sorted(names):
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                h.update(p.encode() + f.read())
    return h.hexdigest()


class FailureIsolation(Base):
    def test_isolation(self):
        w = self.w
        good = w.session("good").command("next-stage", "5")
        good.call("g1")
        good.write()
        bad = w.session("bad").command("next-stage", "6")
        bad.call("b1")
        bad.lines.append('{"type": "assistant", "message": "%s' % CANARY)  # a corrupt line
        bad.call("b2")
        bad.write()
        before = tree_digest(w.projects)
        p = w.ingest(check=False)
        with self.subTest("roz-usage: a corrupt line → exit 2, the error recorded by offset and "
                          "class, every other line and file ingested"):
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertEqual(w.sql("SELECT COUNT(*) FROM calls")[0][0], 3)
            self.assertEqual(w.sql("SELECT error_class FROM ingest_errors"),
                             [("unparseable_line",)])
            st = json.loads(w.run("status", "--json").stdout)
            self.assertEqual((st["files"], len(st["errors"])), ({"ok": 1, "error": 1}, 1))
        with self.subTest("roz-usage: ingest writes nothing but the store — transcripts and HOME "
                          "untouched"):
            self.assertEqual(tree_digest(w.projects), before)
            self.assertEqual(os.listdir(w.home), [])
        with self.subTest("roz-usage: a line still being written waits; no error, read once "
                          "complete"):
            t = w.session("live").command("next-stage", "7")
            t.call("l1")
            full = "".join(x + "\n" for x in t.lines)
            path = t.path()
            path.write_text(full[:-40])
            self.assertEqual(w.ingest().returncode, 0)  # the corrupt line was reported already
            self.assertGreater(json.loads(w.run("status", "--json").stdout)["pending_bytes"], 0)
            path.write_text(full)
            w.ingest(check=False)
            self.assertEqual(w.sql("SELECT COUNT(*) FROM calls WHERE message_id='l1'")[0][0], 1)
        if os.geteuid() != 0:
            with self.subTest("roz-usage: an unreadable file → exit 2, recorded, the rest "
                              "ingested"):
                u = w.session("locked").command("next-stage", "8")
                u.call("u1")
                up = u.write()
                w.session("after").command("next-stage", "9").call("a1").write()
                os.chmod(up, 0)
                try:
                    p = w.ingest(check=False)
                finally:
                    os.chmod(up, 0o600)
                self.assertEqual(p.returncode, 2)
                self.assertIn("unreadable", p.stderr)
                self.assertEqual(w.sql("SELECT COUNT(*) FROM calls WHERE message_id='a1'")[0][0], 1)
        with self.subTest("roz-usage: a store held by another writer → exit 2 after --wait, a "
                          "message that says so"):
            conn = sqlite3.connect(str(w.db), isolation_level=None)
            conn.execute("BEGIN EXCLUSIVE")
            try:
                w.session("more").command("next-stage", "10").call("x1").write()
                p = w.ingest("--wait", "0.2", check=False)
            finally:
                conn.execute("ROLLBACK")
                conn.close()
            self.assertEqual(p.returncode, 2)
            self.assertIn("could not", p.stderr)
        with self.subTest("roz-usage: the tool imports no guard — a telemetry failure cannot "
                          "reach a gate"):
            src = TOOL.read_text()
            self.assertNotIn("guard_", src)
            self.assertNotIn("run-guard", src)


class Concurrency(Base):
    def test_two_ingests(self):
        w = self.w
        for k in range(120):
            s = w.session("s%d" % k).command("next-stage", str(k + 1))
            for j in range(50):
                s.call("m%d_%d" % (k, j), u=usage(1, 2, 3, 4))
            s.write()
        env = dict(os.environ, HOME=str(w.home))
        cmd = [sys.executable, str(TOOL), "ingest", "--db", str(w.db), "--projects-dir",
               str(w.projects)]
        with self.subTest("roz-usage: three ingests at once on one store → all succeed, the "
                          "totals of one"):
            procs = [subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE) for _ in range(3)]
            rcs = [(p.wait(), p.stderr.read()) for p in procs]
            for p in procs:
                p.stdout.close()
                p.stderr.close()
            self.assertEqual([rc for rc, _ in rcs], [0, 0, 0], rcs)
            t = totals(w.report())
            self.assertEqual((t["calls"], t["output"]), (6000, 12000))
            self.assertEqual(w.sql("SELECT SUM(n_requests) FROM files")[0][0], 6000)

    def test_ingest_while_session_appends(self):
        w = self.w
        s = w.session("live").command("next-stage", "3")
        path = s.write()
        writer = (
            "import sys, time\n"
            "lines = open(sys.argv[2]).read().splitlines(True)\n"
            "with open(sys.argv[1], 'a') as f:\n"
            "    for ln in lines:\n"
            "        half = len(ln) // 2\n"
            "        f.write(ln[:half]); f.flush(); time.sleep(0.002)\n"
            "        f.write(ln[half:]); f.flush()\n")
        feed = w.session("live")
        for j in range(60):
            feed.call("m%d" % j, u=usage(1, 3, 5, 7))
        feedfile = Path(w.tmp.name) / "feed.jsonl"
        feedfile.write_text("".join(x + "\n" for x in feed.lines))
        with self.subTest("roz-usage: ingesting while the session is still appending (lines "
                          "split mid-write) → after the last ingest, exactly the ground truth"):
            wp = subprocess.Popen([sys.executable, "-c", writer, str(path), str(feedfile)])
            while wp.poll() is None:
                w.ingest()
            w.ingest()
            t = totals(w.report())
            self.assertEqual((t["calls"], t["output"], t["cache_write"]), (60, 180, 420))
            self.assertEqual(w.sql("SELECT COUNT(*) FROM ingest_errors")[0][0], 0)


class Sensitive(Base):
    def test_no_content(self):
        w = self.w
        s = w.session("s").noise().command("next-stage", "5")
        s.call("m1", tools=[s.spawn("t", "roz-gate:qa")]).agent_result("t", "aq")
        s.lines.append('{"broken": "%s' % CANARY)
        s.cost_state(1.0, {OPUS: (1, 10, 100, 5)})
        s.write()
        q = w.session("s", agent="aq").noise()
        q.call("q1")
        q.write(meta("roz-gate:qa", "t"))
        w.ingest(check=False)
        outs = [w.run(*a).stdout for a in (("report",), ("report", "--json"), ("status",),
                                            ("status", "--json"), ("export", "--jsonl"))]
        stored = b""
        for sfx in ("", "-wal", "-shm"):
            if os.path.exists(str(w.db) + sfx):
                with open(str(w.db) + sfx, "rb") as f:
                    stored += f.read()
        for needle in (CANARY, ACCOUNT, ORG, "request body", "desc"):
            with self.subTest("roz-usage: %r never reaches the store, the errors table or the "
                              "output (content, session-owner, api-request(-blob), meta "
                              "description, Agent input)" % needle):
                self.assertNotIn(needle.encode(), stored)
                for o in outs:
                    self.assertNotIn(needle, o)


class Fork(Base):
    def test_fork_ownership(self):
        w = self.w
        a = w.session("orig").command("next-stage", "5")
        a.call("c1").call("c2")
        a.cost_state(2.0, {OPUS: (2, 20, 200, 10)})
        a.write()
        b = w.session("fork")
        b.prompt()
        b.lines += [ln for ln in a.lines if '"assistant"' in ln]  # copied: same ids and times
        b.call("c3")
        b.cost_state(3.0, {OPUS: (3, 30, 300, 15)})
        b.write()
        w.ingest()
        with self.subTest("roz-usage: a forked session's copied calls count once and belong to "
                          "the session that started first"):
            got = dict(w.sql("SELECT message_id, session_id FROM calls"))
            self.assertEqual(got, {"c1": "orig", "c2": "orig", "c3": "fork"})
        with self.subTest("roz-usage: a fork's Claude Code total (which includes its parent's) "
                          "is left out of the summed estimate"):
            rep = w.report()
            self.assertEqual((rep["cc_estimate_usd"], rep["cc_estimate_excluded_forks"]), (2.0, 1))


class Projects(Base):
    def test_scope(self):
        w = self.w
        other = Path(w.tmp.name) / "plain"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        w.session("noblock", cwd=str(other)).call("n1").write()
        w.session("gone", cwd="/nonexistent/" + CANARY).call("g1").write()
        w.session("ok").command("next-stage", "5").call("o1").write()
        with self.subTest("roz-usage: a session outside a Roz Gate project is skipped; one whose "
                          "directory is gone is skipped unless --unresolved-as"):
            out = w.ingest().stdout
            self.assertEqual([r[0] for r in w.sql("SELECT message_id FROM calls")], ["o1"])
            self.assertIn("1 session(s) outside a Roz Gate project", out)
            w.ingest("--unresolved-as", "replay-sut")
            self.assertEqual(dict(w.sql("SELECT session_id, project FROM sessions"))["gone"],
                             "replay-sut")
            self.assertNotIn("noblock", dict(w.sql("SELECT session_id, project FROM sessions")))
        with self.subTest("roz-usage: prune removes whole sessions that ended before the date; "
                          "a later ingest does not bring them back"):
            w.run("prune", "--before", "2099-01-01")
            w.ingest("--unresolved-as", "replay-sut")
            self.assertEqual(w.sql("SELECT COUNT(*) FROM calls")[0][0], 0)


class Usage(Base):
    def test_usage_and_missing_store(self):
        with self.subTest("roz-usage: a usage error exits 64, a report with no store exits 2"):
            self.assertEqual(self.w.run("report", "--by", "colour", check=False).returncode, 64)
            self.assertEqual(self.w.run("report", check=False).returncode, 2)


if __name__ == "__main__":
    unittest.main()
