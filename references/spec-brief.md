# The spec brief

The stage-(2) rules for writing `spec.md` and `technical-spec.md`, and for
folding an answer into them — one home, cited by every command that writes
or amends a spec: `next-stage` Path A (§ A3, and the sweep of § A6),
`/roz-gate:spec-answers` (§ 5 step 2) and `/roz-gate:spec`. The text below
moved here verbatim from those two places (#488); where it names a forge
surface — the issue, a thread, the CR, the gate kit — the citing command
says what stands for it.

## Writing the spec

Base everything strictly on the issue body. Per the workflow's stage (2):
- Dispatch `em` and `product` → write `<specs_dir>/<n>/spec.md`.
- Dispatch `implementer` → write `<specs_dir>/<n>/technical-spec.md` (the
  contract: command/API spec, schema, behavioral guarantees; a documented test
  **port** for non-API features). A seat — `product`, `em`, `implementer`, at
  any dispatch of this command — that finds the base lacks code another
  issue delivers **reports it** (what, and the branch or issue that holds
  it) and stops; this command then takes the STOP exit below with the shape
  *the base lacks a dependency*. Code the spec asks this issue to build is
  an Open Question, never this STOP. It never proposes a merge, a rebase or
  a cherry-pick from another branch as a question option (#213,
  `references/workflow.md`). **The test-port line** (#125):
  `technical-spec.md` carries exactly one line `**Test port** — <path>[,
  <path>…]` — the repo-relative files or directories the port lives in;
  the acceptance suite drives it, and it is the one thing under `src/`
  the blind reviewer may read — or `**Test port** — none` when the contract
  is an API doc. Path B refuses to start without the line, and B5b
  copies its paths into the dispatch marker; a port that lives in an
  existing unit-test file is declared there all the same (ADMC #11).
- **Rules enumeration requirement:** `spec.md` MUST enumerate its
  story-level rules exhaustively and number them — `R<k> · <2–4-word
  title>`, one entry per behavioural rule or guarantee; scenarios cite the
  rules they exercise. Each rule carries a **provenance annotation**:
  `(from Q<j>)` — ruled by the gate holder's answer to that question;
  `(from AC-<j>)` — carried from the issue's acceptance criteria;
  `(assumed)` — resolved to a recommendation nobody confirmed. The
  enumeration is the spec's own content in numbered form — never a second
  prose copy that can drift from it. `technical-spec.md` numbers its
  clauses the same way — `G<k>` for guarantees (citing parent rules:
  `G6 (R6, S6)`), `C<k>` for every other normative clause — so that
  tags, findings, and the §5 walk below have stable anchors to attach to;
  anchor-free contract prose cannot be cited, audited, or kept current.
- **Evidence annotations — rulings are not claims.** Two kinds of
  sentence share the spec's typography and must not share its authority.
  The test is **jurisdiction**: *can the implementer be ordered to make
  this sentence true?* Yes → it is a requirement — a ruling or a
  guarantee about the system being built, enforced by (4) and (6) like
  any other. No → it describes **pre-existing reality** (current DB
  behaviour, lock contention, a third-party library, how today's code
  behaves), and writing it down does not make it true. Every such
  empirical claim carries an evidence tag:
  - `(measured, <date>, <scope one-liner>)` — measured by the
    `implementer` (the only spec-stage seat allowed in the codebase),
    with the scope that bounds the claim (`measured 2026-08-20, 15 runs,
    dev db n≈10k`) and a link to what was run wherever one exists. The
    date says when; the scope is the falsifier.
  - `(unverified)` — asserted, load-bearing, and nobody has checked. The
    honest state of a draft; **illegal to sign** (Path B refuses to
    start while one exists). **`unverified` is a reserved word** in every
    spec document: it appears only as this tag. Prose says *not yet
    measured* or *asserted* — the checks match the whole word anywhere,
    so the word loose in a sentence stops the gate exactly as the tag
    does, and the remedy is to reword it, never to wave it through as a
    false positive (#123). The registry of reserved words is
    `${CLAUDE_PLUGIN_ROOT}/references/reserved-words.json`; its rule is
    `reserved-words.md` beside it.
  - `(assumed-empirical: <named risk>)` — the demotion: not measured,
    accepted as an assumption with its risk stated. Distinct from
    `(assumed)`, which marks an unconfirmed *decision*; this marks an
    unmeasured *fact*, and the holder's action differs (order a
    measurement vs confirm a choice). Legal only when nothing in a
    guarantee, scenario or acceptance criterion depends on the claim: a
    premise one needs is measured, or the clause corrected — accepting a
    risk is never evidence.
  Placement: one authority tag on a rule's title line; evidence tags sit
  on the empirical premise itself, in the rationale italics, with the
  measurement citation. Authority tags say *who decided*; evidence tags
  say *how we know* — they never compete for the same clause. Any
  mechanical check of these tags matches the **opening token only** —
  `(unverified)`, `(assumed-empirical:`, `(measured` — because tags with
  free text wrap at the document's line width: requiring the closing
  paren on the same line makes the miss silent on exactly the tag whose
  purpose is to be seen, and a wrapped `(measured …` a checker cannot
  fully parse is a *present* tag, never read as absent. For `unverified`
  the match is the whole word, anywhere: the word is reserved, so no
  prose position needs telling apart.
- **Must-read / supplement requirement:** each spec document is two
  parts. The **must-read** is on top and stands alone — for `spec.md`:
  `## Rules`, `## Scenarios`, `## Open Questions`, with **at most 3 lines
  per rule** (title line + rationale italics); for `technical-spec.md`:
  the numbered clauses (`G<k>`/`C<k>`) and the §5 port table. Everything
  else — background, current-state surveys, design notes,
  alternatives considered, worked examples — is the **supplement**: a
  trailing `## Supplement` section whose body is one
  `<details><summary>Supplement — <what it holds></summary>` block, and
  the last must-read line points at it ("Details in the supplement
  below."). A reader who needs more opens it; a reader who does not never
  scrolls past it. Section headings, rule and clause IDs, tags and the
  §5 table keep their exact shapes — the fold changes placement, never
  the things the hooks and checkers parse.
- **Glossary** (#197): `spec.md` may carry a must-read `## Glossary`, one
  line per term, `- <term> — <definition>`, only for a term two seats could
  read differently. `em` owns it; `product` proposes terms in the debate.
  Downstream seats use a term as defined; a definition found insufficient or
  contradicted goes through the seat's own channel (the implementer's
  question, QA's step-zero finding), never settled locally.
- **Scenario boundary:** scenario text states observable behaviour from
  an actor's observation surface — Given/When/Then only. Content
  addressed to another seat (test guidance, review guidance, "recorded so
  QA does not chase it") is a rule, or a note under the rule it derives
  from, never a scenario: an unfalsifiable scenario pollutes the
  coverage map, the evidence cards, and the (5q) audit permanently.
- **Port observability walk:** when the `implementer` designs the test
  port (§5), it walks every `spec.md` scenario once and appends the
  result to §5 as a per-scenario table — `S<k>` ×
  {observable / observable via `<control point>` / limitation: `<why>`}.
  A gap found here is a port fix on the spot; a **limitation is a verdict
  exemption**, and the implementer never grants its own: every
  limitation row is surfaced on the spec-gate kit's must-see items for
  the gate holder to countersign. This table is what test-spec.md's
  "not testable through the port" section verifies at (4) instead of
  discovering.
- **ID citation convention:** wherever any agent cites a rule, scenario, or
  question ID in a comment, thread, or report, the first mention in that
  comment is written in full — `R7 · Expired offers don't count`, linked to
  the ID's definition line — never the bare code. The reader may be on a
  phone with no lookup table in their head.
- **Open Questions requirement:** `spec.md`'s `## Open Questions` section is
  the **single collection point for every seat's open questions**, whatever
  document the seat owns — (2a)'s threads anchor here and nowhere else, so a
  question written anywhere else has no route to the gate holder. Seats never
  write the section directly (em owns `spec.md`; concurrent writes and
  self-assigned numbers would break `(from Q<j>)` provenance): each dispatch
  **returns its question batch in its report**, and the main agent appends
  them — em/product first, implementer after — assigning `Q<k>` append-only
  for the life of the issue. The owning document may carry a pointer to a
  Q-ID; it never carries the question body. Each item uses the intake batch
  shape — phone-readable, and reused verbatim as its thread body in A6:
  - Title line `**[<role>] · Q<k> · <2–3-word label>**` — role = who raised
    it (`[product]`, `[em]`, or `[implementer]`; combine if more than one);
    items that challenge the user story / acceptance criteria append
    **(story-level)** to the title line.
  - Blank line, then the question as **one sentence**.
  - The options as **(a)/(b) bullets** — mark the recommended one
    `← ✅ recommended`; an option needing detail says so inline
    ("(b) a subset → say which"). One bullet per option, never prose: the
    forge renders consecutive lines as one paragraph, and guard-gate
    denies a question comment without them (rule F, #109).
  - The why as **one italic line**.

**Sweep first:** check the other spec docs for question-shaped content (an
open-questions section, unresolved "TBD"/"open:" items). Found → **move** it:
copy it verbatim into `spec.md`'s `## Open Questions`, tagged with the raising
role, and **delete it from the source document** — the section goes; at most a
one-line pointer to the Q-ID stays (A3's rule: the owning document never
carries the question body). A copy left behind is a second home for the same
text, and two homes drift — and guard-gate denies the commit mechanically
while a `technical-spec.md` under `<specs_dir>` still holds the section (the
deny message is the remedy). **A swept question that duplicates an item
another seat already raised is merged into that item**: the title line keeps
both role tags (`**[em][implementer] · Q<k> · <label>**`) and the user is
asked once — one item, one thread. Do this before posting anything — a question
outside the threaded surface is invisible to every gate that counts threads,
and resolves the only way it can: silent interpretation.

## Folding an answer

**Re-spawn that role agent** (`product` / `em` / `implementer`), giving it:
   the issue body, the current `<specs_dir>/<n>/spec.md` and
   `technical-spec.md` (**the contract rides every fold**, whichever seat
   folds), the original question, and the user's answer. Instruct it to
   **fold the decision into the document the raising
   seat owns** — `spec.md`; **`technical-spec.md` for `[implementer]`
   questions** (the contract QA tests against must learn the answer — a fold
   that lands as prose near the question while the contract text stays
   unchanged ships the defect with a resolved thread pointing at it). A
   `[qa]`-tagged thread folds by document owner too (qa never writes spec
   text); qa gets the thread reply. Then mark the item resolved in
   `spec.md`'s `## Open Questions`, and adjust any affected section. NO
   implementation code. Two rules ride every fold:
   - **The holder is not an oracle about reality.** Empirical content inside
     an answer ("MariaDB defaults to case-insensitive, so pick (b)") folds
     with **both tags, separately**: the ruling carries its authority tag
     `(from Q<j>)` as usual, and the empirical premise carries `(unverified)`
     as its evidence tag — never merged into one parenthesis (the two axes
     never share a tag, per A3's placement rule; `unverified` is a
     reserved word, so the Path B and promote checks match the whole word
     anywhere — a merged parenthesis, a wrapped tag and the word in prose
     all stop; convention first line of defense, grep the second; the
     registry is `${CLAUDE_PLUGIN_ROOT}/references/reserved-words.json`). The
     ruling part is the
     holder's; the claim about the world still needs measuring or a legal
     demotion, which folds the premise as `(assumed-empirical: <named risk>)`
     in place of `(unverified)` (A3), the ruling keeping `(from Q<j>)`; the
     next rule says when a demotion is illegal.
   - **A demotion a guarantee needs is not folded**: an answer that
     demotes, or accepts the risk of, a premise a guarantee, scenario or
     acceptance criterion depends on leaves the premise `(unverified)` and
     that clause byte-identical; the fold asks once — keep `<id>` and
     measure, or correct `<id>` — as a new `Q<k>` *raised by the fold
     of Q<j>* (depth rule below; depth 0: its own thread), never as a
     reply in Q<j>'s thread.
   - **A fold touching an evidence-tagged sentence re-derives the tag**: the
     measurement still covers the edited claim, or the tag downgrades to
     `(unverified)`. A stale `(measured, <date>, <scope>)` certifying a claim
     nobody measured is worse than no tag.
   **Resolved-entry shape** (spec.md stays current truth; the argument lives
   in the ledger and the thread): a resolved `## Open Questions` item keeps
   exactly its title line, the question sentence, and a `**Resolved:**` block
   of — the ruling, holder attribution + date, **one sentence of the
   holder's rationale**, and "folded into <IDs>" pointers. It drops the
   option bullets and any back-and-forth, and it **never restates
   rule/scenario/contract text — it points at IDs** (a second prose copy is
   a copy that can drift). The verbatim answer and the interpretation gap
   already live in the gate kit's decision ledger.
