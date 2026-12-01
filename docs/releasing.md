# Releasing

How a roz-gate version ships — for the maintainer, and for an agent
preparing one. An agent may prepare every step. The two that publish —
merging the release PR, and pushing "Publish" on the release — belong to
the maintainer; since 2026-10-11 the second is delegated to the `/release`
skill ([below](#the-release-skill)). Merging stays the maintainer's.

## Where the version moves

Only in the release PR (step 2). A feature PR never touches
`.claude-plugin/plugin.json`; it carries a `## Release note` section in
its body instead, and CI's `release-note` job refuses a PR that changes a
behaviour path (`agents/`, `bin/`, `commands/`, `references/`, `templates/`,
`hooks/`, `scripts/`, `skills/`) without one. The release is assembled from those
sections, never reconstructed. (Until 1.39.0 the pre-push gate demanded the
bump in every feature PR — and every second feature PR conflicted on that
one line, issue #131.)

## Minor or patch

A judgment, and the release history is the guide:

- **minor** — a new hook rule (1.14.0 rule C, 1.15.0 rule D, 1.16.0 rule
  E), a new command, or a body of work worth its own line (1.17.0: D4, the
  red-proof requirement, the ledger index — no runtime change);
- **patch** — fixes and clarifications (1.16.1, 1.16.2), docs catch-up
  (1.16.3);
- **major** — the loop's stage order or a stage's meaning changes for every
  adopter (2.0.0: QA starts after the implementation lands, #140). Rare,
  and never for a hook rule alone.

## Steps

1. **See what is in it.** Everything merged since the last tag, and
   whether any of it changes what a target repo runs:

   ```sh
   git fetch origin --tags
   git log --merges --format='%s' v<prev>..origin/main
   git diff --stat v<prev> origin/main -- agents bin commands references templates hooks scripts skills .claude-plugin
   ```

2. **Bump, with its changelog entry.** Branch `release/<x.y.z>` from
   `origin/main`. Write the release note — assembled from the merged PRs'
   `## Release note` sections ([below](#the-release-note)) — to a file
   outside the repo, and keep its path in `NOTES` for step 3. Change
   `.claude-plugin/plugin.json`'s `version`, then give `CHANGELOG.md` the
   entry the release will have:

   ```sh
   NOTES=<a path outside the repo>/notes-<x.y.z>.md   # step 3 publishes this same file
   python3 tools/changelog.py --pending v<x.y.z> "$NOTES" "<title>"   # title defaults to the tag
   ```

   Commit both as `release: <x.y.z>`, with one paragraph saying why minor
   or patch. This is the only commit that ever moves the version, and the
   release's only PR: the changelog rides in it (until 2.5.1 it was a
   second PR after publishing, one more merge per release). Open the PR;
   the maintainer merges it.

3. **Draft the release** against the release PR's merge commit. Take the
   SHA from the PR itself, not from `origin/main`: a local `origin/main`
   fetched before the merge still points at the pre-bump commit, and the
   tag would be created there, without the bump (codex review, PR #32).
   Check the version at that commit before drafting. The SHA must be the
   full one; the API rejects a short one.

   ```sh
   SHA=$(gh pr view <release-pr> --json mergeCommit --jq .mergeCommit.oid)
   git fetch origin && git show "$SHA:.claude-plugin/plugin.json" | grep '"version"'   # must say <x.y.z>
   gh release create v<x.y.z> --draft --target "$SHA" \
     --title "<title>" --notes-file "$NOTES"   # step 2's title and file
   ```

   A draft is private and has no tag yet.

4. **Publish.** The maintainer reads the draft on GitHub and publishes
   it; publishing creates the tag.

5. **The changelog is already in** — the release PR carried the entry.
   The file is regenerated from the releases on every run, so a published
   release that differs from its pending entry (a later date, an edited
   note) is corrected by the next release PR's run:

   ```sh
   python3 tools/changelog.py --check   # exit 1 while CHANGELOG.md differs from the releases
   ```

   Never edit `CHANGELOG.md` by hand. To fix a note, `gh release edit`
   it; the next release PR carries the fix.

## The release note

Bullets, never one dense paragraph. Every release since 1.17.0 uses this
layout; the older ones stay as written.

```markdown
**No runtime change.** <why the version moved anyway>
— or —
**Behavior:** <what changes for a target repo, in one sentence>

### Behavior
- **<subject>**: <what changed, and the measurement or defect behind it>

### Evals
- **<subject>**: …

### Hooks
### Tooling
### Docs

### Checks
Hook tests N/N · lint N/N · red-proofs N/N · ruff · judgment `--check` · ledger `--check` current
```

- **The first line is the runtime impact**, bold, before any section: it
  is what a target repo's operator needs to know first.
- **Sections in this order** — Behavior, Evals, Hooks, Tooling, Docs,
  Checks — and any empty one left out.
- **Each bullet opens with a bold subject.** Where a change was promoted
  from a measurement, say which (*"D2 measured 4/5 on prose"*): the
  release is where "why does this rule exist" gets answered.
- **Code formatting for every path, command and placeholder.** GitHub
  swallows a bare `<n>` as an HTML tag: v1.17.0's first draft rendered
  `spec/<n>` as "spec/".
- **A prose cap that moved is an Evals bullet** — which cap, from what to
  what, and the PR that raised it (lint `L21`, `evals/CONTRIBUTING.md`
  § 9). Lowering a cap after a cut is a release-time step, the
  maintainer's call.
- **Checks** is one line: the counts from `hooks/tests/run_tests.py`,
  `evals/lint/run_lint.py` and `evals/replay/run_redproofs.py` on the
  released commit, then the checks that only pass or fail.

## The `/release` skill

`.claude/skills/release/SKILL.md` runs these steps on Haiku (#236), in a
worktree off `origin/main`; the maintainer still merges every PR.

- **`/release prepare <x.y.z>`** — steps 1 and 2: reads each merged PR's
  `## Release note` and stops on a behaviour-path PR without one, runs the
  full gate once on the released tree (hook tests, lint, ledger `--check`,
  red-proofs), commits the bump and the pending entry, proves that commit
  touches only `plugin.json` and `CHANGELOG.md` (#248), and opens the
  release PR.
- **`/release publish <release-pr>`** — steps 3 to 5 once the PR is
  merged: the title and body come from the merged `CHANGELOG.md` entry,
  never a scratch file; the release is created on the merge commit and
  published at once, not drafted; then `changelog.py --check`, a "Shipped
  in" comment on each issue the release closes, and the merged branches
  removed.
