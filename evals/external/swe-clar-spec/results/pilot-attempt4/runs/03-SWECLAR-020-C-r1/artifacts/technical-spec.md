# Technical spec — Staff confirm scans, and linked parents see them in an in-app inbox

**Test port** — tools/testport.py

Parent rules are cited as `R<k>`, scenarios as `S<k>` (`spec.md`). Terms (pending scan, completed scan, presence, recipient, same intent, completion order, last completed attendance) are used exactly as `spec.md` `## Glossary` defines them. All three endpoints and both tables already exist in the base as stubs; this contract fills them and changes no route, no DDL.

## 1. API contract

C1 · Envelope and pre-checks (R1, R16). Every error is `{ "error": { "code": "<code>" } }` with the status given below. Unknown route → 404 `not_found`; missing/invalid/inactive-user bearer → 401 `unauthenticated`; both before any rule here. Bodies are JSON, UTF-8.
*Both pre-checks already behave this way in the base: `Handler.dispatch` validates the route, then calls `store.actor`. (measured, 2026-12-24, read of server.py plus live curl against the starter on a temp DB: no-token POST confirm → 401.)*

C2 · Body framing moves after authorization (R1, R2, R12, R16). For `POST /api/scans/{id}/confirm` and `PUT /api/inbox/{id}` the body is read and parsed inside the handler, after the role and scope checks of C4/C11, not in `Handler.dispatch` before them. A body that is absent, zero-length, not valid JSON, or not a JSON object → 400 `invalid_request`. Unknown extra keys are ignored.
*In the base, `Handler.body()` runs before the store is called, so a parent confirming with no body gets 400, not 403. (measured, 2026-12-24, one live request: parent POST `/api/scans/zz/confirm` with no body → 400 `invalid_request`; with `{}` → 403 `forbidden`; teacher with `[]` → 400.) The reorder is a requirement of R1/R12 order, hence this clause.*

C3 · Confirm request (R4, R5). `{ "recipient_id": <string|null> }`; the key may be omitted. Omitted and `null` are the same value ("absent"). A body of `{}` is the wire form of "no recipient".

C4 · Confirm check order (R1, R2, R3). First failing step wins; every failure leaves scan, attendance, presence and inboxes unchanged:
1. role not `teacher`/`administrator` → 403 `forbidden`, decided from the caller's role alone, before any scan lookup: an authenticated parent gets 403 whether the scan exists, is out of scope or is unknown (from Q5). No valid session never reaches this step: 401 `unauthenticated` (C1).
2. scan id unknown → 404 `not_found`; the scan's student not visible to the caller (teacher: `class_id` in `class_ids`; administrator: all) → 404 `not_found`. Reached by staff only (from Q5).
3. body framing (C2) → 400 `invalid_request`.
4. scan `state` = `completed` → replay path C7; otherwise continue (pending path).
5. stored device missing or `active` false → 422 `inactive_device`.
6. stored tag missing, `active` false, or `student_id` ≠ the scan's student → 422 `inactive_tag`.
7. recipient validation (C5/C6) → 400 / 422.
8. `at` earlier than the last completed attendance of the student (C8) → 409 `stale_reading`.
9. presence does not alternate (C9) → 409 `attendance_conflict`.
10. success: write set of C10, respond per C12.
*Steps 1–2 reuse `Store.staff` and `Store.visible`; steps 5–6 read current stored state, not the state at scan time. (measured, 2026-12-24, read of store.py `scan()`: it already runs device before tag and checks both against the stored records.)*

C5 · Well-formed recipient (R4, R5). A well-formed ID is a JSON string of 1 to 100 characters, the same rule as `text()` in store.py. Anything else that is not absent (`""`, a string over 100 characters, number, boolean, array, object) is malformed.
*Reuses the single string-length convention the base applies to every other ID in the API. (measured, 2026-12-24, read of store.py `text()`, 1..100.)*

C6 · Recipient validation by direction (R4, R5). Check-in (`scan.direction` = `in`): absent → pass; any non-absent value, including `""`, `false`, `0` → 400 `invalid_request`. Check-out: absent → 422 `recipient_required`; malformed (C5) → 400 `invalid_request`; well-formed but no guardian with that `id`, or guardian `active` false, or the student not in the guardian's `student_ids` → 422 `unauthorized_recipient`.

C7 · Replay path (R11, R12, R13, R21). Reached at C4 step 4. No device, tag, guardian, presence or time check is made. The scan's attendance record is `attendance` row with `scan_id` = scan id.
- Check-in scan: recipient non-absent → 400 `invalid_request` (R21); absent → 200 `{ "attendance": <stored record> }`.
- Check-out scan: absent → 422 `recipient_required`; malformed → 400 `invalid_request`; well-formed and ≠ stored `recipient_id` → 409 `confirmation_conflict`; equal → 200 `{ "attendance": <stored record> }`.
Nothing is written on any replay outcome. The returned record is byte-for-byte the stored one (original `id`, `confirmed_by`, `at`), never rebuilt from the caller.

C8 · Last completed attendance (R7). The student's `attendance` row with the greatest `rowid` among rows whose `student_id` matches; none → no stale check applies. Stale iff `scan.at` < that row's `at`; equal passes to C9. The scan's `at` is never modified.
*Completion order = rowid order because every confirm runs under `BEGIN IMMEDIATE` (G2). Greatest `at` and last rowid coincide by R7.*

C9 · Alternation (R6). Presence is the `presence` field of the student's `entities` record (`out` initially). `in` requires `out`; `out` requires `in`; otherwise 409 `attendance_conflict`.

C10 · Write set (R8, R9, R10). Inside one `Store.transaction()`, in this order: (1) INSERT `attendance`; (2) set student `presence` to the scan's direction; (3) UPDATE the scan record to `state` = `completed`, `attendance_id` = the new id; (4) INSERT one `inbox` row per eligible parent. Eligible = `users` rows with `role` `parent`, `active` true, whose `student_ids` contain the student, inserted in `users` rowid order. Zero eligible parents → step 4 writes nothing and the confirm still succeeds. Entry and attendance IDs are `secrets.token_urlsafe(18)`, like scan IDs.

C11 · Attendance record shape (R8). `{id, scan_id, student_id, tag_uid, device_id, direction, at, confirmed_by, recipient_id, method}`: `student_id`, `tag_uid`, `device_id`, `direction`, `at` (integer Unix seconds) copied from the scan; `confirmed_by` = confirming user id; `recipient_id` = guardian id or `null` (always `null` for check-in); `method` = `simulated_tag_tap`. Exactly these keys.

C12 · Confirm responses (R8, R11). First success → 201 `{ "attendance": C11 }`; valid replay → 200, same shape.

C13 · Inbox entry shape (R14, R15). `{id, attendance_id, student_id, direction, at, confirmed_by, recipient_id, read}`; the first seven copied from the attendance record, `read` a JSON boolean, `false` at creation. `user_id` lives only in the table column and is never returned. Exactly these keys.

C14 · `GET /api/inbox` (R14, R20). Parent → 200 `{ "entries": [C13…] }`, only rows with `user_id` = caller, ordered by `rowid` (completion order; entries of one confirmation in `users` rowid order). Staff → 403 `forbidden`, never an empty 200; no valid session → 401 `unauthenticated` (C1). No pagination: the list is per-parent and bounded by that parent's confirmations. (assumed-empirical: per-parent entry counts stay in the low thousands in the synthetic fixtures; nothing in a guarantee or scenario depends on it.)
*Role check is already in the base. (measured, 2026-12-24, live: teacher GET `/api/inbox` → 403 `forbidden`.)*

C15 · `PUT /api/inbox/{id}` (R15, R16). Order, first failing step wins: (1) role not `parent` → 403 `forbidden`; (2) no `inbox` row with that `id` and `user_id` = caller (unknown, or another parent's) → 404 `not_found`; (3) body framing (C2), then `read` absent or not a JSON boolean (`"yes"`, `1`, `null`) → 400 `invalid_request`; (4) set `read` in that row's record, 200 `{ "entry": C13 }`. Same value twice is a no-op write returning the same 200. No other row is touched. The 404 for another parent's entry is indistinguishable from unknown ID.
*Role check precedes lookup in the base. (measured, 2026-12-24, live: teacher PUT `/api/inbox/x` with `{}` → 403.)*

C16 · Unexpected failure (R9). Any non-`Failure` exception inside confirm or inbox PUT rolls the transaction back (already what `Store.transaction()` does on `BaseException`) and is answered 500 `{ "error": { "code": "internal_error" } }` with the server staying up. The scan remains pending.
*Base behaviour differs: `Handler.dispatch` catches only `Failure`, so such an exception drops the connection with no response. (measured, 2026-12-24, read of server.py `dispatch`; not exercised live.) The 500 is required so a storage fault is an observable, replayable failure.*

## 2. Schema and persistence

C17 · No DDL change. `attendance(id PK, scan_id UNIQUE NOT NULL, record)` and `inbox(id PK, user_id NOT NULL, attendance_id NOT NULL, record, UNIQUE(user_id, attendance_id))` already exist; `record` holds the C11 / C13 JSON. `UNIQUE(scan_id)` makes a second attendance for one scan impossible at the storage level; `UNIQUE(user_id, attendance_id)` does the same per parent. No migration: the stubs never write, so existing databases hold zero rows in both tables. (measured, 2026-12-24, read of store.py: the only writers of `attendance`/`inbox` are the not-implemented stubs.)
*Because `CREATE TABLE IF NOT EXISTS` never alters an existing table, adding a column would silently skip on any prior DB; that is why none is added.*

C18 · Read state and scan state live in the JSON `record`s: inbox `record.read`; scan `record.state`/`record.attendance_id` (`pending` → `completed`, one-way); student `record.presence`. `GET /api/roster`, `GET /api/scans`, `GET /api/attendance` surface these unchanged in shape.

## 3. Guarantees

G1 (R9, S21) · Atomic confirm. C10's four writes commit together or none do; a failure at any point, including the last inbox INSERT, leaves attendance, presence, scan state and all inboxes exactly as before.
*Rollback relies on the base `Store.transaction()` (`BEGIN IMMEDIATE`/`ROLLBACK` on any exception, SQLite autocommit mode otherwise). (measured, 2026-12-24, read of store.py.)*

G2 (R11, R18, S19) · Single winner under concurrency. Everything in C4 from step 2 on, including the completed-or-pending read, runs inside one `Store.transaction()`; two simultaneous confirms of one scan yield exactly one 201 and the other a 200 replay (or its C7 outcome), one attendance, one entry per parent.
*`transaction()` takes the process-wide RLock before `BEGIN IMMEDIATE`, so confirms are serialized in the server. (measured, 2026-12-24, read of store.py; no concurrent load was run.)*

G3 (R1–R7, S3–S9, S21) · Refusals are write-free. Every non-2xx confirm outcome of C4/C7 performs no INSERT or UPDATE.

G4 (R11, R12, R13, S10–S13, S22) · Replay never mutates. Every C7 outcome, 200 or error, writes nothing and returns the original record, whatever the current device, tag, guardian, presence or time.

G5 (R17, S18) · Durability. Committed attendance, presence, scan state, inbox entries and `read` values are in the SQLite file when the response is sent and are unchanged after a normal stop and restart with the same `--db`. Sessions are the exception: they are in memory, so every user must log in again after a restart.
*(measured, 2026-12-24, read of store.py: tokens live in `Store.sessions`, a dict; all other state is in the file, opened in autocommit with default journalling.) Not covered: power loss or OS crash.*

G6 (R14, R15, R16, S15–S17) · Per-parent isolation. A read or write of inbox state is keyed by `user_id` = caller; one parent's PUT changes only their own row, and no parent can observe another's `id` existence.

G7 (R6, R8, S5) · Presence changes only through a successful confirm (C10 step 2); `POST /api/scans` and every failed confirm leave it alone.

G8 (R7) · `at` immutability. No statement in this story writes a scan's `at` or an attendance's `at`.

## 4. Browser contract (`app.js`, `index.html`)

C19 · Confirm action (R18, S19). Each pending scan row (`[data-scan-id]`) has a `[data-confirm]` button and a `[data-recipient]` select. Check-out rows: the select offers exactly guardians from the roster with `active` true and the scan's `student_id` in their `student_ids`, plus the placeholder "No recipient"; the request carries the selected id or `null` for the placeholder. Check-in rows: the select is hidden and the request always carries `{ "recipient_id": null }`. The browser never sends a guardian id for a check-in.
*Base shows every roster guardian for every row, including inactive ones and ones linked only to other students, and sends `select.value || null` for either direction. (measured, 2026-12-24, read of app.js `render()`.)*

C20 · Lost response (R18, S19). The confirm button is disabled while its request is in flight. When a confirm ends without an HTTP response (`network_error`) or with 500, the client refreshes `/api/scans`; a scan still `pending` stays listed with its guardian choice kept, and the user's next click re-sends the same scan id with the same `recipient_id` (the server answers 200 replay if the first request had committed). A scan found `completed` disappears from the pending list and appears in the attendance record. Confirm never calls the reader or `POST /api/scans`, so no replacement reading exists.
*Base `AttendanceClient.mutate` already refreshes after any failed request and `render()` already restores each row's selection across refresh. (measured, 2026-12-24, read of app.js.) Refresh and retry do not need a client-side idempotency key: the scan id is the key.*

C21 · Error display (R18, R19). A refused confirm or PUT shows the server's `error.code` in `#error`, as the base does; the page never shows a success for a non-2xx.

C22 · Parent inbox (R19, S20). `#inbox` lists one `li[data-entry-id]` per entry in the order received, each with: `[data-direction]` (`in`/`out`), `[data-at]` (the entry's `at`), `[data-confirmed-by]` (the confirming staff id), `[data-recipient-id]` (guardian id; present only for check-out), and the existing `[data-read]` checkbox, checked iff `read`. Changing the checkbox calls `PUT /api/inbox/{id}` with the new boolean and the list re-renders from the next `GET /api/inbox`. After a page reload and login the checkbox reflects the stored value. Staff pages do not render the inbox section.
*Parents' roster carries no guardian or staff names (guardians: `[]` for parents, measured 2026-12-24 by read of `Store.roster`), so confirmer and guardian are shown by id, the only values C13 provides.*

Details in the supplement below.

## 5. Test port

The port is `tools/testport.py`, a command-line driver the implementer builds and QA calls; it is the only thing QA uses besides HTTP and the page. It opens the SQLite file given by `--db` with its own connection, `timeout=5`, `BEGIN IMMEDIATE`, writes in one transaction, prints one JSON line `{ "ok": true }` (exit 0) or `{ "ok": false, "error": "<text>" }` (exit 1). It is safe against a running server: the server re-reads entities and users per request. (measured, 2026-12-24, one run: a direct SQLite write deactivating device `desk-a` while the starter server was up showed `active: false` on the next `GET /api/roster`.)

| Control point | Command | Effect |
|---|---|---|
| P1 pending scan with chosen reading time | `testport.py --db D add-scan --student S --tag T --device V --direction in\|out --at N` | INSERT a `pending` scan (shape as `Store.scan`, synthetic unique `reading_id`) without the reader; prints the new scan `id`. No liveness checks (that is the point). |
| P2 device on/off | `set-device-active --id V --active true\|false` | writes the device record's `active`; no API exists for devices. |
| P3 tag remap | `remap-tag --uid T --student S` | writes the tag record's `student_id`; no API exists. |
| P4 user on/off | `set-user-active --id U --active true\|false` | writes the user record's `active`; used for inactive-parent and no-eligible-parent Givens. |
| P5 storage fault | `fault-inbox-insert --on\|--off` | creates/drops a `BEFORE INSERT ON inbox` trigger that RAISEs, so C10 step 4 fails after steps 1–3 wrote. |
| P6 custom roster | `--fixture` file given to `server.py` on a fresh `--db` | already in the base; the fixture loads only when the DB is new. |
| P7 restart | stop and start `server.py` with the same `--db`/`--fixture` | no tool; ordinary process restart. |
| P8 browser fault | page-level `window.fetch` wrapper installed before load | can drop the response to a confirm after the server handled it, or fail before sending. |

Observation is by HTTP only: presence via `GET /api/roster`, scan state via `GET /api/scans`, attendance via `GET /api/attendance`, inbox via `GET /api/inbox` under each parent's login. Tags and guardians are toggled through the existing admin `PATCH` endpoints. Pending scans can also come from the reader path (`POST /api/scans`), at the reader's own `at`.

### Port observability walk

| Scenario | Verdict |
|---|---|
| S1 | observable via P1 (or reader path); fixture parents satisfy the Given (parent-a, parent-b active on student-a; parent-off inactive; parent-c on student-c) |
| S2 | observable via P1 (prior `in` scan confirmed to make the student `in`) |
| S3 | observable (three requests, then roster/scans/inbox reads) |
| S4 | observable |
| S5 | observable via P1 |
| S6 | observable via P1 (`at` chosen; alternation broken by confirming an earlier `in`) |
| S7 | observable via P1 |
| S8 | observable (parent with an unknown scan ID → 403, staff with an unknown ID → 404, no session → 401; all by HTTP, no port control point needed) (from Q5) |
| S9 | observable via P2 (device), P3 (remap), existing `PATCH /api/tags` (deactivate) |
| S10 | observable |
| S11 | observable via P1 and `PATCH /api/guardians`, `PATCH /api/tags` after the later `in` is confirmed |
| S12 | observable |
| S13 | observable |
| S14 | observable via P4 (deactivate parent-a and parent-b) or P6 |
| S15 | observable via P1 |
| S16 | observable |
| S17 | observable |
| S18 | observable via P7 (re-login required, G5) |
| S19 | observable via P8 plus the page; server-side outcome by HTTP reads |
| S20 | observable (page, then reload and re-login) |
| S21 | observable (stale case by HTTP; storage-failure case via P5, with C16's 500) |
| S22 | observable |

No row is a limitation.

## Supplement

<details><summary>Supplement — current-state survey, design notes, alternatives</summary>

**Base survey (measured, 2026-12-24, read of server.py/store.py/app.js plus eight live requests on a temp DB, starter at commit 19c5f8d).** `Store.confirm` runs `staff()` then raises 501; `Store.set_read` runs the parent role check then 501; `Store.inbox` and `Store.attendance` already work. `Handler.dispatch` parses the body before calling any store method for POST/PUT/PATCH, requires `Content-Length` 1 to 65536, rejects a non-object body with 400. `app.js` already has `confirm(scanId, recipientId)` and `setRead(id, read)` client calls, a pending list, a `[data-recipient]` select, and an inbox list with a `[data-read]` checkbox; it lacks time/confirmer/guardian columns and per-scan guardian filtering. Fixture: student-a has parent-a, parent-b (active) and parent-off (inactive); student-b has parent-b; student-c has parent-c; devices `desk-a` (active), `desk-off`; tags `tag-a`, `tag-a-backup`, `tag-b`, `tag-c`, `tag-revoked` (inactive).

**Last-attendance lookup.** C8 can be answered with `SELECT record FROM attendance WHERE json_extract(record,'$.student_id')=? ORDER BY rowid DESC LIMIT 1`. SQLite 3.45.1 here supports `json_extract` (measured, 2026-12-24, one query). Cost is a table scan of `attendance` per confirm (assumed-empirical: attendance stays under about 10^5 rows in this synthetic app; nothing in a guarantee depends on it). Alternatives rejected: a `student_id` column (needs migration on existing DBs, C17), a `last_at` field on the student entity (changes roster shape).

**Why a port driver, not API additions.** Devices cannot be deactivated, tags cannot be remapped and users cannot be deactivated through any API; adding admin endpoints would widen scope the request excludes (editing tags beyond active flags). The driver mutates only the three record fields the starter already stores.

**Why 500 `internal_error` (C16).** Without it a storage fault looks to the client like a lost response, which is exactly the retry case R18 covers; with it P5 can prove G1 deterministically.

**Pre-existing, left alone.** `GET /api/scans` lists completed scans too (staff UI filters on `state`); sessions are not persisted; nothing here adds pagination.

</details>
