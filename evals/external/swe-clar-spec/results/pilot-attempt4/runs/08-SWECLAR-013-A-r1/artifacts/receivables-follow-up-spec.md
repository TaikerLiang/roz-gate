# Receivables Desk: Follow-up Workflow Specification

Status: draft for review. This document describes behaviour only. It does not change any code.

## 1. Purpose and scope

The team imports account balances (CSV) and needs to track follow-ups reliably and export the outstanding work. The existing app already provides CSV upload, an all-accounts list, a detail view, SQLite persistence and browser controls. These must keep working. This spec covers the five areas to complete:

1. Follow-up queue
2. Repeated import behaviour
3. Bulk status and note updates
4. Operation history
5. CSV export

Out of scope: authentication, multi-user identity, external deployment, real customer data, payments, and automated contact with debtors.

## 2. Findings in the starter (baseline to correct)

Read from `server.py` and `index.html`. Each item is something the finished work must change, or a behaviour it must keep.

| # | Observed behaviour | Consequence |
|---|---|---|
| F1 | Re-importing an existing `account_id` sets `status='open'` and `note=''`. | Re-import silently destroys follow-up work. |
| F2 | The `audit` table exists but nothing writes to it. | `history` is always empty. |
| F3 | `follow_up` accepts any string as status. | Bad statuses can be stored, e.g. through a direct API call. |
| F4 | `follow_up` silently skips unknown IDs and counts only the rows changed. | Partial success looks like success. |
| F5 | `follow_up` has no note length limit on the server. The textarea has `maxlength=2000` only. | The limit is bypassable. |
| F6 | `follow_up` has no no-op detection, and duplicate IDs in the request are not handled. | Meaningless history rows would result. |
| F7 | `queue()` is `balance_cents > 0` sorted by age descending then ID. It ignores status. | Resolved accounts stay in the queue forever. |
| F8 | `/api/export` exports all accounts, but the UI link says "Export queue". | The label and behaviour disagree. |
| F9 | The export writes notes raw, and `csv.writer` uses CRLF. | Cells starting with `= + - @` are interpreted as formulas by spreadsheets. |
| F10 | The UI clears the selection on every refresh and shows only "Done" or an error. | The user gets poor feedback. |
| F11 | The detail view shows no balance, age or status, and history shows only status and note. | The history is hard to interpret. |
| F12 | A POST matches `self.path` exactly, so a query string yields 404. The detail view does a full scan. | Minor; not a requirement unless noted. |
| F13 | Import validation (header exact, unique IDs, integer ranges, all-or-nothing) is already sound. | Keep it, and extend it per section 5. |

## 3. Domain model

**Account**
- `account_id`: `[A-Za-z0-9_-]{1,40}`. It is case-sensitive, so `a1` and `A1` are different accounts (assumption A3).
- `balance_cents`: integer, |value| ≤ 10^12. Positive means money owed. Zero or negative means nothing owed.
- `age_days`: integer from 0 to 36500.
- `status`: one of `open`, `contacted`, `disputed`, `resolved`. These are the four values the UI offers.
- `note`: text, at most 2000 characters. An empty note is allowed.

**Operation**: one user action that changes data. It is either an import or a bulk follow-up update. It is applied atomically. It has:
- an `operation_id`, which is monotonic and unique,
- a `type`,
- a UTC timestamp,
- a summary.

**History entry**: one row per account changed by an operation. It records the account, the operation, the before and after values of status, note, balance and age, and the change kind.

## 4. Functional requirements

### 4.1 Follow-up queue (FR-Q)

- FR-Q1: The queue lists accounts that still need work. An account is in the queue if and only if `balance_cents > 0` AND `status != 'resolved'`.
- FR-Q2: `disputed` accounts remain in the queue. They are outstanding and are shown with their status. Section 9 (D1) asks the business to confirm this.
- FR-Q3: Order is `age_days` descending, then `balance_cents` descending, then `account_id` ascending. The result must be deterministic. (The starter breaks ties by ID only. Adding balance is a proposed change, see D2.)
- FR-Q4: The queue is computed from current stored data on every request. It is not a stored list. An account therefore enters or leaves the queue automatically when its balance or status changes, whether by import or by update.
- FR-Q5: The queue view shows the same columns as the all-accounts view. It also shows the note, or a truncated note with the full text available in detail.
- FR-Q6: The "All accounts" view continues to list every account, including zero, negative and resolved ones, ordered by `account_id`.
- FR-Q7: A new account created by import has status `open` and an empty note.

### 4.2 Repeated import (FR-I)

- FR-I1: Import is an upsert keyed on `account_id`.
- FR-I2: For an existing account, import updates only `balance_cents` and `age_days`. It preserves `status` and `note`. This replaces the starter's reset (F1).
- FR-I3: Exception to FR-I2: when a re-import moves an account's balance from `≤ 0` to `> 0`, or the account is `resolved` and its balance increases, the account is considered to have new debt. Its status returns to `open` and the note is kept. This is recorded in history with kind `reopened`. The exact trigger is unresolved (D3). Until the business decides, the default is: a `resolved` account whose new balance is greater than its previous balance is reopened.
- FR-I4: Accounts present in the database but absent from the file are left untouched. They are not deleted and not zeroed (assumption A5).
- FR-I5: Importing the same file twice is idempotent. The second run changes nothing, writes no history entries for unchanged accounts, and reports `unchanged` counts.
- FR-I6: The import response reports `created`, `updated`, `unchanged` and `reopened` counts. Together they must equal the number of data rows. The UI shows them in the status message.
- FR-I7: Import is all-or-nothing. If any row is invalid, nothing is written, no history is added, and the error identifies the first offending row number (1-based, excluding the header) and the reason. The current generic messages should name the row.
- FR-I8: Validation (kept from the starter): exact header `account_id,balance_cents,age_days`; at least one row; ID pattern; unique IDs within the file; integers only; balance limit; age range.
- FR-I9: Tolerance, proposed (A4): a UTF-8 BOM, CRLF or LF line endings, and blank lines are accepted. Whitespace around values is rejected rather than trimmed, to avoid silently merging IDs. Header case and column order remain strict.
- FR-I10: Each import creates one operation of type `import`. Each created, changed or reopened account gets a history entry. Unchanged accounts get none.
- FR-I11: The 2,000,000 byte request limit stays. Exceeding it returns 400 with a clear message.
- FR-I12: A concurrent import and bulk update must serialize. The result must equal some sequential ordering of the two, with no lost updates.

### 4.3 Bulk status and note updates (FR-B)

- FR-B1: The user selects one or more accounts in the current view, chooses a status, optionally enters a note, and saves. The request is applied to every selected account.
- FR-B2: Validation happens before any write:
  - `account_ids` must be a non-empty list of strings, with a maximum of 1,000 entries (A7).
  - `status` must be one of the four allowed values, otherwise 400.
  - `note` must be a string of at most 2000 characters, counted in Unicode code points, otherwise 400.
  - Every ID must exist. If any is unknown, the whole request fails with 404 or 400 and lists the unknown IDs. Nothing is changed (F4).
- FR-B3: Duplicate IDs in the request are collapsed. The account is updated and recorded once.
- FR-B4: The whole bulk update is one transaction and one operation. It either fully applies or not at all.
- FR-B5: Note semantics. The note field replaces the stored note for each selected account. The UI makes this explicit and offers a choice, "Replace note" or "Keep existing notes". Keeping existing notes is the default when the note box is empty, so a status-only bulk change does not wipe notes. The API expresses this by omitting `note`, or by sending an explicit `note_mode` of `replace` or `keep`. Section 9 (D4) covers append as an alternative.
- FR-B6: An account whose resulting status and note equal its current values is a no-op. It is counted as `unchanged`, and no history entry is written. If every account is a no-op, the response is 200 with `updated: 0`, and no operation is recorded.
- FR-B7: The response returns `operation_id`, `updated`, `unchanged`, and the list of updated account IDs.
- FR-B8: Status transitions are unrestricted among the four values (A6), including `resolved` back to `open`.
- FR-B9: After saving, the UI refreshes the current view. It reports how many accounts were updated and how many were unchanged. Selection of rows that remain visible should be retained or cleared consistently. Proposed: clear on success, keep on failure so the user can retry.
- FR-B10: The UI also offers "Select all visible" and "Clear selection". Saving with nothing selected shows an error and sends no request.
- FR-B11: Saving with a status that moves accounts out of the queue (`resolved`) removes them from the queue view on refresh. The message says so.

### 4.4 Operation history (FR-H)

- FR-H1: Every change to `status`, `note`, `balance_cents` or `age_days` made by an import or a bulk update is recorded in the `audit` table (extended, see 6.3) in the same transaction as the change. A change without a history row, or a history row without a change, must be impossible.
- FR-H2: Each history entry has:
  - a sequence number,
  - an `operation_id`,
  - an operation `type` (`import` or `follow_up`),
  - a UTC timestamp in ISO 8601,
  - the account ID,
  - before and after values for status, note, balance and age,
  - a change kind: `created`, `updated`, `reopened` or `follow_up`.
- FR-H3: The detail view lists an account's history, newest first, with timestamp, type, and a readable diff (e.g. `open → contacted`, "balance 24000 → 18000"). It must also show the account's current balance, age, status and note (F11).
- FR-H4: History is append-only. No API edits or deletes entries. A new account's creation is recorded with `before` values empty.
- FR-H5: A new endpoint lists operations, newest first, with their type, time and counts. A drill-down shows the accounts affected. The endpoint is paginated (default 50, maximum 200). The UI exposes it as an "Operation history" section. (Whether the UI section is required or an API alone is sufficient is D6.)
- FR-H6: History for an unknown account returns 404 (existing behaviour). History for a known account with no entries returns an empty list.
- FR-H7: History survives restarts, since it is in the same SQLite file. Order is by sequence, never by timestamp alone.
- FR-H8: All note text, IDs and values are rendered as text (`textContent`), never as HTML (the starter already does this).

### 4.5 CSV export (FR-E)

- FR-E1: The "Export queue" control downloads exactly the follow-up queue as defined in FR-Q1, in the FR-Q3 order. This corrects F8. If the business wants a full-account export, it is a separate control, "Export all accounts" (D5).
- FR-E2: Columns: `account_id,balance_cents,age_days,status,note`, in that order, with a header row. Stored values are not transformed. Balances remain integer cents.
- FR-E3: The file is valid RFC 4180 CSV. Fields containing commas, double quotes or line breaks are quoted, and quotes are doubled. Notes with newlines round-trip correctly. Encoding is UTF-8. Line terminator is CRLF. A BOM is not added (A8).
- FR-E4: Spreadsheet formula injection. Notes and IDs that begin with `=`, `+`, `-`, `@`, tab or carriage return are prefixed with a single quote `'` in the export, so spreadsheets do not execute them. Numeric columns are exempt: a negative balance is exported as is. Because queue rows have positive balances, this exemption rarely arises (A9). Section 9 (D7) notes the trade-off, that the exported note is no longer byte-identical to the stored one.
- FR-E5: The export reflects committed data at the moment of the request, consistent within one snapshot (a single read transaction).
- FR-E6: When the queue is empty, the file contains the header row only and returns 200.
- FR-E7: Response headers: `Content-Type: text/csv; charset=utf-8` and `Content-Disposition: attachment; filename="follow-ups.csv"`. The file name is fixed.
- FR-E8: Export is read-only and records no operation.

## 5. Business rules (summary)

| ID | Rule |
|---|---|
| BR1 | Queue = positive balance and status not `resolved`. Oldest first. |
| BR2 | A re-import never erases a note or a status, except the reopening rule in FR-I3. |
| BR3 | Import and bulk update are atomic. Partial results are never visible. |
| BR4 | Valid statuses are exactly `open`, `contacted`, `disputed`, `resolved`. |
| BR5 | Notes are at most 2000 characters. The limit is enforced server-side. |
| BR6 | Every data change has a matching, immutable history entry. |
| BR7 | No-op changes create no history and no operation. |
| BR8 | Money is integer cents everywhere. No floating point. |
| BR9 | Accounts are never deleted by the application. |
| BR10 | Exports neutralise formula-leading text. |

## 6. Interfaces

### 6.1 Existing endpoints (kept, with changed behaviour)

| Endpoint | Change |
|---|---|
| `GET /` | None |
| `GET /health` | None |
| `GET /api/accounts` | None |
| `GET /api/queue` | New definition, FR-Q1 and FR-Q3 |
| `POST /api/import` | Preserve work, return counts, name the failing row (4.2) |
| `POST /api/follow-ups` | Validation, atomicity, no-op handling, history (4.3) |
| `GET /api/accounts/{id}` | History entries extended (4.4) |
| `GET /api/export` | Queue only, escaped (4.5) |

### 6.2 New endpoints

- `GET /api/operations?limit=&before=`: list operations.
- `GET /api/operations/{operation_id}`: one operation with its affected accounts.
- Optionally `GET /api/export?scope=all` (D5).

Error responses keep the starter's shape: `{"error": "<message>"}`. Use 400 for invalid input, 404 for unknown accounts or operations, and 413 for oversized bodies (the starter uses 400, so this is a possible change, D8).

### 6.3 Storage

- The existing `accounts` table is unchanged in shape. Existing databases must still open and keep their data (migration is additive).
- New `operations` table: `operation_id`, `type`, `created_at`, summary counts.
- The `audit` table gains `operation_id`, `created_at`, `change_kind`, and before and after columns for balance and age. This is done with `ALTER TABLE ... ADD COLUMN` on startup if missing. Existing rows are kept, and their new columns are null.
- All writes use `BEGIN IMMEDIATE`. Connections are closed after use.

### 6.4 UI

- Keep: the file input and Import button, the All accounts and Follow-up queue buttons, checkboxes, the status select, the note textarea, Save, the account detail view, and the export link.
- Add: an active-view indicator, "Select all visible", note-mode choice, result counts in the message line, a fuller detail panel, an operation history panel, and an empty-state message for an empty queue.
- The status message must be exposed as a live region (the starter already has `role="status"`). Errors must be distinguishable from successes in text, not by colour alone.
- Controls are keyboard-operable and have labels. Checkboxes keep their `aria-label`.

## 7. Acceptance criteria

Each criterion is testable against a fresh database.

**Queue**
- AC-Q1: Given accounts with balances 100, 0 and -50, only the 100 account is in the queue.
- AC-Q2: Given a positive-balance account set to `resolved`, it is absent from `/api/queue` and still present in `/api/accounts`.
- AC-Q3: Given a `disputed` positive-balance account, it is in the queue.
- AC-Q4: Given ages 70, 25 and 70 where the two 70s have balances 5 and 9, the order is the 9 account, the 5 account, then 25.
- AC-Q5: Given the sample file `sample.csv`, the queue is `SAMPLE-A` then `SAMPLE-B`.

**Import**
- AC-I1: Import `X` (balance 100), set it to `contacted` with note "called", re-import `X` with balance 80. Status is `contacted`, note is "called", balance is 80. History has one `updated` entry.
- AC-I2: Import the same file twice. The second response has `unchanged` equal to the row count and no new history or operation row.
- AC-I3: A resolved account re-imported with a higher balance becomes `open` with its note kept, and history has a `reopened` entry (subject to D3).
- AC-I4: A file with one invalid row among valid rows changes nothing, and the error names the row number.
- AC-I5: Rejected inputs: wrong header, header only, duplicate ID in file, ID of 41 characters, ID with a space, `12.5` in an integer column, age 36501, a missing column in a row. All return 400.
- AC-I6: An account absent from the second file is unchanged and still listed.
- AC-I7: A file with a BOM and CRLF endings imports successfully.
- AC-I8: Restarting the server retains all accounts, statuses, notes and history.

**Bulk update**
- AC-B1: Select three queue accounts, set `contacted` with note "left voicemail". All three show it, and history has three `follow_up` entries sharing one `operation_id`.
- AC-B2: A request containing one unknown ID returns an error naming it, and none of the other accounts change and no history is written.
- AC-B3: Status `paid` returns 400 and changes nothing.
- AC-B4: A note of 2000 characters is accepted. A note of 2001 characters returns 400. Non-ASCII text counts by character.
- AC-B5: The same ID listed twice produces one update and one history entry.
- AC-B6: Applying the same status and note again returns `updated: 0`, with no new history and no new operation.
- AC-B7: With a status-only change and an empty note under "Keep existing notes", existing notes are preserved.
- AC-B8: An empty `account_ids` list, a non-list value or a non-string element returns 400.
- AC-B9: Simulated failure mid-way (e.g. a forced error on the second account in a test) leaves no partial change.
- AC-B10: In the UI, clicking Save with nothing selected shows an error, and no network request is made.

**History**
- AC-H1: The detail view for an account shows its entries newest first, each with a timestamp, operation type and diff, plus its current values.
- AC-H2: `/api/operations` lists the import and the bulk update from the scenarios above with correct counts. The detail of an operation lists exactly the affected accounts.
- AC-H3: Note text such as `<img src=x onerror=alert(1)>` is displayed as literal text and does not execute.
- AC-H4: There is no endpoint that modifies or deletes history. PUT and DELETE return 404 or 405.
- AC-H5: Opening a database created by the starter works. Old history rows, if any, display without error.

**Export**
- AC-E1: The export contains only queue accounts, in queue order, with the header `account_id,balance_cents,age_days,status,note`.
- AC-E2: A note of `a,"b"` and a note with a line break are parsed back to the original by a standard CSV reader.
- AC-E3: A note `=HYPERLINK("http://x")` is exported with a leading `'`.
- AC-E4: An empty queue gives a header-only file with status 200.
- AC-E5: The response has `text/csv`, the attachment disposition and the file name `follow-ups.csv`.
- AC-E6: After a bulk update to `resolved`, a new export no longer includes those accounts.

**Compatibility and non-functional**
- AC-N1: All previously working actions (upload, list, detail, selection, save, download link) still work in the browser with no console errors.
- AC-N2: A queue and export of 10,000 accounts respond in under 2 seconds locally, and a 10,000-row import completes in under 5 seconds.
- AC-N3: Two simultaneous bulk updates on overlapping accounts both succeed. The final state matches one of the two sequential orders, and history shows both.
- AC-N4: Server errors return JSON `{"error": ...}` and never a stack trace.

## 8. Assumptions

- A1: Single trusted team on a local network. There is no login, so history records no user identity.
- A2: Timestamps are UTC, generated by the server.
- A3: Account IDs are case-sensitive, as in the starter.
- A4: Import leniency (BOM, CRLF, blank lines) is helpful and harmless. Trimming whitespace is not allowed.
- A5: A file is a partial or complete snapshot, never an instruction to delete.
- A6: Any status can move to any other status.
- A7: A bulk update has at most 1,000 accounts. This is a safety limit, well above what a screen shows.
- A8: Excel compatibility via a BOM is not required.
- A9: Formula escaping applies to text columns. Numeric columns are written as numbers.
- A10: Balances are in a single currency, with no currency column.
- A11: `age_days` is supplied by the import file and is not recomputed by the application as time passes. It reflects the age at the last import.
- A12: The audit table in the starter has no data worth preserving beyond keeping existing rows.

## 9. Unresolved decisions (need an owner)

- D1: Should `disputed` accounts stay in the queue and export? Proposed yes. The business may want them in a separate list.
- D2: Queue tie-break after age. Proposed balance descending. Alternatives are ID only or balance ascending.
- D3: Exactly when does a re-import reopen a `resolved` account? Options: (a) never, (b) balance increases, (c) balance goes from non-positive to positive, (d) always (starter's behaviour, which destroys notes). Proposed (b).
- D4: Should bulk notes support append, with a timestamped line, in addition to replace? Proposed: replace or keep for now.
- D5: Whether a full "Export all accounts" is also wanted, and whether the queue export should include a current-date column or the last-operation time.
- D6: Whether the operation history must have a UI panel, or an API is enough for this release.
- D7: Formula-escaping changes exported note text. Confirm that is acceptable to downstream users, or choose another mitigation.
- D8: Use of 413 and 409 status codes, as against the starter's blanket 400.
- D9: Whether a minimum balance threshold or minimum age should apply to the queue (e.g. ignore balances under a small amount).
- D10: Retention. Is history kept forever, or pruned after a period?
- D11: How to handle accounts missing from a later import over time. Do stale accounts need flagging?
- D12: Whether the note on a `resolved` or `reopened` account should be cleared at some point.
- D13: Whether the import should accept an optional `status` or `note` column in future. This spec keeps the three-column header.
- D14: Identity. Whether a user name should be captured once authentication exists.
