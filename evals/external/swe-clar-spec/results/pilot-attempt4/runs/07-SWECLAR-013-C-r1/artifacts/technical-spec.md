# Technical spec — Receivables follow-up workflow

**Test port** — none

Contract for `server.py` (single process, `ThreadingHTTPServer`, SQLite file via `--db`) and `index.html`. Parent rules are cited as `R<k>`/`S<k>` once `spec.md` lands; until then each clause cites `AC-<j>` (acceptance-criteria checkboxes numbered 1-29 in document order, mapping in the supplement) and `Q<j>` (intake record). Provenance: `(from Q<j>)` counterpart ruling, `(assumed)` unconfirmed decision, `(from AC-<j>)` carried from the request.

## 1. Guarantees

- **G1 · Import never touches follow-up state** (AC-5, AC-6, AC-7) (from Q1) — `POST /api/import` writes only `balance_cents` and `age_days` of rows named in the file; `status`, `note` and every `audit` row are byte-preserved; accounts absent from the file are untouched; no `audit` row is ever written by import.
  *Current code violates this: re-import sets `status='open', note=''` (measured, 2026-12-28, 3 accounts, scratch db, one status change then re-import: status BOGUS -> open).*
- **G2 · Import is all-or-nothing** (AC-9, AC-10) (from Q1) — every row is validated before the first write; any invalid row yields HTTP 400 and zero database change, including the case where earlier rows were valid.
- **G3 · Identical re-import is a no-op** (AC-8) (from Q1) — importing the same bytes twice leaves `accounts` and `audit` identical to after the first import; `{"imported": n}` still returns n = number of data rows in the file.
- **G4 · Bulk update is atomic** (AC-17, AC-18) (from Q2) — validation of the whole request precedes any write; the account updates and their `audit` inserts commit in one transaction or not at all; every 400 leaves state unchanged.
- **G5 · Every real change is recorded exactly once** (AC-22, AC-19) (from Q1, Q2) — for each selected account whose status or trimmed note differs from stored values, exactly one `audit` row is written, in the same transaction as the update; an account whose status and trimmed note are both unchanged gets no update and no row.
  *Current code writes no history from `follow_up` (measured, 2026-12-28, one follow-up call, scratch db: detail `history` was `[]`).*
- **G6 · `updated` counts real changes** (AC-19) (from Q2) — `updated` = number of accounts for which G5 wrote a row; an all-unchanged valid batch returns `{"updated": 0}` with HTTP 200.
- **G7 · Queue membership is exactly the rule** (AC-11, AC-12) (from Q1, Q3) — an account is in the queue iff `age_days > 60` AND `balance_cents > 0` AND `status != 'resolved'`; no `LIMIT`, no pagination, no cap.
  *Current code filters only `balance_cents > 0` (measured, 2026-12-28, accounts at ages 70/90/80 with balances 100/0/-5 plus a status change: balance-0 and negative rows excluded, no age or status filter exists in `queue()`).*
- **G8 · Ordering is total and deterministic** (AC-2, AC-13, AC-21, AC-26) (from Q1) — all-accounts: `account_id` ascending; queue and export: `age_days` descending then `account_id` ascending; history: `sequence` ascending. `account_id` comparison is SQLite binary (byte) order, i.e. case-sensitive, `Z` before `a`.
- **G9 · Export is the queue, neutralized** (AC-26, AC-28) (from Q1) — `GET /api/export` emits exactly the G7 set in G8 order; for the `note` column only, if the trimmed note begins with `=`, `+`, `-` or `@`, one `'` is prepended to the cell; the stored note is never modified. No other column is neutralized: an `account_id` such as `-A` (allowed by the ID pattern) is exported unchanged (from Q8). An empty queue exports the header line only.
  *Current code exports all accounts with no neutralization (measured, 2026-12-28, 3 accounts incl. balance 0 and -5: all three exported).*
- **G10 · State survives restart** (AC-24) — accounts, statuses, notes and `audit` rows live in the SQLite file given by `--db`; a new process on the same file serves identical `/api/accounts`, `/api/queue`, detail and export responses.
- **G11 · Detail is complete and 404s cleanly** (AC-20, AC-23) (from Q2) — `GET /api/accounts/{id}` returns the account and its entire history regardless of queue membership; unknown id returns 404 `{"error": string}`.
- **G12 · Existing surfaces preserved** (AC-1, AC-2, AC-3, AC-4) — route set, import header, ID pattern `[A-Za-z0-9_-]{1,40}`, limits (`|balance| <= 10**12`, `0 <= age <= 36500`), and every existing `index.html` element id, `aria-label`, label text and button text are unchanged; new controls are additions.

## 2. API clauses

- **C1 · `POST /api/import`** (AC-3, AC-4, AC-10) — body is CSV text (UTF-8); header must be exactly `account_id,balance_cents,age_days`; success `200 {"imported": n}`; failure `400 {"error": string}` for: empty file or header only, wrong/extra/missing columns, malformed ID, duplicate ID within the file, a row with too few or too many fields, non-integer or out-of-range numbers, invalid UTF-8, body size outside 1..2,000,000 bytes. Validation behavior as in current code is retained (measured, 2026-12-28, 12 probe uploads: BOM-prefixed header, `+1` integer, short row, long row, header-only, duplicate ID all 400; CRLF line endings accepted). A new account is inserted with status `open`, note `""` (from Q4). An existing account has `balance_cents`, `age_days` updated only (G1).
- **C2 · `GET /api/queue`** (AC-11..13) — `200 {"accounts": [account...]}` per G7/G8; each account object has keys `account_id, balance_cents, age_days, status, note`.
- **C3 · `GET /api/accounts`** (AC-2, AC-23) — `200 {"accounts": [...]}` all accounts, `account_id` ascending, including resolved and nonpositive-balance accounts (from Q2, Q4).
- **C4 · `GET /api/accounts/{account_id}`** (AC-20, AC-21) — `200 {"account": {account_id, balance_cents, age_days, status, note}, "history": [{sequence, account_id, before_status, after_status, before_note, after_note}...]}`, history in `sequence` ascending; id is URL-decoded; unknown or empty id is 404 `{"error": string}` (measured, 2026-12-28, probes `/api/accounts/NOPE` and `/api/accounts/`: both 404). Lookup is a keyed query, not a scan of all accounts.
- **C5 · `POST /api/follow-ups`** (AC-14..19) (from Q2) — body JSON object `{"account_ids": [string], "status": string, "note": string}`; success `200 {"updated": integer}`; all failures `400 {"error": string}` with no change. Validation, all required before any write:
  - body is a JSON object; `account_ids` is a nonempty list of strings; no duplicates (exact string equality); every id exists (unknown -> 400, not 404);
  - `status` is a string exactly equal (case-sensitive) to one of `open`, `contacted`, `disputed`, `resolved`;
  - `note` key is present and a string (a missing `note` is 400, also for `open`); stored value is `note.strip()`; length after trimming is at most 2000 characters (Unicode code points); for `contacted`, `disputed`, `resolved` the trimmed note must be nonempty; for `open` it may be empty.
  Any transition among the four statuses is allowed. Current code accepts any status and silently ignores unknown IDs (measured, 2026-12-28, status `BOGUS` with unknown id `ZZ`: `{"updated": 1}`, state changed).
- **C6 · `GET /api/export`** (AC-25..28) — `200`, `Content-Type: text/csv; charset=utf-8`, UTF-8 without BOM, header exactly `account_id,balance_cents,age_days,status,note`, rows per G9 (`account_id` cell never gets an apostrophe, from Q8), written with Python `csv.writer` default dialect (RFC 4180 quoting of commas, quotes, CR/LF in fields; `\r\n` row terminator). A `Content-Disposition: attachment; filename="follow-ups.csv"` header is added (additive; the existing link already has `download`).
- **C7 · Error shape** (AC-10, AC-17) — every non-2xx JSON response is `{"error": string}`; unknown routes stay 404 (measured, 2026-12-28, POST `/api/other` -> 404 `{"error":"Not found"}`).
- **C8 · Browser additions** (AC-29) — alongside existing controls: the queue view's row checkboxes, `#status`, `#note`, `#save`, and the export link already exist (measured, 2026-12-28, `index.html` read in full); additions are: detail view renders each history record oldest first (`sequence` ascending, as returned by C4) with its before/after status and note, and shows "No history yet" when `history` is empty (from Q7, R32), the save action must surface the server `error` text in `#message` (existing `run()` does), and after a successful save must show the `updated` count in `#message` (e.g. "3 accounts updated") or "No changes" when it is 0 (from Q6, R31), and `#note` keeps `maxlength=2000`. No existing id, label or button text changes.

## 3. Schema and persistence

- **C9 · Tables** — `accounts(account_id TEXT PRIMARY KEY, balance_cents INTEGER NOT NULL, age_days INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', note TEXT NOT NULL DEFAULT '')` and `audit(sequence INTEGER PRIMARY KEY AUTOINCREMENT, account_id, before_status, after_status, before_note, after_note — all TEXT NOT NULL)`; both already created by `Store.__init__` (measured, 2026-12-28, `server.py` read in full; `audit` exists but is never written). No schema change; no migration. `sequence` is globally monotonic and never reused (AUTOINCREMENT).
- **C10 · Transactions** (G2, G4, G5) — import and follow-up each run in one `BEGIN IMMEDIATE` transaction on one connection; any exception rolls back (the `with connect()` context commits on success and rolls back on exception). Concurrent writers serialize on the SQLite write lock (existing 10 s timeout); a lock timeout surfaces as a 5xx and must leave no partial change.
- **C11 · Import write set** (G1, G3) — `INSERT ... ON CONFLICT(account_id) DO UPDATE SET balance_cents=excluded.balance_cents, age_days=excluded.age_days` with no `status`/`note` assignment, and no `audit` insert.
- **C12 · Pre-existing rows** — rows already in a deployed database are not rewritten at startup. Legacy `status` values outside the four allowed (the starter accepted any string) are displayed as stored and can be corrected through C5; they follow G7 literally (only `resolved` is excluded). Pending Q9.

## 4. Non-goals

- **C13 · Out of scope** — authentication, pagination, status-transition restrictions, editing balance/age outside import, deleting accounts, HEAD/PUT/DELETE methods (HEAD currently 501, measured 2026-12-28).

## 5. Test port and observability

There is no separate port: the contract is the HTTP API above. Given-state is established only through public endpoints (control points):

| Control point | Seeds / observes |
|---|---|
| `POST /api/import` (C1) | any account with chosen id, balance, age; nonpositive balances; boundary ages 60/61; large queues (no cap) |
| `POST /api/follow-ups` (C5) | any status/note on existing accounts; notes with leading `=+-@`, whitespace, commas, quotes, newlines, 2000/2001 chars |
| `GET /api/accounts`, `/api/queue`, `/api/accounts/{id}`, `/api/export` | all observation |
| process start `server.py --db <file> --port 0` (prints `{"port": n}`) | restart persistence: stop, start again on the same file; fresh state: new file |

Observability walk — scenarios are not final, so this walks the acceptance criteria (AC-<j>) once; the S<k> walk is to be redone when `spec.md` lands.

| AC | Result |
|---|---|
| AC-1, AC-29 browser controls | observable via DOM selectors (`#file`, `#import`, `#all`, `#queue`, `#status`, `#note`, `#save`, `#message`, `#rows`, `#detail`, export link) |
| AC-2 all-accounts order | observable (C3) |
| AC-3, AC-4 header, count, limits | observable (C1) |
| AC-5, AC-6, AC-7, AC-8 re-import | observable via seeding with C1+C5, then detail/accounts/queue |
| AC-9, AC-10 validation, no change | observable (400, then compare accounts and detail before/after) |
| AC-11, AC-12, AC-13 queue | observable via C1 seeding (ages 60/61, balance 0/1, resolved) |
| AC-14..17 bulk request and 400s | observable (C5) |
| AC-18 atomicity for invalid input | observable via a batch with one bad element and state diff |
| AC-18 atomicity under mid-transaction fault (disk/lock failure) | limitation: no public control point injects a storage fault; invalid-input atomicity covers only the validation path |
| AC-19 `updated` count | observable |
| AC-20, AC-21, AC-22 detail and history | observable |
| AC-23 history after leaving queue | observable via resolve, then detail |
| AC-24 persistence | observable via restart control point |
| AC-25..28 export | observable (C6); apostrophe vs stored note via detail |
| Legacy rows with status outside the four (C12) | limitation: no public endpoint can create one, so QA cannot seed it |

Details in the supplement below.

## Supplement

<details><summary>Supplement — AC numbering, current-code survey, design notes</summary>

**AC numbering** (request checklist, document order): 1 browser controls kept; 2 list order; 3 header and `imported`; 4 ID pattern and limits; 5 re-import updates balance/age; 6 absent accounts untouched; 7 no import history; 8 identical re-import no effect; 9 validate whole upload; 10 invalid import cases 400; 11 queue membership; 12 no silent limit; 13 queue order; 14 follow-up body; 15 status set; 16 note rules; 17 400 cases; 18 atomic; 19 `updated` count; 20 detail shape and 404; 21 history order and fields; 22 every change recorded; 23 history after leaving queue; 24 persistence; 25 export header; 26 queue order and empty export; 27 CSV quoting; 28 formula apostrophe; 29 browser controls for bulk update and export.

**Bugs to fix in `server.py`** (all measured 2026-12-28 against a scratch db, `python3 server.py --port 8765 --db /tmp/m/s.sqlite`): (1) import resets status/note (G1); (2) `follow_up` validates neither status, note content, duplicates nor unknown IDs, and writes no history, with a non-atomic per-row loop (G4, G5, C5); (3) `queue()` ignores age and resolved (G7); (4) `export_csv()` uses `accounts()`, no neutralization (G9); (5) detail loads all accounts before lookup (C4, performance only). `/api/accounts/{id}` currently returns 404 for unknown id, so the detail 404 itself is not a defect.

**Design notes.** Compare-then-write in C5: read the stored row inside the `BEGIN IMMEDIATE` transaction so the before-values in `audit` are the values actually replaced. Neutralization happens at export time only; checking the trimmed note makes it robust against notes stored before this feature. Empty-note `open` update on an account with a nonempty note counts as a change (note differs) and writes history. Whitespace trimming uses Python `str.strip()` (all Unicode whitespace).

**Cost.** Queue/export are one indexed-free full scan with SQL `WHERE`/`ORDER BY`; not yet measured at scale; no load target was given. Row count unspecified in the request.

</details>
