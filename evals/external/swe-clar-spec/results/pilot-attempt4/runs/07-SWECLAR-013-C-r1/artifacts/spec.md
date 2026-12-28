# Spec — Receivables follow-up workflow: queue, repeat-safe import, bulk updates, history, export

## Rules

R1 · Existing controls preserved (from AC-1)
*The starter's browser controls (`#file`, `#import`, `#all`, `#queue`, `#status`, `#note`, `#save`, `#rows`, `#detail`, `#message`, the Export link) keep their ids, names and behaviour; additions never rename or remove them.*

R2 · All-accounts order (from AC-2)
*`GET /api/accounts` lists every account, including resolved and nonpositive-balance ones, ordered by `account_id` ascending.*

R3 · Import contract (from AC-3)
*`POST /api/import` takes CSV with the exact header `account_id,balance_cents,age_days` and answers 200 `{"imported": n}`, n = data rows in the file.*

R4 · Import field limits (from AC-4)
*`account_id` matches `[A-Za-z0-9_-]{1,40}`; `balance_cents` and `age_days` are integers; |balance| at most 10^12; age 0..36500 (the starter's documented limits).*

R5 · Re-import keeps work (from Q1)
*An existing account's balance and age are overwritten; its status, note and history are untouched. New accounts start `open` with an empty note (assumed in Q4).*

R6 · Absent accounts untouched (from AC-6)
*Accounts not named in a re-imported file keep every field and their history.*

R7 · Import writes no history (from Q1)
*Imports never create history records, even when balance or age change. The starter's reset to `open`/empty note on re-import is removed.*

R8 · Identical re-import idempotent (from Q1)
*Re-importing a byte-identical file leaves accounts, queue, history and export unchanged; it still returns `{"imported": n}`.*

R9 · Import all-or-nothing (from Q1)
*The whole upload is validated before any write; one bad row means no row is applied.*

R10 · Import rejections (from AC-10)
*Empty file (no data rows), wrong columns, malformed or duplicate IDs, non-integer or out-of-range values give HTTP 400 `{"error": string}` and no change.*

R11 · Queue membership (from Q1) (assumed: strictly > 60, Q3)
*In the queue iff `age_days` > 60 (exactly 60 is out), `balance_cents` > 0 and status not `resolved`.*

R12 · Queue is complete (from AC-12)
*No cap, paging or truncation: every eligible account appears, however many.*

R13 · Queue order (from Q1)
*`age_days` descending, then `account_id` ascending.*

R14 · Bulk request shape (from Q2)
*`POST /api/follow-ups` takes JSON `{"account_ids": [string], "status": string, "note": string}` and answers 200 `{"updated": integer}`; `note` is required even for `open`.*

R15 · Status vocabulary (from Q2)
*Status is exactly `open`, `contacted`, `disputed` or `resolved`, case-sensitive. Any transition is allowed, including reopening `resolved`.*

R16 · Note rules (from Q2)
*Note must be a string; it is trimmed, replaces the old note, and is at most 2000 characters after trimming. Empty after trimming is valid only for `open`.*

R17 · Bulk rejections (from Q2)
*Empty selection, duplicate or unknown IDs, invalid or non-string status, missing/invalid/too-long/empty-where-required note give HTTP 400 `{"error": string}` and change nothing.*

R18 · Bulk atomicity (from Q1, from Q2)
*Every selected account changes or none does; a single invalid ID or value rejects the whole batch.*

R19 · Updated count (from Q2)
*`updated` counts accounts whose status or trimmed note actually changed; an unchanged submission returns 0 and writes no history.*

R20 · Account detail (from Q2)
*`GET /api/accounts/{account_id}` answers `{"account": {...}, "history": [...]}`; an unknown ID answers 404 `{"error": string}`. Nonpositive-balance and resolved accounts remain reachable.*

R21 · History record shape (from Q2)
*Records ascend by `sequence`, each exposing `sequence`, `account_id`, `before_status`, `after_status`, `before_note`, `after_note` (trimmed stored values).*

R22 · Record real changes only (from Q1)
*One record per account per actual status or note change, bulk changes included; unchanged accounts in a batch get none.*

R23 · History outlives queue (assumed)
*Resolving or a nonpositive balance removes an account from queue and export only; it stays in the all-accounts list with its full history.*

R24 · Persistence (from AC-24)
*Accounts, status, notes and history survive a server restart on the same database.*

R25 · Export format (assumed)
*`GET /api/export` returns UTF-8 CSV, header exactly `account_id,balance_cents,age_days,status,note`, then queue accounts in queue order; an empty queue yields the header alone.*

R26 · Export quoting (from Q1)
*Fields are quoted per CSV rules: commas, quotes and newlines in notes round-trip through a standard CSV parser.*

R27 · Formula-injection guard (from Q1)
*A note starting with `=`, `+`, `-` or `@` after trimming gets exactly one leading `'` in its exported cell only; no other column is altered, so an ID such as `-A` exports unchanged (from Q8); the stored note and API output are unchanged.*

R28 · Browser workflow (from AC-29, from Q5)
*The page offers: row checkboxes on queue accounts, a status chooser, a note field, a submit button, and an export download; outcomes (success or the server's error text) appear in `#message`; after a failed save the selected rows, status and note are kept for correction or retry; after a successful save (even `updated` 0) the selection is cleared, status reset to `open`, note emptied; existing control names and selectors unchanged; the history display is R32.*

R29 · Browser state after save (from Q5)
*After a successful bulk update (even `updated` 0) the visible accounts and any open detail view (including its history) refresh; after a rejected bulk update nothing visible changes except the error message.*

R30 · Browser state after import (assumed)
*After a successful import the visible accounts and any open detail view refresh and the result is shown; after a rejected import nothing visible changes except the error message.*

R31 · Save result message (from Q6)
*After a successful bulk save `#message` shows the returned `updated` count, e.g. "3 accounts updated", and "No changes" when it is 0 (still a success, R28 reset applies); on failure it shows the server's error text. Control names and selectors unchanged.*

R32 · Detail history display (from Q7)
*The detail view lists each history record oldest first (increasing `sequence`) with its before and after status and before and after note; with none it shows "No history yet". The starter's after-note-only line is replaced; history stays visible after the account leaves the queue.*

## Scenarios

S1 · Re-import preserves work (R5, R7)
Given `A1` has status `contacted`, note "called" and one history record, when a file with `A1` at a new balance and age is imported, then `A1` shows the new balance and age, status `contacted`, note "called", and still exactly one history record.

S2 · Absent account untouched (R6)
Given `A1` and `A2` exist, when a file containing only `A1` is imported, then `A2` is unchanged.

S3 · Identical re-import (R8)
Given a file was imported, when the same file is imported again, then `{"imported": n}` is returned and all accounts, queue, export and history are unchanged.

S4 · Bad row rejects upload (R9, R10)
Given existing accounts, when a file whose last row has balance `12.5` is imported, then 400 `{"error": ...}` and no account, including earlier valid rows or new IDs, differs.

S5 · Rejected import variants (R4, R10)
When an empty file, a header-only file, a wrong or reordered header, a duplicate ID, an ID of 41 characters or containing a space, age 36501 or -1, or balance beyond 10^12 is imported, then each gives 400 and changes nothing.

S6 · Fresh account defaults (R5)
When `N1` is imported for the first time, then it is `open` with an empty note and no history.

S7 · Queue boundaries (R11)
Given accounts at age 60, 61, balance 0, balance -5, and one `resolved` at age 90, when the queue is read, then only the age-61 positive-balance non-resolved account appears.

S8 · Queue ordering and size (R12, R13)
Given accounts `B` and `A` at age 90 and `C` at age 120, and 1,500 eligible accounts overall, when the queue is read, then `C`, `A`, `B` lead and all 1,500 are returned.

S9 · Queue reacts to changes (R11, R19)
Given `A` is queued, when it is resolved it leaves the queue; when reopened with `open` it returns; when a later import makes its balance 0 it leaves though it stays in the all-accounts list.

S10 · Successful bulk update (R14, R16, R22)
Given `A`, `B` open, when `{"account_ids":["A","B"],"status":"contacted","note":"  called  "}` is posted, then 200 `{"updated":2}`, both show note "called", and each has one history record from `open`/"" to `contacted`/"called".

S11 · Partial change counted (R19, R22)
Given `A` is already `contacted`/"called" and `B` is `open`, when both are submitted as `contacted`/"called", then `updated` is 1 and only `B` gains a record.

S12 · Unchanged submission (R19)
When the same batch is submitted again, then `{"updated":0}` and no new history exists.

S13 · Note-only change (R22)
Given `A` is `contacted`/"called", when submitted `contacted`/"called twice", then `updated` is 1 and a record shows the old and new note with status unchanged.

S14 · Whitespace-only difference (R16, R19)
Given `A` has note "called", when submitted with note " called ", then `updated` is 0.

S15 · Empty note rule (R16)
Given a `contacted` account, when `open` with `""` is posted it succeeds and clears the note; when `resolved`, `disputed` or `contacted` is posted with `""` or `"   "`, then 400 and no change.

S16 · Note length (R16)
When a 2000-character note, or one padded with spaces to over 2000 but 2000 after trimming, is posted it succeeds; a 2001-character trimmed note gives 400.

S17 · Invalid status (R15, R17)
When status `Resolved`, `promised`, `""`, or a non-string is posted, then 400 and no change.

S18 · Invalid note or body (R14, R17)
When `note` is missing, `null`, or a number, `account_ids` is not a list or holds a non-string, or the body is not a JSON object or not JSON, then 400 `{"error": string}` and no change.

S19 · Invalid selection (R17, R18)
When `[]`, `["A","A"]`, or `["A","NOPE"]` is posted, then 400, and `A` is unchanged including its history.

S20 · Reopen resolved (R15)
Given `A` is `resolved`, when `open` with `""` is posted, then `updated` 1, `A` is back in the queue if eligible, and history records the reopening.

S21 · Detail and history order (R20, R21)
Given `A` changed three times, when its detail is read, then `account` holds its fields and `history` has three records with strictly increasing `sequence` and correct before/after values.

S22 · Unknown detail (R20)
When `GET /api/accounts/NOPE` is requested, then 404 `{"error": ...}`.

S23 · History after leaving queue (R23)
Given `A` was resolved with a note, when the all-accounts list and `A`'s detail are read, then `A` is listed and its history is complete; likewise for an account whose balance later became 0 or negative.

S24 · Persistence (R24)
Given imports and bulk updates, when the server restarts on the same database, then accounts, status, notes and history are as before.

S25 · Export content (R25)
Given a queue of `C` then `A` then `B`, when `/api/export` is downloaded, then the first line is `account_id,balance_cents,age_days,status,note`, followed by `C`, `A`, `B` in order, with no resolved, nonpositive or age-60-or-less accounts.

S26 · Empty export (R25)
Given no eligible accounts, when exported, then the body is exactly the header line.

S27 · Quoting (R26)
Given a note `say "hi", ok` plus a newline and a second line, when exported and parsed with a standard CSV reader, then the note round-trips exactly.

S28 · Injection guard (R27)
Given notes `=SUM(A1)`, `+1`, `-2`, `@x` and ` =1` (stored as `=1`), when exported, then each cell begins with a single `'`; the notes from `GET /api/accounts/{id}` have no apostrophe; a note `a=b` or `'=x` gets no added apostrophe; an account with ID `-A` exports with the cell `-A` unchanged (from Q8).

S29 · Browser bulk update (R28, R29, R31)
Given the queue view, when the collector ticks two accounts, chooses `contacted`, types a note and saves, then `#message` shows the count 2, e.g. "2 accounts updated" (from Q6), both rows show `contacted`, and opening either detail shows the new history entry; the ticks are cleared, `#status` is `open` and `#note` is empty (from Q5).

S30 · Browser rejection (R28, R29, R31)
When the collector saves `resolved` with an empty note, then `#message` shows the server's error, the rows are unchanged, and the ticks, `resolved` status and empty note remain so the collector can correct and retry (from Q5).

S31 · Browser import (R1, R30)
When the collector chooses `sample.csv` and clicks `#import`, then the list shows `SAMPLE-A` and `SAMPLE-B`; re-importing after setting `SAMPLE-A` to `contacted` leaves that status and note visible; a bad file shows the error and leaves the list unchanged.

S32 · Browser export and views (R1, R25, R28)
When the collector clicks the Export link, then `follow-ups.csv` downloads with queue content; `#all` shows every account by ID ascending and `#queue` shows the queue in queue order.

S33 · Bulk on non-queue accounts (R14, R15, R23)
Given `Z` has balance 0 and `Y` is `resolved` (neither is queued), when both are submitted as `disputed` with a note, then 200 `{"updated":2}` and both gain history records; the update is not limited to queue accounts.

S34 · Empty history (R20, R21)
Given an account never followed up, when its detail is read, then `history` is `[]`; in the browser the detail view shows the account without error.

S35 · Resolve from queue in browser (R11, R28, R29)
Given the queue view, when the collector ticks `A`, picks `resolved` with a note and saves, then `A` no longer appears in `#queue` but still appears in `#all`, with its history entry.

S36 · Browser no-change save (R28, R29, R31)
Given `A` is `contacted`/"called", when the collector ticks `A`, chooses `contacted`, types "called" and saves, then `#message` shows "No changes" (from Q6), the accounts shown are refreshed, the ticks are cleared, `#status` is `open` and `#note` is empty (from Q5).

S37 · Detail history in browser (R32, R21)
Given `A` went `open`/"" to `contacted`/"called", then to `resolved`/"paid", when the collector opens `A`'s detail, then two history entries appear oldest first, the first showing `open`/"" to `contacted`/"called" and the second `contacted`/"called" to `resolved`/"paid"; after `A` has left `#queue`, opening it from `#all` shows the same entries.

S38 · No history message (R32, R7)
Given an account never followed up, or one only imported or re-imported with new balance and age, when the collector opens its detail, then the account is shown with the message "No history yet".

## Glossary

- Trimmed — leading and trailing whitespace removed (Unicode whitespace, as Python `str.strip`); inner whitespace untouched.
- Actual change — the trimmed submitted note or the submitted status differs from the stored value.
- Eligible account — one meeting R11; the queue and export contain exactly these.

## Open Questions

**[product] · Q5 · Form after save**

After a bulk save in the browser, what happens to the selected rows, status and note?

**Resolved:** keep them when the save fails; when it succeeds (even `updated` 0) clear the selection, reset status to `open`, empty the note, refresh the accounts and show the result, with control names and selectors unchanged. Counterpart, 2026-12-28. *A failed save must not force retyping, and a UI choice leaves the settled business rules alone.* Folded into R28, R29, S29, S30, S36.

**[product] · Q6 · Save result message**

What should `#message` show after a bulk save?

**Resolved:** choose the count message: show the returned `updated` count (e.g. "3 accounts updated"), or "No changes" when it is 0; a zero-change save is still a success, and on failure the server's error text shows with selection, status and note kept. Counterpart, 2026-12-28. *`updated` can legitimately be 0, and a generic "Done" would hide that.* Folded into R31, R28, S29, S30, S36.

**[product] · Q7 · History display**

How should the detail view show history?

**Resolved:** show each record oldest first with its before and after status and note, and "No history yet" when there are none; the starter's after-note-only line is replaced. Counterpart, 2026-12-28. *The after-note alone hides what was replaced, and a clear empty message avoids a blank-looking panel.* Folded into R32, R28, S37, S38, S34; API shape already settled in R20, R21, C4.

**[implementer] · Q8 · Export ID neutralization**

Should `account_id` values that begin with `-` (the ID pattern allows them, for example `-A`) also get the leading apostrophe on export, or only the `note` column as ruled?

**Resolved:** note column only; a valid ID such as `-A` exports unchanged, and the agreed CSV quoting and header stay. Counterpart, 2026-12-28. *The ruling named only the note, and altering IDs would corrupt the key the export carries.* Folded into R27, S28, G9, C6.

**[implementer] · Q9 · Legacy invalid statuses**

How should existing database rows whose status is not one of the four allowed values be handled?

- (a) Leave them as stored. They stay in the queue unless the status is `resolved`, and they can be corrected through the bulk update. ← ✅ recommended
- (b) Migrate them to `open` at startup, which rewrites data and writes history.
- (c) Another handling → say which.

*Data loss is the worst outcome, and the starter accepted any string, so such rows may exist.*

**[implementer] · Q10 · Follow-up on non-queue accounts**

May a bulk update select accounts that are outside the queue, such as those at age 60 or below, with a nonpositive balance, or resolved?

- (a) Yes. Any existing ID is valid, which allows reopening a resolved account. ← ✅ recommended
- (b) No. Only queue accounts are selectable.

*The rulings allow reopening resolved accounts and keep nonpositive accounts with their history, but never say whether they can be selected.*

**[implementer] · Q11 · Note length unit**

Is the 2000-character limit counted in Unicode code points, or in UTF-8 bytes?

- (a) Code points, as Python `len()` counts them. ← ✅ recommended
- (b) UTF-8 bytes.

*The browser `maxlength` counts UTF-16 units, so the server and browser can differ for astral characters.*

Details in the supplement below.

## Supplement

<details><summary>Supplement — starter behaviour to change, scope boundaries, risks</summary>

**Problem and success.** Today a routine re-import wipes follow-up work, the "queue" is any positive balance, bulk updates accept any string and write no history, and export dumps all accounts unquoted-safe. Success: every AC and scenario above passes black-box; a repeated import of the same file is a provable no-op.

**Starter delta (pre-existing reality, for orientation, not requirements).** The starter's `audit` table and `GET /api/accounts/{id}` shape already match R21; `import_csv` resets status/note on conflict; `queue` ignores age and status; `follow_up` has no validation, no atomicity and no history; `export_csv` lists all accounts and does not guard formulas. Detail UI shows only the after-note per history row; R32 replaces it.

**Out of scope.** Authentication, pagination, concurrency tuning beyond atomic writes, deleting accounts, import history, status other than the four, per-user attribution of changes, editing balance/age outside imports.

**Risks.** Atomicity: a bulk update and its history writes must commit together; two concurrent bulk updates on the same account must not produce records whose before values disagree with the stored sequence. Queue completeness at volume (R12) should be checked with thousands of accounts. The 2,000,000-byte request cap in the starter is existing behaviour; an oversize import already returns 400.

**Assumptions.** R30 (browser refresh after import) and the new-account defaults of R5 are confirmed only as assumed. Account IDs in bulk requests match exactly (no trimming or case folding).

</details>
