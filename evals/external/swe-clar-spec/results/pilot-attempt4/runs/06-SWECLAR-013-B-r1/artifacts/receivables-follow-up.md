# Receivables Desk: follow-up workflow specification

Base: existing `server.py` (stdlib HTTP + SQLite) and `index.html`. Preserve CSV upload (`#file`, `Import CSV`), all-accounts list, detail view, persistent storage, and browser controls (`#all`, `#queue`, `#status`, `#note`, `Select <account_id>` checkboxes, `Save follow-up`, `Export queue` link). Start: `python server.py --host 127.0.0.1 --port 0 --db <path>` prints `{"port": N}`.

## 1. Follow-up queue
- Account is in the queue iff `age_days > 60` AND `balance_cents > 0` AND `status != 'resolved'`. (60 days is out; `disputed` stays in.)
- Order: `age_days` DESC, then `account_id` ASC. No balance tie-breaker. No cap.
- Recomputed from current records after every import and follow-up update.
- `GET /api/queue` -> `{"accounts":[{"account_id","balance_cents","age_days","status","note"}]}`.
- Browser queue view (`#queue`) shows exactly this list.

## 2. Import (`POST /api/import`, body = CSV text)
- UTF-8; exact header `account_id,balance_cents,age_days`; at least one data row.
- `account_id` matches `[A-Za-z0-9_-]{1,40}`, no duplicates in file. `balance_cents` integer in [-10^12, 10^12]; `age_days` integer in [0, 36500].
- Any violation (empty file, wrong columns, bad/duplicate ID, bad number, bad encoding, malformed row) -> HTTP 400 `{"error": string}`, nothing changed (validate everything first; atomic).
- New accounts: `status='open'`, `note=''`. Existing accounts: update ONLY balance and age; status and note are preserved with no exception (including `resolved` accounts receiving a new positive balance; they stay resolved and out of the queue). Accounts absent from the file are untouched.
- No history entries are created by imports; existing history is kept. Re-importing an identical file has no further effect.
- Success: `{"imported": N}` where N = rows in file (new + existing).
- **Change from starter:** the starter resets status/note on conflict; remove that.

## 3. Bulk follow-up (`POST /api/follow-ups`)
JSON `{"account_ids":[string], "status":string, "note":string}`.
- `status` in `open|contacted|disputed|resolved`; any transition allowed (including reopen).
- `note` required string; trimmed before storing; max 2000 chars after trimming; non-empty after trimming for any status other than `open`; for `open` empty is allowed and clears the note. Submitted note replaces the old one (not appended).
- 400 `{"error": string}` with no change to accounts or history for: empty/non-list selection, non-string IDs, duplicate IDs, unknown IDs (400, not 404), invalid status, missing/non-string/invalid note, non-object JSON, malformed JSON. No list-size cap.
- Valid batch is applied in one transaction. Response `{"updated": N}`, N = accounts whose status or trimmed note actually changed. A fully unchanged submission returns `{"updated":0}` and writes no history. Concurrent retries must not duplicate an unchanged event (read-compare-write inside a single `BEGIN IMMEDIATE` transaction).
- Each changed account gets exactly one history row.
- UI: works from both All accounts and Queue views using the existing controls; after saving, refresh the current view (selection cleared) and show server errors in `#message`. Malformed JSON must also give a 400 JSON error (the starter's `json.loads` error is a ValueError subclass, so it already does).

## 4. History / detail
- `GET /api/accounts/{account_id}` -> `{"account":{...}, "history":[{"sequence":int,"account_id","before_status","after_status","before_note","after_note"}]}` ordered by increasing `sequence`; unknown account -> 404 `{"error":"Unknown account"}`.
- History is persistent (SQLite `audit` table, already present) and shown in the browser detail view.

## 5. Export (`GET /api/export`, `Export queue` link)
- Exports ONLY the current queue (section 1 rules), same order. Header exactly `account_id,balance_cents,age_days,status,note`, emitted even with zero rows.
- Integers as plain integers. Standard CSV quoting (commas, quotes doubled, Unicode, multiline notes preserved). `\r\n` line endings acceptable.
- **Formula safety:** if the stored (trimmed) note begins with `=`, `+`, `-` or `@`, the exported note cell gets a single leading apostrophe (`'`). Only the export cell changes; the stored note and the account ID are never altered.
- UTF-8 without BOM; `Content-Type: text/csv; charset=utf-8`; `Content-Disposition: attachment; filename="follow-ups.csv"`.

## Acceptance criteria (summary)
1. Queue boundaries: age 60 excluded, 61 included; balance 0/negative excluded; resolved excluded; disputed included; ordering/tie-break as above; changes after import/update reflected.
2. Re-import preserves status/note, updates balance/age, leaves absent accounts; invalid file leaves DB unchanged; idempotent.
3. Follow-up validation matrix above; atomic rejection; `updated` counts only real changes; history rows only for changes.
4. Export equals queue, with header-only when empty, formula apostrophe, correct quoting and headers.
5. Data survives server restart (same `--db`). Browser flows work for import, both views, selection, save, detail history, export link.

## Assumptions
- A note of whitespace-only on `open` stores `''`. Stored notes (post-trim) beginning with a formula character get the apostrophe only in the export.
- Invalid UTF-8 or a BOM-less/BOM header: a leading UTF-8 BOM in the upload is not specified; treated as invalid header unless trivial to strip (open).
- CSV import with blank trailing lines/CRLF is accepted as standard `csv` parsing allows.
- `status` filter or pagination on `/api/accounts` is not required.

## Unresolved
- BOM handling on import; handling of header whitespace/case (assume exact match required).
