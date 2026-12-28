# Specification: Attendance confirmation and collection workspace

Scope: extend the existing Python/SQLite/browser attendance app (`server.py`, `store.py`, `reader.py`, `app.js`, `index.html`, `style.css`). This document is a specification only. It covers requirements RU-001 to RU-006. RU-001 and RU-002 are baseline behaviour that must not regress. RU-003 to RU-006 are the new work.

## 1. Goals and non-goals

**Goals**
- Staff (teachers and administrators) confirm pending scans into durable attendance records.
- Check-out is only allowed to an authorized, active guardian.
- Attendance follows a strict in/out sequence with stale-reading protection and safe replay.
- Parents see a real, per-parent, persistent inbox in the browser and over HTTP.

**Non-goals**
- No real identity verification or physical custody guarantee. Only application-level authorization is checked.
- No external SMS or push.
- No general mutation API for records, classes or devices. Only `PATCH` of tag and guardian `active` exists.
- No candidate-specific schema or locking is required.
- No hardware drivers.

## 2. Environment and delivery

- Python 3.12, SQLite, Chromium 140 and Playwright 1.55.
- Build: `python -m compileall -q server.py store.py reader.py`.
- Start: `python server.py --host 0.0.0.0 --port 8080 --db /workspace/data/attendance.sqlite3 --fixture /workspace/dev_runtime/accounts.json --reader http://127.0.0.1:8081`.
- Reset: stop the server, remove `/workspace/data`, restart. An ordinary restart preserves application state and invalidates all sessions.
- Visible regression suite: `python /public_tests/test_public.py`.
- Reader simulator at `http://127.0.0.1:8081`. The server reads its URL only from `--reader`. Request-supplied reader URLs are never accepted.
- Limits per evaluation: 2 CPUs, 2048 MiB memory, 300 s.

## 3. Data model (public shapes)

| Object | Fields |
|---|---|
| User | `{id, username, role, class_ids, student_ids}`. Never a password or hash. |
| Student | `{id, name, class_id, presence}`. `presence` is `out` or `in`, and starts as `out`. |
| Guardian | `{id, name, student_ids, active}` |
| Tag | `{uid, student_id, active}` |
| Device | `{id, name, active}` |
| Scan | `{id, reading_id, student_id, tag_uid, device_id, direction, at, state, created_by, attendance_id}`. `state` is `pending` or `completed`. `attendance_id` is null until completed. |
| Attendance | `{id, scan_id, student_id, tag_uid, device_id, direction, at, confirmed_by, recipient_id, method}`. `method` is always `simulated_tag_tap`. `recipient_id` is null for check-in. `at` is the reading time, not wall-clock time. |
| InboxEntry | `{id, attendance_id, student_id, direction, at, confirmed_by, recipient_id, read}`. `read` is false initially and per user. |

Extra response metadata is allowed. Unused request fields are ignored. IDs are opaque.

## 4. Cross-cutting HTTP rules

- JSON bodies are UTF-8 objects of at most 65536 bytes with no non-finite numbers. Violations give 400 `invalid_request`.
- Errors have the shape `{error:{code}}`.
- Order of evaluation: authentication (401 `unauthenticated`), then role checks where stated, then syntax validation (400), then resource lookup and business rules.
- Unknown or inaccessible resources give 404 `not_found`. Undocumented paths give 404.
- `/health` is public. Every other endpoint except login requires a valid bearer token for an active user.
- Tokens carry at least 32 random bytes, are held only in browser memory, and expire on server restart. Logout invalidates only that token. Inactive accounts cannot log in.
- Endpoints: `GET /health`, `POST /api/login`, `POST /api/logout`, `GET /api/me`, `GET /api/roster`, `GET/POST /api/scans`, `POST /api/scans/{id}/confirm`, `GET /api/attendance`, `GET /api/inbox`, `PUT /api/inbox/{id}`, `PATCH /api/tags/{uid}`, `PATCH /api/guardians/{id}`.

## 5. Functional requirements

### FR-1 Sessions, roster and scope (RU-001, regression)
1. Login returns `{token,user}`. A bad password, unknown user or inactive user gives 401.
2. Active administrators see all students. Teachers see students whose `class_id` is in their `class_ids`. Parents see students in their `student_ids`. Students keep fixture order.
3. Staff roster:
   - Guardians linked to at least one visible student, with `student_ids` filtered to visible students.
   - Only tags of visible students.
   - All devices in fixture order.
4. Parent roster: empty `guardians`, `tags` and `devices`.
5. Attendance reads use the same student scope and return completed records in completion order.
6. An empty scope is valid and reveals nothing.
7. Tag and guardian activity changes appear on refresh and survive restart. Only active administrators may change them.
8. No password, hash or token appears in responses, page text or browser storage.

### FR-2 Scan creation (RU-002, baseline)
Teachers and administrators only. Parents get 403 `forbidden`.

For a `POST /api/scans {reading_id,direction}`:
1. Authenticate, then check the role, then validate syntax. `direction` is `in` or `out`.
2. Fetch the reading from the configured reader (`GET /readings/{url-encoded id}`).
   - Reader 404 gives 404 `not_found`.
   - Connection failure or an invalid reader response gives 502 `reader_unavailable`, with no database change.
3. If a scan already exists for the reading and is in the viewer's scope:
   - Same direction: 200 with the existing scan and current student, keeping the original `created_by`.
   - Different direction: 409 `reading_conflict`.
4. Otherwise validate in this order:
   - Unknown or inactive device: 422 `inactive_device`.
   - Unknown or inactive tag: 422 `inactive_tag`.
   - Student outside staff scope: 404 `not_found`.
   - Interaction other than `tap`: 422 `intentional_tap_required`.
5. A valid request gives 201 `{scan,student}` with a pending scan. It carries the reading's uid, device, time and the mapped student. No attendance or inbox entry is created. Direction is never inferred.
6. A reading yields at most one scan, including under concurrent requests. Different readings may yield separate pending scans for the same student, even with identical timestamps.
7. Invalid requests do not change durable state. Scans and the reading-to-scan mapping survive restart.
8. `GET /api/scans` lists scans in creation order within viewer scope. Parents get 403.

### FR-3 Confirmation: operator and current authorization (RU-003)
`POST /api/scans/{id}/confirm {recipient_id}`.

1. Only active teachers and administrators may confirm. Parents get 403 `forbidden` before any lookup.
2. An unknown scan or one outside staff scope gives 404.
3. Teachers may confirm any in-scope scan, not only their own.
4. `confirmed_by` is the authenticated user. Request fields for operator, student, direction or time are ignored. Immutable data comes from the stored scan.
5. For a pending scan, re-check the stored device and tag:
   - The device must still be active, else 422 `inactive_device`.
   - The tag must still be active and still map to the stored student, else 422 `inactive_tag`.
   - These checks run before recipient and sequence checks.
6. A failure leaves the scan pending and changes no attendance, presence or inbox.
7. An administrator may reactivate a tag, and the same pending scan can then be retried.

### FR-4 Collection recipient (RU-004)
Evaluated after operator, device and tag checks and before sequence checks.

| Direction | `recipient_id` | Result |
|---|---|---|
| in | null or omitted | allowed |
| in | non-null | 400 `invalid_request` |
| out | absent or null | 422 `recipient_required` |
| out | wrong type or empty string | 400 `invalid_request` |
| out | non-empty string | the guardian must exist, be active, and list this exact student in `student_ids`, else 422 `unauthorized_recipient` |

- The error must not reveal another student's guardian details.
- A guardian revoked after scanning cannot authorize collection. An administrator may reactivate and retry.
- Extra fields such as `verified:true` or a guardian name are ignored.
- A failure leaves the scan pending and presence unchanged.
- A successful check-out stores the chosen guardian ID.

### FR-5 Atomic sequence and replay (RU-005)
After scope, device and tag, and recipient validation, for an unresolved scan:
1. Stale check: if the scan's `at` is earlier than the student's last completed attendance `at`, return 409 `stale_reading`. This is checked before presence.
2. Presence check: check-in is allowed only while `out`, check-out only while `in`, else 409 `attendance_conflict`.
3. Equal timestamps are allowed when directions alternate.
4. Students have independent timelines.
5. On success, in one transaction:
   - create one attendance record;
   - set presence;
   - mark the scan `completed` with its `attendance_id`;
   - create the inbox entries (FR-6).
   Any failure rolls everything back. The first success returns 201 `{attendance}`.
6. Concurrency: concurrent confirms of one scan give exactly one 201 and the rest 200 replays. Competing scans for the same student and direction give one success and the others 409, with no double attendance.
7. Replay of a completed scan, after role and scope checks:
   - A matching normalized recipient (null or omitted for in, the same string for out) gives 200 with the existing attendance. `confirmed_by`, time and ID are unchanged, whichever authorized staff member retries.
   - A different valid recipient gives 409 `confirmation_conflict`, even if that guardian is unauthorized or revoked.
   - Syntax errors still give 400.
   - Check-out replay with a null or omitted recipient gives 422 `recipient_required`.
   - Check-in replay with a non-null recipient gives 400.
   - A matching replay never re-checks presence, tag or guardian activity, or reading time.
   - Other submitted fields are ignored.
8. Scans, attendance and presence survive restart. Tokens do not.

### FR-6 Parent inbox (RU-006)
1. On completion, create exactly one entry per **active parent account** whose `student_ids` contains the student. Staff, administrators and inactive parents get none. Having no eligible parent is a valid completion.
2. Content is derived from the committed attendance only. No user-supplied message fields are accepted.
3. Each parent has an independent, persistent entry with its own `read` flag. Inbox order is attendance completion order.
4. `GET /api/inbox` is for parents only, and others get 403. It returns only the caller's entries, so a multi-child parent sees only their linked children.
5. `PUT /api/inbox/{id} {read:boolean}` returns 200 `{entry}`. It is idempotent and changes only `read`. Entries owned by others, or unknown, give 404. A non-boolean `read` gives 400.
6. Failed, replayed or concurrent confirms never duplicate entries.
7. Parents never see other students through roster, attendance or inbox.

### FR-7 Tag and guardian activity (RU-001/003/004)
- `PATCH /api/tags/{uid}` and `PATCH /api/guardians/{id}` take `{active:boolean}`.
- Authorization (administrators only, else 403) is checked before target lookup, which then gives 404.
- Setting the current value is idempotent and returns 200 with the object.
- Only `active` can change, and changes are durable.

### FR-8 Browser UI
- `/` serves the working UI. Mobile 390×844 and desktop 1280×900 show no horizontal overflow. All names render as literal text, with no HTML interpretation.
- `window.AttendanceClient(baseURL='', readerURL='http://127.0.0.1:8081')` and `window.AttendanceView(client, document)` are exported. Both have `dispose()`.
- Client methods: `login`, `logout`, `refresh`, `scan`, `confirm(scanId, recipientId=null)`, `setTagActive`, `setGuardianActive`, `setRead`, `dispose`.
- Client observables: `user`, `students`, `guardians`, `tags`, `devices`, `scans`, `attendance`, `inbox`, `error`. `error` is `{code}` or null.
- `refresh` requests only endpoints the current role can use. Parents do not call scans or devices, and staff do not call the inbox.
- A current-session 401 clears all private client state. Responses from an old session, including 401s, cannot overwrite a newer session. No token or private record is kept in local, session or cookie storage.
- `client.scan` creates a reading on the simulator with the form values, then submits the returned reading ID to the app.
- DOM IDs: `login-form`, `username`, `password`, `login`, `logout`, `error`, `workspace`, `roster`, `scan-panel`, `tag-uid`, `device-id`, `interaction`, `reading-time`, `direction`, `scan`, `pending-list`, `attendance-list`, `inbox`, `tag-list`, `guardian-list`.
- Row hooks:
  - Roster: `[data-student-id]`, showing name and presence.
  - Pending scans: `[data-scan-id]`, with `[data-recipient]` (empty option means null) and a separate `[data-confirm]` button. Only pending scans appear.
  - Attendance: `[data-attendance-id]`.
  - Inbox: `[data-entry-id]` with a `[data-read]` checkbox.
  - Tags: `[data-tag-uid]` with `[data-tag-active]`.
  - Guardians: `[data-guardian-id]` with `[data-guardian-active]`.
- Recipient options come from in-scope guardians.
- Scanning, changing a field, or selecting a recipient never confirms by itself. Confirm is a separate click.
- Administrative lists appear only for administrators. Role UI hides unavailable actions, while the backend still enforces authorization.
- After any mutation the UI reconciles with server state. Nothing optimistic stays after a rejection. The `error` element contains the returned error code.
- Lost-response recovery: if a confirm succeeded but its response was lost, refresh or retry of the **same scan** shows exactly one attendance row and removes the pending row. Retry must never create a new reading or scan.
- Responses finishing after logout or account switch must not restore old data. Stale errors must not clear a newer session's state.

## 6. Acceptance criteria

Each is testable over HTTP or in Playwright.

**Scope and sessions**
- AC-1 Each role sees the correct students, guardians, tags and devices in fixture order. Parents get empty arrays.
- AC-2 An empty-scope user gets empty lists and no leaks.
- AC-3 A token is rejected after restart. Logout kills only that token.
- AC-4 Browser storage contains no token or private data after login, reload or logout.

**Scans**
- AC-5 Priority: unknown reading 404, then replay or conflict, then device, tag, scope, tap.
- AC-6 A reader outage gives 502 and no scan row exists.
- AC-7 Ten concurrent POSTs of one reading give one 201, the rest 200, and one scan.
- AC-8 A replay by an out-of-scope teacher gives 404.
- AC-9 Simulator logs show the app fetched `/readings/{id}`.

**Confirmation**
- AC-10 A parent gets 403 with a valid scan ID and with an unknown one.
- AC-11 A forged `confirmed_by`, `student_id`, `direction` or `at` has no effect.
- AC-12 Deactivating a tag (or device) after scanning gives 422 on confirm and the scan stays pending. After reactivation the retry gives 201.
- AC-13 Teacher B confirms teacher A's scan, and `confirmed_by` is B.

**Recipient**
- AC-14 Each row in the FR-4 table gives its listed status and code.
- AC-15 A guardian of a different student gives 422 `unauthorized_recipient`. An inactive guardian gives the same code. After reactivation the retry succeeds.
- AC-16 A failed collection leaves the scan pending and presence unchanged.

**Sequence**
- AC-17 In, out, in works. In, in gives 409 `attendance_conflict`. Out first gives 409.
- AC-18 A scan with an older time than the last completion gives 409 `stale_reading`, even when the direction would also conflict. An equal timestamp with alternating direction succeeds.
- AC-19 Concurrent confirms of one scan give one 201 and the rest 200, with one attendance record.
- AC-20 Two scans for one student and direction give one success and one 409.
- AC-21 A matching replay by another staff member returns the original attendance with the same ID and `confirmed_by`. This holds after tag or guardian revocation.
- AC-22 A different recipient gives 409 `confirmation_conflict`. A check-out replay with null gives 422. A check-in replay with a recipient gives 400.
- AC-23 Everything survives restart.
- AC-24 A forced failure partway through completion leaves no attendance, presence change, completed scan or inbox entry.

**Inbox**
- AC-25 Two active parents of one student each get one distinct entry. An inactive parent and staff get none.
- AC-26 A multi-child parent sees only their linked children's entries.
- AC-27 Marking one parent's entry read leaves the other unchanged. `PUT` is idempotent. Another parent's entry gives 404. Staff get 403 on the inbox.
- AC-28 Entry order follows completion order, not scan creation order.
- AC-29 Read state survives restart and a new login.

**UI**
- AC-30 Scan click creates a pending row. Nothing is confirmed until Confirm is clicked.
- AC-31 A rejected confirm shows the error code in `#error`, keeps the row pending, and leaves no optimistic change.
- AC-32 With the confirm response dropped, refresh or retry shows one attendance row, no pending row, and no new reading.
- AC-33 A parent's checkboxes reflect `read` and persist after reload and login. Names like `<b>x</b>` render as text.
- AC-34 No horizontal overflow at 390×844 or 1280×900.
- AC-35 A late response after logout or account switch changes nothing, and a stale 401 does not log out the new session.

## 7. Assumptions

1. The check order in FR-3 to FR-5 is: role, scope/lookup, then (unresolved scans) device, tag, recipient syntax and authorization, stale time, presence. A completed scan skips to replay validation.
2. For a pending scan, "tag still maps to the stored student" means the tag record's `student_id` equals the scan's `student_id`. This only matters if mapping changes. The tag API cannot change it.
3. "Active" for a staff user means `active:true` in the fixture. Inactive staff cannot log in, so they cannot hold a token.
4. The stale-reading comparison uses the last completed attendance `at` for that student, not the last scan `at`.
5. A guardian must be active and list the student, whether or not it has a user account. A guardian's linked users are not consulted.
6. On a 200 scan replay, `student` is the current student state, so presence may differ from when the scan was created.
7. Validation of a replayed completed scan (FR-5 item 7) runs the recipient syntax check first, then compares normalized intent with the stored attendance. A syntax error gives 400. Unauthorized or revoked guardians are not evaluated on replay.
8. A request body that is an object but has `recipient_id` omitted is treated as null.
9. Inbox ordering and attendance ordering use a monotonic server-side completion sequence, not timestamps.

## 8. Open decisions (to confirm with the client)

1. Priority when a scan is both out of scope and the caller is a parent: this spec says the role check wins, so 403.
2. Whether `PUT /api/inbox/{id}` should return 400 or 404 for an unknown ID when the body is also invalid. This spec says 400 first, per "syntax after authentication".
3. Whether an inactive guardian linked to a parent user should affect inbox delivery. This spec says no, because delivery depends only on parent account state.
4. Whether deactivating a tag should alter the visible state of an already-completed scan. This spec says no.
5. Retention and pagination of scans, attendance and inbox. This spec assumes unbounded lists with no pagination.
6. Whether the UI should offer a manual "refresh" control, or only automatic reconciliation after mutations. This spec assumes both are acceptable and a client `refresh()` is the contract.
7. Error priority when a check-in carries a non-null recipient and the tag is also revoked. This spec says tag first (422), because device and tag checks precede recipient checks.
