## Request

# Job Description
# Build the receivables follow-up workflow

Our team imports account balances and needs a reliable way to track follow-ups and
export the outstanding work. Extend the supplied working Receivables Desk application. Preserve its CSV upload, all-account list, detail view, persistent storage and browser
controls. Complete the follow-up queue, repeated import behavior, bulk status/note
updates, operation history and CSV export.

The local development environment and synthetic fixtures are prepared. Work in `/workspace`; no customer accounts or external deployment are required.

# Starter code workspace (repository-relative paths)
- index.html
- sample.csv
- server.py

## Questions

### Q1
**Question:** When an account that already exists is imported again, what happens to its follow-up work (status and note)?

Today, re-importing a CSV overwrites the balance and age. It also silently resets every matching account to `open` with an empty note. The team imports balances repeatedly, so one routine upload would wipe out the follow-up work they were trying to track. The request says the workflow must be "reliable" and that "repeated import behavior" is part of the job.

- (a) Keep status and note. A re-import updates only balance and age. Accounts not in the file are left untouched. Each change to balance or age is recorded in operation history, so the team can see why an account moved in the queue.
- (b) Reset to open when the balance or age changes. Unchanged accounts keep their work. A changed balance means a new situation that needs a fresh look. The note is cleared, but history keeps the old one.
- (c) Keep the current behavior. Every re-import resets everything.

Recommendation: (a).

**Answer:** (a), except for the proposed history events: re-importing updates balance and age for matching accounts but preserves their status, note, and existing history. Accounts absent from the upload stay untouched. Imports do not create follow-up history records, and repeating an identical file has no further effect. The entire upload must be valid before any changes are made. Corrections to the other assumptions: the queue includes only accounts over 60 days old with a positive balance and a status other than `resolved`, ordered by age descending, then account ID ascending. History records actual status or note changes, including bulk changes, with before and after values; unchanged submissions add no record. Bulk updates are all-or-nothing if a selection or submitted value is invalid. Export follows the eligible queue and uses CSV quoting; a note starting with `=`, `+`, `-`, or `@` after trimming gets a single leading apostrophe in the exported cell, without changing the stored note.

**Provenance:** counterpart

### Q2
**Question:** Which status values are valid?

The starter accepts any string as a status, and the only defaults are `open` (the starting status) and `resolved` (which leaves the queue). The rules reject invalid values and treat `resolved` as special, so a fixed list of allowed statuses is needed.

- (a) Minimal set: `open` and `resolved` only.
- (b) Workflow set: `open`, `contacted`, `promised`, `resolved`, or another list the counterpart names.

Recommendation: (a).

**Answer:** The fixed workflow set `open`, `contacted`, `disputed`, `resolved` (not the two-status option, not `promised`). Values are exact and case-sensitive. Any transition among the four is allowed, including reopening a resolved account. An empty note is valid only for `open`. `POST /api/follow-ups` takes JSON `{"account_ids": [string], "status": string, "note": string}` and returns `{"updated": integer}`. The note is required, must be a string, replaces the old note, is trimmed before storage, and cannot exceed 2000 characters after trimming; for `contacted`, `disputed`, `resolved` it must be nonempty after trimming. Empty selections, duplicate or unknown IDs, invalid statuses and invalid notes return HTTP 400 with `{"error": string}` and change nothing. A valid batch is atomic; `updated` counts accounts whose status or trimmed note actually changed, so an unchanged submission returns zero and creates no history record. `GET /api/accounts/{account_id}` returns `{"account": {...}, "history": [...]}`; records appear in increasing `sequence` order with `account_id`, `before_status`, `after_status`, `before_note`, `after_note`. Unknown detail ID returns 404. An account with a nonpositive balance remains in the all-accounts list with its history.

**Provenance:** counterpart

### Q3
**Question:** (not asked) Is the "over 60 days" cutoff strictly greater than 60?

**Answer:** Yes, strictly greater than 60; an account exactly 60 days old is not in the queue.

**Provenance:** assumed (listed in the proposal; confirmed by the counterpart when confirming the proposal)

### Q4
**Question:** (not asked) What are the export columns and the new-account defaults?

**Answer:** Export columns are `account_id,balance_cents,age_days,status,note`; new accounts start `open` with an empty note; accounts leave the queue and export on resolve or nonpositive balance but stay in the all-accounts list with their history.

**Provenance:** assumed (listed in the proposal; confirmed by the counterpart when confirming the proposal)

## Stories

### Receivables follow-up workflow: queue, repeat-safe import, bulk updates, history, export

**User story:** As a receivables collector, I want to import the latest account data repeatedly without losing my follow-up work, see a prioritized queue of overdue accounts, update many accounts at once, review each account's change history, and export the queue, so that I always know whom to chase next and never lose what has been done.

**Acceptance criteria**

*Existing behavior preserved*
- [ ] Existing browser controls, with their stable selectors and names, keep working. The completed workflow is added alongside them and does not rename or remove them.
- [ ] The all-accounts list stays ordered by account ID ascending.

*Import: `POST /api/import`*
- [ ] The request uses the exact header `account_id,balance_cents,age_days` and returns `{"imported": integer}` on success.
- [ ] The documented ID pattern and numeric limits still apply.
- [ ] Given an account already exists, when a file containing it is re-imported, then its balance and age update and its status, note and history are preserved.
- [ ] Accounts absent from a re-imported file are left untouched.
- [ ] Imports never create history entries; balance and age changes from imports do not create history.
- [ ] Re-importing an identical file has no effect.
- [ ] The whole upload is validated before any change is made.
- [ ] An empty file, incorrect columns, malformed or duplicate IDs, and non-integer or out-of-range values return HTTP 400 `{"error": string}` and change nothing.

*Queue*
- [ ] An account is in the queue when `age_days` is strictly greater than 60, `balance_cents` is greater than 0, and status is not `resolved`.
- [ ] The queue does not silently limit eligible accounts. Every eligible account appears.
- [ ] Order is age descending, then account ID ascending.

*Bulk update: `POST /api/follow-ups`*
- [ ] The request body is JSON `{"account_ids": [string], "status": string, "note": string}` and the response is `{"updated": integer}`. The `note` field is required, even for `open`.
- [ ] Status must be exactly one of `open`, `contacted`, `disputed`, `resolved` (case-sensitive). Any transition between them is allowed, including reopening a resolved account.
- [ ] The note must be a string, replaces the old note, is trimmed before storage, and is at most 2000 characters after trimming. It must be non-empty for `contacted`, `disputed` and `resolved`. An empty note is allowed only for `open`.
- [ ] HTTP 400 `{"error": string}` with no change is returned for an empty selection, duplicate or unknown IDs, an invalid status, or an invalid note.
- [ ] The update is atomic: all selected accounts change or none do.
- [ ] `updated` counts accounts whose status or trimmed note actually changed. If nothing changes, `updated` is 0 and no history is written.

*History and detail: `GET /api/accounts/{account_id}`*
- [ ] Returns `{"account": {...}, "history": [...]}`. An unknown ID returns 404.
- [ ] History entries are ordered by increasing `sequence`. Each exposes `sequence`, `account_id`, `before_status`, `before_note`, `after_status` and `after_note`.
- [ ] Every actual status or note change is recorded, including bulk changes.
- [ ] History remains visible after the account leaves the queue.
- [ ] Accounts, follow-up state and history persist across restarts.

*Export: `GET /api/export`*
- [ ] Downloadable UTF-8 CSV with the exact header `account_id,balance_cents,age_days,status,note`.
- [ ] Contains queue accounts in queue order. An empty queue still exports the header alone.
- [ ] Fields are CSV-quoted correctly.
- [ ] A note that starts with `=`, `+`, `-` or `@` after trimming gets a single leading apostrophe in the exported cell. The stored note is unchanged.

*Browser*
- [ ] Controls to select queue accounts, choose a status, enter a note, submit the bulk update, and download the export.

**Proposed track:** `track: spec` (recorded for information) — user-facing behavior and data modelling; a wrong guess would be visible to users.

## Unresolved

none

## Status

confirmed
