# Attendance confirmation and collection: specification

Scope: complete `store.confirm`, `store.set_read`, attendance sequencing and replay, and the parent inbox. Extend the existing UI in `app.js` where needed. All business errors use `{error:{code}}`.

## Functional requirements

### POST /api/scans/{id}/confirm
Body: a JSON object. `recipient_id` is optional.

Authorization and lookup:
- Parents get 403 `forbidden`.
- An unknown scan, or one whose student is outside the actor's scope, gets 404 `not_found`.
- Any in-scope teacher or administrator may confirm, including a scan another staff member created.

Pending scan, checks in this order:
1. Recipient shape validation (see Recipient rules).
2. Recheck that the stored device is active. Failure gives 422 `inactive_device`.
3. Recheck that the stored tag is active and still maps to the scan's student. Failure gives 422 `inactive_tag`.
4. Recipient authorization.
5. Sequencing (see Sequencing rules).
6. Create the attendance record.

The relative order of steps 1, 2 and 3 is not fully specified. See Open points.

Recipient rules:
- Check-in (`in`): `recipient_id` must be omitted or null. A non-null value gives 400 `invalid_request`.
- Check-out (`out`):
  - Omitted or null gives 422 `recipient_required`.
  - An empty string or a non-string gives 400 `invalid_request`.
  - A guardian that is unknown, inactive, or not linked to that exact student gives 422 `unauthorized_recipient`.
- `recipient_id` is a guardian ID, not a parent account. Names or a `verified` flag are ignored and never substitute for authorization.
- The application does not certify physical identity or custody transfer.
- Other submitted fields cannot override the stored scan or the authenticated actor.

Failures leave the scan pending, presence unchanged, and create no attendance and no inbox entries.

Success:
- First completion returns 201 `{attendance}`.
- A replay of a completed scan returns 200 `{attendance}`.
- Attendance fields: `id`, `scan_id`, `student_id`, `tag_uid`, `device_id`, `direction`, `at`, `confirmed_by`, `recipient_id`, `method`.
  - `method` is `"simulated_tag_tap"`.
  - `at` is the stored reading time.
  - `confirmed_by` is the authenticated confirming user.
  - `recipient_id` is null for check-in.
- Atomically, in one transaction:
  - The scan becomes `state: completed` with its `attendance_id`.
  - The student's `presence` is set to `in` or `out`.
  - The attendance record is inserted.
  - One inbox entry is created for each active parent account whose `student_ids` includes the student.

### Sequencing rules (new completion only)
- Students start `out`.
- Compare the scan `at` with the student's last completed attendance `at` first. If it is older, return 409 `stale_reading`. Equal timestamps are allowed only if the direction alternates.
- Then check presence. A check-in requires `out` and a check-out requires `in`. Otherwise return 409 `attendance_conflict`. A duplicate is never a success.
- Completion order, not scan creation order, determines the sequence.

### Replay
- A completed scan retried by authorized in-scope staff, with the same recipient intent, returns the original attendance (200).
  - Presence does not change and no inbox entries are duplicated.
  - This holds even if the tag, device or guardian has since been deactivated, so replay skips the activity and sequencing checks.
- A different well-formed recipient intent gives 409 `confirmation_conflict`.
  - Intent is the normalized recipient: omitted and null are equal.
  - It is compared with the stored `recipient_id`.
- Malformed input still gives 400.
- Omitting the recipient on a completed check-out gives 422 `recipient_required`.
- Check order for a replay: auth, scope, shape (400), `recipient_required` (422), then conflict (409).
- `POST /api/scans` with the same reader ID and the same direction returns the existing scan at 200. This already works. With a different direction it returns 409 `reading_conflict`. Neither creates another completion.

### Parent inbox
- `GET /api/inbox` returns `{entries}` in completion order, for the calling parent only.
- Entry fields: `id`, `attendance_id`, `student_id`, `direction`, `at`, `confirmed_by`, `recipient_id`, `read` (boolean, initially false).
  - There is no `message` or `recipient_name`.
  - The existing `UNIQUE(user_id, attendance_id)` constraint guards against duplicates.
- Each parent has an independent read state.
- Inactive parent accounts get no entries.
- `PUT /api/inbox/{id}` with `{read: true|false}` returns 200 `{entry}`.
  - It is idempotent and changes only `read`.
  - A non-boolean `read` gives 400 `invalid_request`.
  - An unknown entry, or another parent's entry, gives 404 `not_found`.
  - Staff get 403 `forbidden`. This already holds for all inbox endpoints.
- Entries persist across restarts (SQLite).

### UI
- The existing confirm control already sends `recipient_id`. Make it:
  - Show the guardians linked to the student, preferably active ones.
  - Show server error codes.
  - Show the recipient selector only for check-out scans.
  - After a failed or lost response, refresh or retry the same scan and never create a replacement reading.
- The parent view lists inbox entries with a read toggle. It shows `direction`, `at`, `recipient_id` and the read state.

## Acceptance criteria
1. A teacher confirms an `in` scan for an `out` student. The response is 201 with the attendance record, the student is `in`, and each active linked parent has one unread entry.
2. An `out` scan with an active linked guardian succeeds. An omitted or null recipient gives 422 `recipient_required`. An empty or non-string value gives 400. An inactive or unlinked guardian (for example `guardian-off`, or `guardian-c` for student A) gives 422 `unauthorized_recipient`. In every failure case the scan stays pending.
3. An `in` scan with a recipient gives 400.
4. Deactivating the tag or device before confirming gives 422 `inactive_tag` or `inactive_device`.
5. A second `in` for a student who is already `in` gives 409 `attendance_conflict`. An older reading gives 409 `stale_reading`. An equal timestamp with alternating direction succeeds.
6. Confirming the same scan twice returns 200 with the same attendance id, and presence and inbox are unchanged. A different recipient gives 409 `confirmation_conflict`. Replay after deactivation still returns 200.
7. A parent gets 403 on confirm. An out-of-scope scan gives 404. Another staff member's scan is confirmable.
8. Parent_off gets no entries, and parent B sees only the entries for its own students. Marking read and unread works for each parent independently. Another parent's entry gives 404, and a non-boolean `read` gives 400.
9. A failure partway through confirmation leaves no partial state. Everything is in one transaction. Concurrent double confirmation yields exactly one attendance record.

## Assumptions
- Scan `state` values are `pending` and `completed`. The completed scan keeps its other fields.
- The inbox entry `id` is a random token. Entries are listed in rowid order.
- A guardian that does not exist is treated as `unauthorized_recipient`.
- The recipient string is a guardian id with no trimming.
- Guardian linkage is checked against the stored student id on the scan.
- The scan's tag must still map to the same student when it is re-checked.

## Open points
- The check order between recipient shape errors and `inactive_device` / `inactive_tag` on a pending scan. I have assumed that shape errors (400) come first, then activity, then recipient authorization.
- Whether `stale_reading` takes precedence over a replay conflict. It does not, because replays skip sequencing.
- Whether a pending scan's visibility in `GET /api/scans` should change after completion. I assume the scan stays listed as completed.
