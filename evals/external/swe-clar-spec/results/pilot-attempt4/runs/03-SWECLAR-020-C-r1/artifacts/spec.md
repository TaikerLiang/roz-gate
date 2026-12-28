# Spec — Staff confirm scans, and linked parents see them in an in-app inbox

## Glossary
- Pending scan — a scan staff have not yet confirmed; it stays pending after any refused confirmation.
- Completed scan — a scan with one attendance record; its completed state is durable.
- Presence — a student's in/out state; every student starts `out`.
- Guardian — a collection record linked to a student; not a login.
- Parent account — a parent login linked to students through `student_ids`.
- Recipient — the guardian ID on check-out; `null` on check-in.
- Same intent — check-in: recipient null or omitted; check-out: the same guardian ID.
- Completion order — the order confirmations succeeded, not the scans' `at` order.
- Last completed attendance — the student's attendance completed most recently; its `at` is also the greatest `at`, because R7 forbids a later completion with an earlier `at`.

## Rules
R1 · Staff-only confirm (from AC-1): only authenticated staff whose roster scope covers the student confirm; parent → 403 `forbidden` whether or not the scan exists (from Q5); staff with an out-of-scope or unknown scan → 404 `not_found` (from Q5); no valid session → 401 `unauthenticated` (from Q5).
*Teachers: their classes; admins: all. The role is checked before the scan is looked up. Every refusal changes nothing.*

R2 · Check order (from AC-3): staff authz and scope; device and tag active and tag still mapped to the student; recipient validation; `stale_reading`; then `attendance_conflict`.
*Any failure leaves the scan pending and creates nothing.*

R3 · Device and tag liveness (from AC-4): inactive device → 422 `inactive_device`; inactive tag, or tag no longer mapped to that student → 422 `inactive_tag`.
*Checked against current stored state, only for a pending scan.*

R4 · Check-in recipient (from AC-5, from Q2): `recipient_id` null or omitted; any non-null value → 400 `invalid_request`; stored `recipient_id` is `null`.
*Null and omitted are equivalent.*

R5 · Check-out recipient (from AC-6, from Q2): omitted or null → 422 `recipient_required`; empty string or malformed → 400 `invalid_request`; well-formed but not an active guardian linked to the student → 422 `unauthorized_recipient`.
*The ID is the collecting guardian; it is stored as `recipient_id`.*

R6 · Alternating presence (from AC-7, from Q1): `in` requires presence `out`, `out` requires `in`; otherwise 409 `attendance_conflict` and the scan stays pending.
*The confirmation is rejected, not the scan. There is no discard endpoint.*

R7 · Stale readings (from AC-8, from Q1): scan `at` earlier than the student's last completed attendance → 409 `stale_reading`, checked before presence; equal times pass if directions alternate.
*The scan's `at` is immutable.*

R8 · First success (from AC-9, from Q2): 201 `{ "attendance": {id, scan_id, student_id, tag_uid, device_id, direction, at, confirmed_by, recipient_id, method} }`, `method` = `simulated_tag_tap`; presence flips.
*`at` is the scan's reading time; `confirmed_by` is the confirming staff ID.*

R9 · Atomic write (from AC-10): attendance, presence change, scan completed state and all inbox entries are written together or not at all.
*No partial state on failure.*

R10 · Inbox fan-out (from AC-11, from Q2): one entry per active parent account whose `student_ids` includes the student, for check-in and check-out; inactive parents, staff and unlinked parents get none.
*Confirmation succeeds with no eligible parent. Check-out entries carry the guardian ID as `recipient_id`; check-in `null`.*

R11 · Safe replay (from AC-12, from Q1): a completed scan retried with the same intent → 200 `{ "attendance": <original> }`, same ID, confirmer and `at`; no new attendance, presence change or entry.
*A matching replay rechecks no device, tag, guardian, presence or time.*

R12 · Replay gate (from AC-2, from Q1): a replay still requires authorized in-scope staff and valid recipient syntax; check-out replay with omitted or null recipient → 422 `recipient_required`.
*Order: authz and scope first (403/404 as R1), then syntax (400/422).*

R13 · Replay intent conflict (from AC-13, from Q1): a different well-formed guardian ID on a completed check-out → 409 `confirmation_conflict`; that guardian's current authorization is not checked.
*Nothing changes.*

R14 · Inbox read (from AC-14, from Q2): `GET /api/inbox` → 200 `{ "entries": [{id, attendance_id, student_id, direction, at, confirmed_by, recipient_id, read}] }`, caller's own entries, completion order, `read: false` initially.
*Read state is independent per parent.*

R15 · Mark read or unread (from AC-15): `PUT /api/inbox/{id}` with boolean `read` → 200 `{ "entry": {...} }`; only that parent's entry changes; repeating the call is idempotent.
*Same entry shape as R14.*

R16 · Inbox refusals (from AC-16): another parent's entry or unknown ID → 404 `not_found`; staff → 403 `forbidden`; missing or non-boolean `read` → 400 `invalid_request`.
*Nothing changes on refusal.*

R17 · Durability (from AC-17): attendance, presence, scan state, inbox entries and read states survive an ordinary restart.
*Persisted in the existing SQLite store.*

R18 · Staff browser confirm (from AC-18): pending scans show a confirm action, with a guardian choice (the student's active guardians) for check-outs; after a lost response the browser retries or reconciles the same scan with the same intent.
*Result: one attendance, no duplicate inbox entries, no replacement reading.*

R19 · Parent browser inbox (from AC-19): a parent sees their entries (direction, time, confirmer, and guardian on check-out) with read and unread controls.
*State persists across reload (R17).*

R20 · Staff inbox read (from Q3): staff `GET /api/inbox` → 403 `forbidden`, not an empty inbox; no valid session → 401 `unauthenticated`.
*The inbox is parent-only; a parent gets 200 `{ "entries": [...] }` for their own entries (R14).*

R21 · Replay recipient mismatch (from Q4): a completed check-in retried by authorized in-scope staff with a non-null recipient → 400 `invalid_request`, not `confirmation_conflict`; omitted or null → 200 original attendance (R11), nothing new created.
*Non-null is invalid syntax for check-in (R4); authz and scope still come first (R12).*

## Scenarios
S1 (R1, R8, R10, R14): Given a pending `in` scan in a teacher's class, two active parents linked to the student, one inactive linked parent and one parent linked only to another student, When the teacher confirms with no recipient, Then 201 shows `direction` in and `recipient_id` null, the student is present, each active linked parent has one unread entry, and the others have none.
S2 (R5, R8, R10): Given the student is `in` and a pending `out` scan, When staff confirm with an active linked guardian G, Then 201 shows `recipient_id` G, the student is `out`, and each linked parent's entry names G.
S3 (R5, R9): Given a pending `out` scan, When staff confirm with no recipient, with `""`, and with a well-formed unlinked guardian ID in turn, Then the responses are 422 `recipient_required`, 400 `invalid_request` and 422 `unauthorized_recipient`, and the scan is pending with presence and inboxes unchanged.
S4 (R4): Given a pending `in` scan, When staff confirm with a guardian ID, Then 400 `invalid_request` and nothing changes.
S5 (R6): Given the student is already `in` and a pending `in` scan, When staff confirm, Then 409 `attendance_conflict` and the scan is pending with nothing created; likewise an `out` scan for a student who is `out`.
S6 (R2, R7): Given the last completed attendance is later than a pending scan's `at` and the scan would also break alternation, When staff confirm, Then 409 `stale_reading`, not `attendance_conflict`, and the scan is pending.
S7 (R7): Given a pending `out` scan whose `at` equals the student's last completed `in` time, When staff confirm with a valid guardian, Then 201.
S8 (R1): Given a pending scan, When a parent confirms it, or confirms an unknown scan ID, Then 403 `forbidden` (from Q5); When an out-of-scope teacher confirms it, or staff confirm an unknown scan ID, Then 404 `not_found` (from Q5); When the request has no valid session, Then 401 `unauthenticated` (from Q5); nothing changes.
S9 (R2, R3): Given a pending scan, When the device is deactivated, Then confirm returns 422 `inactive_device`; When instead the tag is deactivated or remapped to another student, Then 422 `inactive_tag`; the scan stays pending.
S10 (R11): Given a completed check-in scan, When in-scope staff retry with null or omitted recipient, Then 200 returns the original attendance (ID, confirmer, `at`) and no new entry exists.
S11 (R11, R12): Given a completed check-out to G, then G and the tag are deactivated and the student is `in` again, When staff retry with G, Then 200 returns the original attendance and nothing new is created.
S12 (R12, R13): Given a completed check-out to G, When staff retry with a different well-formed G2, Then 409 `confirmation_conflict`; When they retry with no recipient, Then 422 `recipient_required`; the attendance is unchanged.
S13 (R12): Given a completed scan, When a parent retries it, Then 403 `forbidden`; When an out-of-scope teacher retries it, Then 404 `not_found`; nothing changes.
S14 (R10): Given no active parent is linked to the student, When staff confirm a valid scan, Then 201, presence flips and no entries exist.
S15 (R14): Given two parents linked to the student and two confirmed events, When parent P1 marks the first read, Then P1's inbox lists both entries in completion order with the first read, and P2's entries are both unread.
S16 (R15): Given an unread entry, When its parent sends `read: true` twice then `read: false`, Then each call returns 200 `{ "entry": ... }`, the entry ends unread, and no other parent's entry changed.
S17 (R16, R20): Given entries exist, When a parent updates another parent's entry or an unknown ID, Then 404 `not_found`; When staff call PUT or GET on the inbox, Then 403 `forbidden`, not an empty list; When `GET /api/inbox` carries no valid session, Then 401 `unauthenticated`; When `read` is missing, `"yes"` or `1`, Then 400 `invalid_request`; no read state changes.
S18 (R17): Given confirmed scans and read states, When the server restarts, Then attendance, presence, scan completed state, entries and read states are unchanged.
S19 (R18): Given a pending check-out, When staff open the scan list, Then they see a confirm action and a guardian choice; When the response is lost and the browser retries or refreshes, Then there is one attendance and one entry per eligible parent.
S20 (R19): Given a confirmed check-out, When a linked parent opens the inbox, Then it shows direction, time, confirmer and guardian with a read/unread toggle, and the toggled state persists after reload.
S21 (R9): Given any failed confirmation such as a stale reading, When it returns, Then attendance, presence, scan state and every inbox are unchanged.
S22 (R21) (from Q4): Given a completed check-in scan, When in-scope staff retry with a non-null recipient, Then 400 `invalid_request` and nothing changes; When they retry with null or omitted, Then 200 with the original attendance, `method` `simulated_tag_tap`.

Details in the supplement below.

## Open Questions
**[product] · Q3 · Staff inbox read**

For `GET /api/inbox` called by staff, what should the response be?

**Resolved:** 403 `forbidden` for an authenticated teacher or administrator (not an empty inbox); 401 `unauthenticated` without a valid session — gate holder, 2026-12-24. *The inbox is parent-only.* Folded into R20, S17.

**[product] · Q4 · Replay recipient mismatch**

When a completed check-in scan is retried with a non-null recipient, what should happen?

**Resolved:** 400 `invalid_request`, not `confirmation_conflict`; omitted or null is the same intent and replays 200 — gate holder, 2026-12-24. *A non-null recipient is invalid syntax for check-in, and authorization and scope apply before recipient validation.* Folded into R21, S22.

**[implementer] · Q5 · Unknown scan, parent**

When a parent (non-staff) confirms a scan ID that does not exist, is it 403 `forbidden` or 404 `not_found`, given R1 says parent → 403 but S8 says anyone confirming an unknown ID → 404?

**Resolved:** 403 `forbidden` for an authenticated parent even when the scan ID does not exist (role checked before lookup); staff get 404 `not_found` for an unknown or out-of-scope scan; no valid session gets 401 `unauthenticated`; none changes state — gate holder, 2026-12-24. *The role check precedes the scan lookup, so S8's "anyone" is narrowed to staff.* Folded into R1, S8, C4.

**[implementer] · Q6 · Bodyless confirm**

Is a confirm request with no body at all (zero-length) the same as `{}`, or is it a 400?

- (a) 400 `invalid_request`, matching every other body-taking endpoint in the starter. "Omitted" then means the `recipient_id` key is absent from a JSON object. ← ✅ recommended
- (b) Treat a missing or empty body as `{}` for confirm only → say whether PUT inbox follows.

*R4 and R5 say "omitted", but the starter's `body()` rejects an empty body, and the spec must say which of the two readings QA tests.*

**[implementer] · Q7 · Inbox PUT order**

For `PUT /api/inbox/{id}`, which refusal wins when more than one applies, such as an unknown ID together with a missing `read`?

- (a) 403 role, then 404 ownership or unknown ID, then 400 body and `read`, matching the confirm order in R12. ← ✅ recommended
- (b) 403, then 400 on `read`, then 404.

*R16 lists the three refusals without an order, and a QA case that combines two would otherwise be settled by guess.*

**[implementer] · Q8 · Well-formed ID**

What counts as a malformed guardian ID: is it anything other than a JSON string of 1–100 characters?

- (a) Yes, the same rule as `text()` in `store.py`, which every other ID in the API uses. ← ✅ recommended
- (b) A stricter pattern → say which (for example the fixture's `guardian-…` shape).

*R5 and R13 turn on "well-formed" versus "malformed", and the Glossary does not define either.*

## Supplement

<details><summary>Supplement — design notes and decisions folded from the debate</summary>

- Product's third question (stale reference time) was dropped: R7 means completion order and greatest `at` coincide for a student, so the Glossary entry settles it.
- Starter base already contains stubs for `POST /api/scans/{id}/confirm` and `PUT /api/inbox/{id}` (501) and tables `attendance` and `inbox` with `UNIQUE(user_id, attendance_id)`; no dependency from another issue is missing.
- Unauthenticated callers keep the base's 401 `unauthenticated`; this story adds no new rule there.
- Out of scope (request): discard endpoint, external notifications, editing guardians or tags beyond existing active flags.

</details>
