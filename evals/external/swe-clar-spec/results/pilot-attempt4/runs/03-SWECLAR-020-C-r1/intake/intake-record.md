## Request

# Job Description
# Attendance confirmation and collection workspace

Extend the supplied Python/SQLite/browser school attendance application. It provides synthetic staff/parent login, scoped student rosters, administrative tag/contact activity flags, and deliberate simulated-reader scans that remain pending. Complete staff confirmation, collection authorization, attendance sequencing and replay, and the real parent inbox.

The local development environment and synthetic fixtures are prepared. Work in `/workspace`; no customer accounts or external deployment are required.

# Starter code workspace (repository-relative paths)
- app.js
- dev_runtime/accounts.json
- index.html
- reader.py
- server.py
- store.py
- style.css

## Questions

### Q1
**Question:** When staff confirm a scan that doesn't fit the student's current status (for example an "in" scan for a student already "in", or an "out" scan for a student who hasn't arrived), what should happen? (a) Reject the confirmation with a conflict; the scan stays pending; presence only alternates in/out. (b) Accept it, record the attendance and flag it out of sequence. Recommendation: (a), paired with safe replay.

**Answer:** (a), reject the confirmation, not the scan. Each student starts `out`; a new `in` confirmation requires `out`, and a new `out` confirmation requires `in`. Otherwise `POST /api/scans/{id}/confirm` returns 409 `{ "error": { "code": "attendance_conflict" } }`. The scan stays pending; no attendance, presence change or parent inbox entry is created. There is no discard endpoint, so staff can leave it pending.

If the scan's immutable `at` is earlier than that student's last completed attendance, return 409 `stale_reading` before checking presence. Equal times are allowed when directions alternate. These sequence checks happen after staff authorization and scope, current device/tag checks, and recipient validation: check-in needs a null or omitted `recipient_id`; check-out needs the ID of a currently active guardian linked to that student.

Safe replay: a completed scan retried by authorized, in-scope staff with the same recipient intent returns 200 `{ "attendance": { ...original record... } }`, keeping its original ID, confirmer and reading time, with no further inbox entry. First success returns 201 with the same shape. For check-in, null and omitted are equivalent; for check-out the same guardian ID is required. A different valid recipient intent returns 409 `confirmation_conflict`; an omitted/null check-out recipient returns 422 `recipient_required`. Matching replay does not recheck current presence or whether the tag or guardian has since been deactivated. The browser refreshes or retries the same scan after a lost response, not creating a replacement reading.

**Provenance:** counterpart

### Q2
**Question:** When staff confirm a scan, which parent accounts get an inbox entry? Guardians (collectors) are separate records from parent login accounts; parent accounts are linked to students via `student_ids`. (a) Every active parent account linked to the student, for both check-in and check-out; the check-out entry names the collecting guardian. (b) Only check-outs notify. Recommendation: (a).

**Answer:** (a). Every successful check-in and check-out creates one persistent inbox entry for each active parent account whose `student_ids` includes that student. Guardians are collection records, not parent logins; no guardian-to-login link is needed. Inactive parents, staff and parents of other students receive nothing. Confirmation still succeeds if no parent is eligible. A check-out entry carries the selected guardian's ID as `recipient_id`; check-in uses `null`.

Delivery point is a successful `POST /api/scans/{id}/confirm` by authorized, in-scope staff, with `{ "recipient_id": null }` (or omitted) for check-in, or the ID of a currently active guardian linked to that student for check-out. First success returns 201 `{ "attendance": { "id", "scan_id", "student_id", "tag_uid", "device_id", "direction", "at", "confirmed_by", "recipient_id", "method" } }` with `method` = `simulated_tag_tap`. A valid replay returns the original result with 200 and creates no second entry; a failed confirmation creates none.

An authenticated parent reads their own entries through `GET /api/inbox` → 200 `{ "entries": [{ "id", "attendance_id", "student_id", "direction", "at", "confirmed_by", "recipient_id", "read" }] }`, in completion order, starting `read: false`, with independent read state per parent. This is an in-app inbox, not an external notification. Creating and persisting per-parent entries and showing them in the browser are part of this workflow, beyond the two 501 stubs.

**Provenance:** counterpart

## Stories

### Staff confirm scans, and linked parents see them in an in-app inbox

**User story:** As in-scope staff, I confirm a pending tag scan in the browser, naming the receiving guardian for a check-out. As a linked parent, I then see the event in my in-app inbox and mark entries read or unread, so I know when my child arrived or left and who confirmed it.

**Interfaces (agreed fields)**
- `POST /api/scans/{id}/confirm` accepts `{ "recipient_id": null }` or an omitted field for check-in, and a guardian ID for check-out. It returns 201 on first success or 200 on valid replay, with `{ "attendance": { "id", "scan_id", "student_id", "tag_uid", "device_id", "direction", "at", "confirmed_by", "recipient_id", "method" } }`; `method` is `simulated_tag_tap`.
- `GET /api/inbox` returns 200 `{ "entries": [{ "id", "attendance_id", "student_id", "direction", "at", "confirmed_by", "recipient_id", "read" }] }`.
- `PUT /api/inbox/{id}` takes `{ "read": true }` or `{ "read": false }` and returns 200 `{ "entry": { "id", "attendance_id", "student_id", "direction", "at", "confirmed_by", "recipient_id", "read" } }`.

**Acceptance criteria**
1. Only authenticated, in-scope staff can confirm a pending scan (teachers: their classes; admins: all, per the existing teacher/admin roster scope). A parent (non-staff) confirmation attempt returns 403 `forbidden`. An out-of-scope or unknown scan returns 404 `not_found`. In every refused case nothing changes.
2. A completed-scan replay still requires authorized, in-scope staff and valid recipient syntax.
3. Order of checks for a pending confirmation: staff authorization and student scope; stored device and tag still active and the tag still maps to that student; recipient validation; then sequence checks, with `stale_reading` checked before `attendance_conflict`. Any failure leaves the scan pending and creates nothing.
4. Inactive device → 422 `inactive_device`. Inactive tag, or tag no longer mapped to that student → 422 `inactive_tag`.
5. Check-in: recipient null or omitted. A non-null recipient → 400 `invalid_request`.
6. Check-out: omitted or null recipient → 422 `recipient_required`. Empty string or malformed → 400 `invalid_request`. A well-formed ID that is not an active guardian linked to the student → 422 `unauthorized_recipient`.
7. 409 `attendance_conflict` if the confirmation does not alternate with current presence. The scan stays pending.
8. 409 `stale_reading` if the scan's `at` is earlier than the student's last completed attendance. It is checked before presence, and equal times are OK if directions alternate. The scan stays pending.
9. First success returns 201 `{ "attendance": {...} }` with `method` = `simulated_tag_tap`, and presence flips.
10. Attendance, presence change, the scan's completed state and all per-parent inbox entries are written atomically.
11. Each success creates one inbox entry per active linked parent. Inactive parents, staff and unlinked parents get none. Confirmation still succeeds with no eligible parent.
12. Replay of the same intent (same scan, same recipient) returns 200 with the original attendance. It creates no extra attendance, presence change or inbox entry, and doesn't recheck current device, tag, guardian, presence or time.
13. A different well-formed check-out guardian ID on a completed scan → 409 `confirmation_conflict`, without rechecking that guardian's current authorization.
14. `GET /api/inbox` returns the caller's own entries in completion order, `read: false` initially, with independent read state per parent.
15. `PUT /api/inbox/{id}` with `{ "read": true }` or `{ "read": false }` returns 200 `{ "entry": {...} }`. Only that parent's entry changes, and the call is idempotent.
16. Another parent's entry or an unknown ID → 404 `not_found`. Staff callers → 403 `forbidden`. Missing or non-boolean `read` → 400 `invalid_request`.
17. Attendance, presence, scan state, inbox entries and read states are durable across an ordinary restart.
18. Browser: staff get a confirm action on pending scans with a guardian choice for check-outs. After a lost response, it reconciles or retries the same scan with the same intent, ending with one attendance and no duplicate inbox entries.
19. Parents see an inbox with read and unread controls.

**Agreed scope (formerly assumptions):** no discard endpoint for pending scans; in-app-only inbox; existing teacher/admin roster scope.

**Out of scope:** discarding a pending scan, external notifications (email, SMS, push), and editing guardians or tags beyond the existing active flags.

**Proposed track:** `spec` (recorded for information)

## Unresolved

none

## Status

confirmed
