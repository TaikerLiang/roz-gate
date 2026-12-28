# Specification: attendance confirmation, collection authorization, sequencing/replay, parent inbox

Status: draft for review. This document specifies behaviour only. No application code was changed.

## 1. Baseline (what the starter already does)

Derived from reading `store.py`, `server.py`, `reader.py`, `app.js` and `dev_runtime/accounts.json`.

- **Roles.** `teacher` (scoped by `class_ids`), `administrator` (sees everything), `parent` (scoped by `student_ids`). Login yields an in-memory bearer token. Inactive users cannot log in, and their existing sessions are rejected (`parent-off` is the fixture example).
- **Visibility.** `Store.visible` is the single scope rule. All reads (roster, scans, attendance) filter through it.
- **Students** carry `presence`, initially `out`. Nothing updates it yet.
- **Scan** (`POST /api/scans {reading_id, direction}`, staff only):
  1. The server fetches the immutable reading from the reader simulator. It never trusts client-supplied fields.
  2. A replay of the same `reading_id` returns 200 with the existing scan if it is visible to the caller. It returns 409 `reading_conflict` if the direction differs, and 404 if the student is out of scope.
  3. Otherwise it checks device active, tag active, student scope, and `interaction == 'tap'`, in that order. It then inserts a scan with `state='pending'` and `attendance_id=null`, and returns 201.
- **Tables already present but unused.** `attendance` has `scan_id UNIQUE`. `inbox` has `UNIQUE(user_id, attendance_id)`. Both are shaped for idempotent confirmation.
- **Stubs to complete.**
  - `confirm`: `POST /api/scans/{id}/confirm {recipient_id|null}`, currently 501.
  - `set_read`: `PUT /api/inbox/{id} {read}`, currently 501.
- **Client.** `app.js` already renders a pending list with a recipient `<select>` (populated from `roster.guardians`, default "No recipient") and a Confirm button. It also renders an inbox with a Read checkbox. After any mutation, including a failed one, it re-fetches state.

## 2. Goals and non-goals

**Goals**
- A scan stays pending until an authorized staff member confirms it. Only confirmation changes attendance and presence.
- Check-out is tied to an authorized collection contact.
- Attendance records stay consistent however requests are repeated, reordered or raced.
- Parents see a private inbox of confirmed events for their own children, and can mark entries read or unread.

**Non-goals**
- Real NFC hardware, a parent-to-guardian identity link, push/email notification, and editing or deleting attendance.
- Admin CRUD of students, users and guardians beyond the existing active toggles.

## 3. Functional requirements

### FR-1 Staff confirmation (`POST /api/scans/{scan_id}/confirm`)
1. Only `teacher` or `administrator` may call it. A parent gets 403 `forbidden`. A missing or invalid session gets 401.
2. The body is `{recipient_id: string|null}`. The key may be omitted, which is treated as null. Any other shape or type gets 400 `invalid_request`. Unknown extra keys are ignored.
3. An unknown scan, or a scan whose student is out of the caller's scope, gets 404 `not_found`. The response must not reveal whether the scan exists.
4. A pending scan is confirmed in one SQLite transaction (`BEGIN IMMEDIATE`). The transaction does all of the following or none of it:
   - set the scan `state='confirmed'` and record `confirmed_by` and `attendance_id`;
   - insert one attendance record;
   - update `student.presence` to the scan direction (`in` → `in`, `out` → `out`);
   - create the parent inbox entries (FR-4).
   A failure at any step leaves no partial effect. In particular, there must be no attendance without inbox entries, and no confirmed scan without an attendance record.
5. A successful first confirmation returns 201 `{scan, attendance, student}`. A repeat confirmation of an already confirmed scan is a replay (FR-3).
6. **Attendance record fields:** `id`, `scan_id`, `student_id`, `direction`, `at` (the reading time, not the confirmation time), `confirmed_at`, `confirmed_by`, `recipient_id` (nullable), `tag_uid`, `device_id`.
7. The confirming teacher must be in scope for the student. A teacher of another class cannot confirm. An administrator can confirm any scan.

### FR-2 Collection authorization (check-out)
1. **Check-in (`direction='in'`).** `recipient_id` is not required. If one is supplied, reject it with 400 `invalid_request`, so a check-in cannot carry collection data. See OQ-3.
2. **Check-out (`direction='out'`).** `recipient_id` is required. A missing or null value gets 422 `recipient_required`.
3. The recipient must satisfy all of these:
   - it exists as a guardian, otherwise 422 `recipient_not_authorized` (a missing guardian is indistinguishable from an unlinked one);
   - its `student_ids` includes the scan's student (a guardian linked only to another student is rejected);
   - `active` is true at confirmation time.
4. Guardian activity is evaluated at confirmation time, not scan time. Deactivating a guardian after the scan but before confirmation blocks confirmation. Reactivation restores it.
5. A rejected confirmation changes nothing. The scan stays pending and can be retried with another recipient.
6. The recipient is stored on the attendance record and shown to staff. See OQ-4 for whether parents see it.
7. The roster shown to staff includes guardians linked to any in-scope student. The server, not the UI, enforces per-student linkage, because the dropdown offers all of them for every pending scan.

### FR-3 Attendance sequencing, replay and concurrency
**Sequencing**
1. Per student, confirmed attendance must alternate. Direction `in` is valid only when presence is `out`. Direction `out` is valid only when presence is `in`. Initial presence is `out`.
2. A confirmation that violates this gets 409 `invalid_sequence`. The scan stays pending. Staff can leave it unconfirmed, or see OQ-1 for a reject action.
3. Sequencing is evaluated at confirmation time against current state, not at scan time. Two pending scans may legitimately coexist, such as `in` then `out`. They can only be confirmed in a valid order.
4. Confirmation order is the order of confirmation requests, not reading `at`. A pending scan with an earlier `at` than the latest confirmed record is not auto-rejected. See OQ-2.
5. `student.presence` is always derivable from the latest confirmed attendance record. It is updated in the same transaction.

**Replay and idempotency**
6. Confirming an already confirmed scan with the same effective request (same `recipient_id`) returns 200 with the original `{scan, attendance, student}`. It creates no new attendance record, inbox entry or presence change.
7. Confirming an already confirmed scan with a different `recipient_id` gets 409 `confirmation_conflict`. The original record is unchanged.
8. Replay of `POST /api/scans` keeps the starter's behaviour: same reading and direction returns 200 with the existing scan, at any state. A different direction gets 409 `reading_conflict`. Replay never creates a second scan, even if the tag or device has since been deactivated.
9. There is at most one attendance record per scan (`attendance.scan_id` UNIQUE) and at most one inbox entry per (parent, attendance). These constraints are the last line of defence and are not a substitute for in-transaction checks.

**Concurrency**
10. Concurrent confirmations of one scan, by double-click, two staff members or retries, yield exactly one attendance record and one inbox entry per parent. Every caller gets a success response (one 201, the rest 200 with the same body), or 409 if their `recipient_id` differs.
11. Concurrent confirmations of two scans for one student that would together be invalid, such as two pending `in` scans, yield exactly one success and one 409 `invalid_sequence`. This holds in either order.
12. A confirmation request that fails or times out client-side may be retried safely.

### FR-4 Parent inbox
1. On confirmation, one inbox entry is created for each **active parent user** whose `student_ids` includes the student. Inactive parents get none. Entries are created for both directions. The recipient set is fixed at confirmation time. Later changes to who is a parent do not retroactively add or remove entries.
2. Inbox record fields: `id`, `attendance_id`, `student_id`, `direction`, `at`, `read` (default false), `created_at`. For a check-out, include the collection contact's name if OQ-4 is resolved that way. Never include other students' data, tag UIDs or device ids.
3. `GET /api/inbox` (parent only) returns only that parent's own entries, in creation order. Other roles get 403.
4. `PUT /api/inbox/{entry_id} {read: boolean}` (parent only):
   - `read` must be a boolean, otherwise 400 `invalid_request`.
   - It marks the entry read or unread and returns 200 `{entry}`.
   - It is idempotent.
   - An entry that is not the caller's gets 404 `not_found`, the same as a nonexistent one, so entries of other parents cannot be probed.
   - Staff get 403.
5. Read state is per parent. Parent A marking an entry read does not change the entry that parent B (sharing the same child) sees.
6. A parent deactivated after receiving entries cannot read them (401). The entries are retained.
7. The parent's `GET /api/attendance` and roster remain scoped by `student_ids`. A parent never sees pending scans, and `GET /api/scans` stays 403 for them.

### FR-5 Authorization matrix

| Endpoint | Teacher (in class) | Teacher (other class) | Admin | Parent | Anonymous |
|---|---|---|---|---|---|
| POST scans/{id}/confirm | allowed | 404 | allowed | 403 | 401 |
| GET /api/scans | scoped | scoped | all | 403 | 401 |
| GET /api/inbox | 403 | 403 | 403 | own only | 401 |
| PUT /api/inbox/{id} | 403 | 403 | 403 | own entry only; else 404 | 401 |
| PATCH tags/guardians | 403 | 403 | allowed | 403 | 401 |

### FR-6 Administrative activity flags
1. Tag deactivation affects new scans only. A scan already pending can still be confirmed. The reading was accepted while the tag was active. See OQ-5. The recipient (guardian) is the opposite: it is re-checked at confirmation (FR-2.4).
2. A parent or teacher can never change the active flags.

### FR-7 Client (`index.html` / `app.js`)
1. The pending list shows student, direction and a recipient selector. The selector is limited to **active guardians linked to that scan's student**. Server enforcement remains authoritative.
2. For check-out the Confirm button needs a recipient. Show a clear message otherwise.
3. After a confirm attempt, whether it succeeds or fails, state is re-fetched. The user's recipient choice for other pending rows is preserved (already the case). The confirm button is disabled while its request is in flight to prevent double submission.
4. Error codes map to readable messages: `recipient_required`, `recipient_not_authorized`, `invalid_sequence`, `confirmation_conflict`.
5. The roster shows each student's presence, updated after refresh. The attendance list shows confirmed records only.
6. The parent inbox shows the child's name, direction and time, plus a read checkbox. Unread entries should be visibly distinct (for example, a count or bold text).
7. Existing element ids and `data-*` attributes must be kept (`data-scan-id`, `data-recipient`, `data-confirm`, `data-entry-id`, `data-read`, and others), since automation relies on them.
8. Data is rendered via `textContent`. Names are never injected as HTML.
9. The client keeps its epoch protection, so a response that arrives after logout or user switch cannot populate the next session.

## 4. Business rules (summary)
- BR-1. A scan is a claim. Only staff confirmation produces attendance, presence change and notification.
- BR-2. Attendance alternates `in`/`out` per student, starting from `out`.
- BR-3. A check-out needs a currently active collection contact linked to that student.
- BR-4. One scan gives at most one attendance record, and one attendance record gives at most one entry per parent.
- BR-5. Confirmation is all-or-nothing and safe to repeat.
- BR-6. Scope is enforced server-side on every read and write. An out-of-scope object is reported as not found.
- BR-7. The attendance time is the reader's event time. Confirmation time is recorded separately.
- BR-8. Parents see only confirmed events for their own children, and only their own read state.
- BR-9. The server fetches reading data itself from the reader. Clients cannot supply or alter it.

## 5. Acceptance criteria

Each is testable via HTTP against the fixtures. Fixture accounts are `teacher_a` (class-a), `teacher_b` (class-a, class-b), `teacher_c` (class-c), `admin_a`, `parent_a` (student-a), `parent_b` (student-a, student-b), `parent_c`, and `parent_off` (inactive).

**Confirmation**
- AC-1. Teacher A scans `tag-a` `in` with a tap. The scan is pending, `presence` is `out` and `/api/attendance` is empty. After confirm: 201, scan `confirmed`, one attendance record whose `at` equals the reading time, and presence `in`.
- AC-2. Confirming again with the same body returns 200 with the same attendance id. Counts for attendance, `parent_a` inbox and `parent_b` inbox stay 1.
- AC-3. `teacher_c` confirming a class-a scan gets 404. A parent gets 403. No token gets 401. State is unchanged in each case.
- AC-4. A body of `{"recipient_id": 5}` gets 400 on a pending scan, and nothing changes.
- AC-5. If a confirm response is lost and the client retries, the final state equals a single confirmation.

**Collection**
- AC-6. Student A is `in`, then a check-out scan is confirmed with `recipient_id=null`. The result is 422 `recipient_required` and the scan stays pending.
- AC-7. For the same scan, `guardian-c` gives 422 `recipient_not_authorized`. `guardian-off` gives 422. A nonexistent id gives 422. `guardian-a` gives 201.
- AC-8. `guardian-ab` is accepted for student-a and for student-b, but not for student-c.
- AC-9. An admin deactivates `guardian-a` after the scan and before confirmation. Confirm gives 422. Reactivated, it gives 201.
- AC-10. Deactivating `guardian-a` after confirmation does not alter the existing attendance record.
- AC-11. A check-in confirmed with a recipient gives 400 (pending OQ-3).

**Sequencing and concurrency**
- AC-12. Two `in` scans for student-a (readings r1, r2) are both pending. Confirming r1 gives 201. Confirming r2 gives 409 `invalid_sequence`, and r2 stays pending. After `out` is confirmed, r2 can be confirmed.
- AC-13. A fresh student whose first scan is `out` cannot be confirmed (409), because presence is `out`.
- AC-14. 20 parallel confirms of one scan give exactly one 201, the others 200, and exactly one attendance record and one inbox entry per parent.
- AC-15. 2 parallel confirms of two different `in` scans for one student give one 201 and one 409. Presence is `in` and there is one attendance record.
- AC-16. Replaying `POST /api/scans` with the same reading and direction gives 200 with the same scan id. With the opposite direction it gives 409 `reading_conflict`. Both hold after the tag is deactivated and after confirmation.
- AC-17. After a server restart against the same database, presence, attendance, inbox and read flags persist and replays stay idempotent.
- AC-18. Fault injection: if inbox creation fails inside the confirm transaction, no attendance record exists, the scan is pending and presence is unchanged.

**Inbox**
- AC-19. After confirming student-a's event, `parent_a` and `parent_b` each have one unread entry. `parent_c` has none. `parent_off` has none and cannot log in.
- AC-20. After confirming a student-b event, `parent_b` gets one entry and `parent_a` gets none.
- AC-21. `parent_a` marks the entry read, then `parent_b`'s copy is still unread. Marking read twice gives 200 both times. Marking unread restores `read=false`.
- AC-22. `parent_a` PUTting `parent_b`'s entry id gets 404, and the entry is unchanged. A staff PUT gets 403. `{"read":"yes"}` gets 400.
- AC-23. A teacher's `GET /api/inbox` gets 403. A parent's `GET /api/scans` gets 403.
- AC-24. A parent's inbox JSON contains no data about other students, and no `tag_uid` or `device_id`.

**UI**
- AC-25. Browser flow (login, scan, pending shows, select a recipient, Confirm): the pending row disappears, the roster shows `· in/out`, and the attendance list gains a row. In a second session, `parent_a` sees the entry and can toggle read, and the state persists after refresh.
- AC-26. The recipient dropdown for a student-a scan lists `Guardian A` and `Guardian AB`, and not `Guardian C` or `Guardian OFF`.
- AC-27. Logging out and logging in as another user shows no data from the previous session, even when an earlier response is delayed.

## 6. Assumptions
- A1. "Guardian" (collection contact) and "parent" (login user) are separate and unlinked in the fixtures. Inbox recipients are therefore parent users by `student_ids`. A collection contact never gets an inbox.
- A2. The reader simulator's reading IDs are unique and its records are immutable. `at` is Unix seconds.
- A3. Students start `out`, and the first valid event for each student is `in`.
- A4. Both directions notify parents.
- A5. Only `interaction=tap` readings create scans (existing rule). Proximity readings are rejected at scan time and never reach confirmation.
- A6. One school and one timezone. Times are shown as stored, with no daylight-saving logic.
- A7. Sessions are in-memory, so a restart logs users out. This is acceptable, and not changed here.
- A8. An administrator confirming acts as staff for all students.
- A9. Error bodies keep the existing shape `{"error":{"code":...}}`, and new codes are additive.
- A10. SQLite with a single writer (`BEGIN IMMEDIATE`) is the concurrency mechanism, with no external queue.

## 7. Open questions (unresolved)
- **OQ-1. Rejecting a scan.** There is no reject or cancel endpoint, so an invalid-sequence pending scan stays pending forever. Options: add `POST /api/scans/{id}/reject` (state `rejected`, no attendance), or leave it. Recommended: add it in a later change. It is out of scope for the stubs provided.
- **OQ-2. Out-of-order reading times.** If a scan with an earlier `at` is confirmed after a later one, should that be rejected, accepted or flagged? This spec accepts it and orders by confirmation.
- **OQ-3. Recipient on check-in.** Reject, ignore silently, or record it as the drop-off adult? This spec rejects it. It is the strictest option and easy to relax.
- **OQ-4. What parents see about the collector.** Showing the collector's name is useful. It also discloses third-party personal data to every linked parent, so a privacy decision is needed. The default here is to show only the name.
- **OQ-5. Deactivated tag with a pending scan.** This spec allows confirmation. Stricter schools may want it blocked, since a revoked tag may mean a lost tag. Needs a policy owner.
- **OQ-6. Deactivated device with a pending scan.** Same question as OQ-5.
- **OQ-7. Same-state confirmations.** If an `in` while already `in` is a real-world repeat tap, staff may prefer auto-dismissal over a 409.
- **OQ-8. Late-added parents and retention.** Whether a newly linked parent should see past entries (this spec says no), and for how long entries are retained.
- **OQ-9. Confirmation by a different staff member than the scanner.** Allowed here if in scope. Some schools may require a second person for check-out.
- **OQ-10. Status code for sequence violations.** 409 is used here. 422 is also defensible. This should be fixed before clients depend on it.
