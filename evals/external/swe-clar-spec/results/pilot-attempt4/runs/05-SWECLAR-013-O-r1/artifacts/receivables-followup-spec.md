# Receivables Desk: Follow-up Workflow Specification

Status: draft for review. Baseline: the starter in `/workspace` (`server.py`, `index.html`, `sample.csv`).
Requirement IDs (RU-001 to RU-005) refer to the job description.

## 1. Purpose and scope

The team imports account balances, tracks follow-ups on overdue accounts, and exports the outstanding work.

In scope:
- CSV import
- Account list and detail views
- Follow-up queue
- Bulk status and note updates
- Per-account history
- Queue CSV export
- Persistence across restarts
- Both the HTTP API and the browser UI

Out of scope: authentication, multi-user identity, customer data, external deployment, editing or deleting accounts other than by import, and pagination.

## 2. Gaps in the starter

The starter is a working skeleton. Its behavior differs from the requirements in these ways:

| Area | Starter behavior | Required behavior |
|---|---|---|
| Import | Resets `status` and `note` on re-import. | Preserve status, note and history (RU-002). |
| Import | Validation is mostly present. Details such as the `-?\d+` pattern, `\Z` anchoring and BOM handling need to be pinned down. | See 5.1. |
| Queue | Filters only on `balance_cents > 0`. | Also require age > 60 and status ≠ resolved (RU-003). |
| Follow-up | No validation, no trimming, no audit. It counts unknown IDs as updated and applies changes one by one. | Validate everything, update atomically, write an audit record per changed account (RU-004). |
| Export | Exports all accounts. It does no formula neutralization and has no queue filter. | Export the queue only, with neutralization (RU-005). |
| History | Table exists but nothing writes to it. | Write on change only. |
| Detail | Built by scanning all accounts. | Look up directly. Behavior is unchanged. |
| UI | After a save the note box and status are not reset, and no queue count is shown. | See section 8. |

## 3. Data model

**Account**

| Field | Type | Notes |
|---|---|---|
| `account_id` | string | Primary key. Matches `[A-Za-z0-9_-]{1,40}`. Case-sensitive. |
| `balance_cents` | integer | Magnitude ≤ 10^12. A negative value (credit) is allowed. |
| `age_days` | integer | 0 to 36500 inclusive. |
| `status` | enum | `open`, `contacted`, `disputed`, `resolved`. Default `open`. |
| `note` | string | Trimmed, at most 2000 characters. Default `""`. |

**History record** (the `audit` table; `sequence` is the global ordering)
- `sequence`
- `account_id`
- `before_status`
- `after_status`
- `before_note`
- `after_note`

All persistent data lives in the SQLite file given by `--db`. Restarting the server loses nothing.

## 4. API contract

All JSON responses use `application/json; charset=utf-8`. An error response has the form `{"error": "<message>"}`.

| Method and path | Behavior |
|---|---|
| `GET /` | Serves the UI. |
| `GET /health` | `{"service":"receivables"}`. |
| `POST /api/import` | Body is raw CSV text. Returns `200 {"imported": N}` or `400`. |
| `GET /api/accounts` | `{"accounts":[...]}`, ordered by `account_id`. |
| `GET /api/accounts/<id>` | `{"account":{...},"history":[...]}`. History is in ascending `sequence`. An unknown ID returns `404`. |
| `GET /api/queue` | `{"accounts":[...]}`, eligible accounts only, in queue order. |
| `POST /api/follow-ups` | Body is `{"account_ids":[...],"status":"...","note":"..."}`. Returns `200 {"updated": N}` or `400`. |
| `GET /api/export` | The queue as CSV. `Content-Type: text/csv; charset=utf-8`. |
| any other path | `404`. |

The starter's `/api/export` is a plain GET. The UI "Export queue" link must keep working as a real download.

## 5. Functional requirements and business rules

### 5.1 Import (RU-001, RU-002)

1. The upload is validated in full before any write. Any failure returns `400` and changes nothing.
2. Reject the following:
   - An empty file, or a header with no data rows.
   - A header that is not exactly `account_id,balance_cents,age_days`, in that order.
   - A row with the wrong number of fields.
   - An `account_id` that fails the pattern.
   - An integer field that is not a plain base-10 integer, such as `1.5`, `1e3`, a blank value, or a value with spaces.
   - A balance with magnitude above 10^12.
   - An age outside 0..36500.
   - A repeated `account_id` within the upload.
3. A new account is created with status `open` and note `""`.
4. For an existing account, only `balance_cents` and `age_days` change. Status, note and history are preserved.
5. Accounts absent from the upload are kept unchanged.
6. Re-importing an identical file is idempotent. The final state is the same and no history is written.
7. Imports never write history records, even though they can change which accounts are in the queue.
8. The write is a single transaction. A concurrent follow-up sees the data either before or after the import, never a mix.

### 5.2 Eligibility and queue (RU-003)

An account is in the queue if and only if all three hold:
- `age_days > 60` (strictly; 60 is not eligible)
- `balance_cents > 0` (zero and negative are excluded)
- `status != 'resolved'`

Order by `age_days` descending, then `account_id` ascending. Ordering is by byte or code-point comparison, which is the same as SQLite `BINARY`. The queue is never silently truncated.

The queue is computed at read time from current data, so it is automatically recomputed after imports and updates. The threshold 60 and the tie-break are synthetic business decisions and should be named constants.

### 5.3 Follow-up updates (RU-004)

Request validation, in this order. Any failure returns `400` with no change to any account or history.
1. The body is a JSON object.
2. `account_ids` is a non-empty list of strings. There are no duplicates (exact match). Every ID exists.
3. `status` is a string and one of the four allowed values.
4. `note` is present and is a string. Missing, null, number, boolean, array and object are all invalid, including when the status is `open`.
5. The note is trimmed (Unicode whitespace per Python `str.strip()`). The trimmed note has at most 2000 characters, counted as Unicode code points.
6. If the status is not `open`, the trimmed note must be non-empty.

Application rules:
- Any transition is allowed, including reopening a resolved account.
- The trimmed note **replaces** the current note. It is not appended. For `open` with `""`, the note is cleared.
- The whole batch applies in one transaction. Either every selected account is processed or none is.
- Inside that transaction, read the current state under a write lock (`BEGIN IMMEDIATE`) and compare it with the target. This ensures concurrent identical submissions cannot record the same change twice.
- For each account whose status **or** trimmed note differs from the target, update the account and append one history record with the before and after status and note.
- An account whose state already matches the target is skipped: no write and no history.
- `updated` is the number of accounts that actually changed. It is not the number of IDs submitted. An unchanged submission returns `{"updated":0}`.
- A follow-up request can be made for any existing account, whether or not it is currently in the queue.

### 5.4 History

- Each record is created only by a real change from a follow-up update.
- Records are never edited or deleted.
- Records are returned oldest first.
- The detail view shows them with before and after status and note.
- History survives restart and re-import.

### 5.5 Queue export (RU-005)

- Output is UTF-8 CSV with header `account_id,balance_cents,age_days,status,note`.
- Rows are the current queue, in queue order. Nothing is added or dropped.
- Integers are written as plain decimal cents and days.
- Standard CSV quoting (RFC 4180, via the `csv` module):
  - Fields with commas, double quotes or line breaks are quoted.
  - Quotes inside a field are doubled.
  - Non-ASCII characters are written as UTF-8 and not escaped.
  - Multiline notes stay within one quoted cell.
- Formula neutralization: if the trimmed note starts with `=`, `+`, `-` or `@`, the exported cell is prefixed with a single `'`. The stored note and API output are unchanged. Only `note` is neutralized, because other columns are controlled values. `account_id` may begin with `-` (the pattern allows it), which is an open question (see section 10).
- An empty queue exports the header line alone.
- The response is sent as a download, for example `Content-Disposition: attachment; filename="follow-ups.csv"`. The UI link also keeps its `download` attribute.

### 5.6 Persistence and errors (RU-001)

- Data and history survive server restart, using the same `--db` path.
- An unknown account ID on the detail endpoint returns `404`.
- Malformed JSON, invalid UTF-8, a bad Content-Length or an oversized body (over 2,000,000 bytes) returns `400`. It never returns `500`.
- Account IDs in URLs are percent-decoded.

## 6. Acceptance criteria

Each item can be checked over HTTP, and again through the browser where noted.

**Basics (RU-001)**
- AC-1: Importing `sample.csv` creates two accounts. `GET /api/accounts` lists `SAMPLE-A` then `SAMPLE-B`, both `open` with an empty note.
- AC-2: `GET /api/accounts/NOPE` returns 404.
- AC-3: After a restart on the same database file, accounts, notes and history are identical.
- AC-4: In a real browser: choose a file and click Import. Click All accounts and the rows appear in ID order. Click an ID and its detail and history appear. Tick checkboxes, choose a status, type a note and click Save. The list, queue and detail refresh. Click Export queue and a file downloads.

**Import (RU-002)**
- AC-5: Each of these gives 400 and leaves the database unchanged: empty body, header only, wrong or reordered columns, `bad id!`, a 41-character ID, `12.5`, `abc`, blank value, balance `10^12+1`, age `-1`, age `36501`, a duplicate ID, a row with an extra field. A file that mixes one bad row with good rows is rejected in full.
- AC-6: After a follow-up marks `SAMPLE-A` contacted with a note, re-importing with a new balance and age updates those two values. Status, note and history are unchanged.
- AC-7: Accounts missing from the second upload are still present and unchanged.
- AC-8: Importing the same file twice gives the same state, with no new history.
- AC-9: No import, new or repeated, adds a history record.

**Queue (RU-003)**
- AC-10: Boundary cases for age: 60 is out, 61 is in. For balance: 0 and negative are out, 1 is in. Resolved is out. Open, contacted and disputed are in.
- AC-11: Ordering is age descending, then ID ascending. For example (70, B), (70, A) and (90, C) appear as C, A, B.
- AC-12: Resolving an account removes it from the queue. Reopening returns it. A re-import that raises age past 60 adds it. A re-import that lowers balance to 0 removes it.
- AC-13: With 1,000 eligible accounts, all 1,000 are returned.

**Follow-ups (RU-004)**
- AC-14: Each is rejected with 400 and no state or history change: empty list, `account_ids` not a list, a non-string ID, a duplicate ID, an unknown ID in a batch with valid IDs, status `closed`, status not a string, status `contacted` with a blank or whitespace-only note, a 2001-character note, and a note that is missing, null, `5`, `true`, `[]` or `{}`, including when the status is `open`.
- AC-15: A note of exactly 2000 characters after trimming is accepted. 2000 plus surrounding whitespace is accepted and stored trimmed.
- AC-16: A valid batch over three accounts updates all three and returns `updated: 3`. There is one history record per account with the correct before and after values.
- AC-17: The same request repeated returns `updated: 0` with no new history. Changing only the note, or only the status, counts as a change.
- AC-18: A batch of three where one account already matches returns `updated: 2` with two history records.
- AC-19: Setting a new note replaces the old one. `open` with `""` clears it, and a history record is written if the note was non-empty before.
- AC-20: Every one of the 12 transitions between different statuses works, including `resolved` to `open`.
- AC-21: Twenty concurrent identical requests produce exactly one history record per changed account in total. The sum of the `updated` values is the number of accounts that really changed.
- AC-22: A forced failure part-way through a batch, for example a database error injected for the last account, leaves no partial change.

**Export (RU-005)**
- AC-23: The output equals the `/api/queue` content, in the same order, with the header `account_id,balance_cents,age_days,status,note`.
- AC-24: An empty queue gives only the header.
- AC-25: Notes with a comma, a double quote, `é`/`漢字`/emoji, and a newline round-trip through a CSV parser to the exact stored text.
- AC-26: Notes `=1+1`, `+1`, `-1`, `@x` export as `'=1+1` and so on. A note of `  =1` (whitespace first) is stored as `=1` and exports as `'=1`. The API still returns the unprefixed note. A note `a=b` is not changed.
- AC-27: The response has a CSV content type with charset utf-8, decodes as UTF-8, and is delivered as a download.

## 7. Non-functional requirements

- Standard library only, matching the starter. Single `server.py` and `index.html`.
- Use parameterized SQL.
- Set SQLite to wait on locks and use WAL, so concurrent requests serialize.
- Responses to imports and updates are fast for tens of thousands of accounts.
- The UI sets text using `textContent`, never `innerHTML`, so notes and IDs cannot inject HTML.

## 8. UI requirements

The existing controls and element IDs stay: `file`, `import`, `all`, `queue`, `status`, `note`, `save`, `message`, `rows`, `detail`, and the "Export queue" link.

- After Save, show success or the server error in `#message`, refresh the table and clear the selection.
- Show how many accounts were updated, so "updated 0" is visible.
- The detail panel shows status, current note and each history record with before and after status and note.
- After a failed request the selection and note text are kept so the user can correct and retry.
- The export link downloads the current queue regardless of which view is active.
- Disable Save while a request is in flight to prevent double submissions.

## 9. Assumptions

1. The balance is a signed integer in cents. Negative values are accepted on import because the starter does, but they never enter the queue.
2. "Aged more than 60 days" uses `age_days` as imported. It is not advanced by the clock.
3. Account IDs are case-sensitive: `a1` and `A1` are different accounts.
4. The 2000-character limit counts Unicode code points after trimming.
5. "Trim" is `str.strip()` on Unicode whitespace.
6. The CSV is UTF-8. The `csv` module handles quoted fields, `\r\n` and `\n`.
7. History is retained forever. There is no purge.
8. A single-user, trusted network deployment. No authentication.
9. Imports keep a `resolved` account resolved, even when a new balance makes it positive again.
10. A follow-up on an account not in the queue is allowed.

## 10. Unresolved decisions

1. **UTF-8 BOM** on the import header. Accept (strip it) or reject? The recommendation is to strip it, because spreadsheet tools add it.
2. **Whitespace around CSV numbers** or leading zeros and `+5`, `-0`. The starter rejects spaces and `+`. It accepts `007` and `-0`. Should these stay accepted?
3. **Blank lines** in the CSV: skip or treat as malformed rows?
4. **Formula neutralization of `account_id`**. IDs such as `-abc` are valid and could be read as formulas. The requirement covers only notes. Should `account_id` also be prefixed? If so it would no longer round-trip exactly.
5. **Notes beginning with a tab or carriage return**, which some spreadsheet guidance also flags. They are out of scope unless confirmed.
6. **Notes with control characters** or NUL. Allow or reject?
7. **Case or Unicode normalization** of IDs and statuses. Statuses are currently exact lowercase only. Is `"Open"` an error? The recommendation is yes.
8. **Detail endpoint for IDs** that fail the ID pattern. The recommendation is 404.
9. **History API ordering** and extra fields such as a timestamp. Timestamps are not required. Adding one would help audit, but it makes output non-deterministic for tests.
10. **Whether a resolved account** whose balance is re-imported should reopen. It is currently kept resolved (assumption 9).
11. **Queue limits**. Confirm that no pagination is wanted, even for very large queues.
12. **The 60-day threshold** and tie-break are synthetic. Confirm they should be fixed constants and not settings.
13. **Whether the export** filename and `Content-Disposition` header are tested exactly.
14. **Maximum batch size** for follow-ups. There is none beyond the 2 MB body limit.
