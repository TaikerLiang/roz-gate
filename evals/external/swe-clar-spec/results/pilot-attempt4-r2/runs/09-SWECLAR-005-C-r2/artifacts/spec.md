# Spec — Cycle journal: daily browser reminders, a complete phase timeline and working prompt rotation

## Issue

### Request

# Job Description
# Cycle journal

Please complete our browser journal for manually entered cycle dates. We want a useful phase timeline, rotating prompts and browser reminders. Keep the existing journal entry and storage workflow working.

The local development environment and synthetic fixtures are prepared. Work in `/workspace`; no customer accounts or external deployment are required.

# Starter code workspace (repository-relative paths)
- index.html
- src/app.js
- src/cycle-planner.js
- src/journal-store.js
- style.css
- sw.js

### Story 1: Cycle journal: daily browser reminders, a complete phase timeline and working prompt rotation

**User story:** As a person who enters my cycle dates by hand in the browser journal, I want a complete phase timeline, a daily prompt that rotates correctly, and an optional once-a-day reminder that can arrive while the journal page is open (including when I open it after today's due time), so that I get each day's prompt without having to look for it.

**Acceptance criteria**

Timeline
- [ ] The existing timeline view shows the whole cycle that contains today. This includes the case where today is before the stored period start.
- [ ] It has one dated entry per day, on UTC calendar days, and it marks the correct current phase.
- [ ] Phase lengths are:
  - menstrual = periodLength
  - ovulatory = 2
  - the remainder, cycleLength - periodLength - 2, split between follicular (floor of half) and luteal (the rest)
- [ ] The phase order is menstrual, follicular, ovulatory, luteal.
- [ ] Editing the stored period start corrects the timeline and the current phase.
- [ ] The displayed plan refreshes after UTC midnight while the page stays open.

Prompt rotation
- [ ] The prompt index is `((seed + epochDay) % n + n) % n`, where n is the size of the current phase's pool.
- [ ] epochDay is the number of UTC days since 1970-01-01, and an omitted seed is 0.
- [ ] The selected string is used literally, and the page and the notification show the same text.
- [ ] An empty pool means no prompt and no reminder.

Reminders
- [ ] Reminders are off by default.
- [ ] `enable-notifications` requests permission.
- [ ] `reminders-enabled` is a separate setting.
- [ ] `reminder-time` is a UTC time.
- [ ] While the page is open, eligibility is checked at least once per second.
- [ ] A reminder is sent only when all of these hold:
  - the page is open at or after today's UTC reminder time
  - reminders are enabled for the active journal
  - permission is granted
  - today is not in `notifiedDays`
  - today's phase has a prompt
- [ ] If the page opens at or after the reminder time, it sends one catch-up for today only. It never sends for earlier days.
- [ ] The next UTC date becomes eligible at its own due time.
- [ ] The reminder goes through the service worker with these fields:
  - title `Cycle Calendar reminder`
  - body: the selected prompt
  - tag `cycle:<profileId>:<UTC-date>`
  - data `{profileId, date, phase}`
- [ ] Delivery is recorded only after the service-worker notification succeeds. The date is added to that journal's `notifiedDays` and shown in `reminder-history`.
- [ ] Nothing is recorded on denial, failure or no prompt, so a later attempt may still send.
- [ ] No second reminder goes out for the same date after a reload, a dismissal, a settings change or a journal switch.
- [ ] Each journal keeps its own independent history.

Invalid input
- [ ] Planner validation stays strict and throws `Error('invalid_input')`.
- [ ] An invalid settings submission shows `invalid_input`.
- [ ] It does not change stored settings or the displayed results.
- [ ] The values the user entered stay in the form so they can correct them.

Existing behaviour
- [ ] Journal create, select, save, storage and the date-correction workflow keep working.

**Out of scope:** multiple actual period starts, server push or closed-page wake, and replaying missed days.

## Rules

R1 · Whole-cycle timeline (from AC-1)
*The timeline shows every day of the one cycle that contains today, not a partial window.*

R2 · Cycle containing today (from AC-1)
*Cycles are projected from the stored start in steps of cycleLength, backward and forward; before the stored start, the projected earlier cycle is shown with entries dated before the stored start.*

R3 · UTC daily entries (from AC-2)
*Exactly one dated entry per UTC calendar day, numbered 1..cycleLength, each with its phase.*

R4 · Phase lengths (from AC-3)
*menstrual = periodLength; ovulatory = 2; remainder = cycleLength - periodLength - 2, follicular = floor(remainder/2), luteal = the rest.*

R5 · Phase order (from AC-4)
*Entries run menstrual, follicular, ovulatory, luteal, in that order, within the cycle.*

R6 · Current-day marker (from AC-2)
*Exactly one entry, today's UTC date, is marked current, and the current phase shown is that entry's phase.*

R7 · Start correction (from AC-5)
*Saving a different valid period start recomputes cycle start, timeline, current day and current phase.*

R8 · Midnight refresh (from AC-6)
*Crossing UTC midnight with the page open updates the date, timeline, marked entry, current day/phase and prompt without a reload.*

R9 · Rotation index (from AC-7)
*Prompt = pool[((seed + epochDay) % n + n) % n], n = size of the current phase's pool; negative seeds stay in range.*

R10 · epochDay and seed (from AC-8)
*epochDay = UTC days since 1970-01-01; an omitted seed is 0.*

R11 · Literal prompt (from AC-9)
*The chosen string is shown and notified as exact text; markup characters are never interpreted, and page and notification show the same string.*

R12 · Empty pool (from AC-10, Q8)
*An empty pool for the current phase (including null or omitted `promptPools`, or a missing phase array) shows "No prompt for this phase", sends no reminder and records nothing.*

R13 · Reminders default off (from AC-11)
*A new journal has reminders-enabled unchecked, and nothing is ever sent while it is off.*

R14 · Permission is separate (from AC-12, AC-13)
*Activating enable-notifications requests permission and shows its state; reminders-enabled is a separate saved setting and neither changes the other. Saving settings never prompts for permission.*

R15 · Reminder time is UTC (from AC-14)
*Due time = today's UTC date at reminder-time interpreted as UTC.*

R16 · Per-second check (from AC-15, Q1)
*While the page is open (a hidden tab counts), eligibility is checked at least once per second, so a send occurs within one second of becoming eligible.*

R17 · Eligibility (from AC-16)
*Send only when: page open at/after due time; reminders enabled for the active journal; permission granted; today not in that journal's notifiedDays; today's phase has a prompt.*

R18 · One catch-up (from AC-17, Q1, Q5)
*Opening or loading the page at/after due time with today undelivered sends exactly one reminder for today; earlier dates are never sent.*

R19 · Own due time (from AC-18)
*Each new UTC date becomes eligible only at its own due time, not at 00:00.*

R20 · Notification payload (from AC-19)
*Sent via the service worker: title `Cycle Calendar reminder`, body the selected prompt, tag `cycle:<profileId>:<UTC-date>`, data `{profileId, date, phase}`.*

R21 · Record on success (from AC-20)
*Only after the service-worker notification succeeds is the date added to that journal's notifiedDays and shown in reminder-history.*

R22 · No record otherwise (from AC-21, Q6)
*Denial, undecided permission, send failure, unavailable service worker or no prompt record nothing, so a later attempt the same day may still send; after a failed or timed-out attempt that journal's date waits 5 seconds before retry, and the wait never delays a first attempt.*

R23 · No duplicates (from AC-22, Q1)
*A date already in notifiedDays is never sent again after reload, dismissal, any settings change (including reminder time) or journal switch.*

R24 · Independent journals (from AC-23)
*Each journal has its own notifiedDays and history; only the active journal sends, and delivery for one never marks another.*

R25 · Closed page silent (assumed)
*A closed page sends nothing; no server push, no background wake.*

R26 · History is dates only (assumed)
*reminder-history lists UTC dates only, with no delivery times.*

R27 · Strict planner validation (from AC-24, Q8)
*Invalid planner input throws `Error('invalid_input')`; validation is not loosened. Omitted or null `promptPools` and a missing phase array mean empty pools; any other invalid pool value is rejected.*

R28 · Invalid submit rejected (from AC-25, AC-26)
*An invalid settings submission shows `invalid_input` and leaves stored settings, timeline, phase and prompt unchanged.*

R29 · Form values retained (from AC-27)
*After a rejected submission the user's typed values remain in the form.*

R30 · Existing workflow intact (from AC-28)
*Journal create, select, save and reload keep working, and journals and settings persist across reload.*

R31 · Corrupt store loads empty (from Q7)
*Absent or malformed stored journals load as an empty journal list with no backup kept; creating a valid journal then succeeds and repairs the stored value.*

## Scenarios

**S1 · Timeline shows whole current cycle** (R1, R3–R6)
Given start 2026-12-01, cycle 28, period 5, today 2026-12-10 UTC. When the journal is shown. Then 28 entries 12-01..12-28 appear; menstrual 5, follicular 10, ovulatory 2, luteal 11 in that order; 12-10 is marked current with its phase.

**S2 · Odd remainder** (R4)
Given period 5. When cycle is 29 then follicular 11, luteal 11; when cycle is 30 then follicular 11, luteal 12.

**S3 · Today before stored start** (R1, R2, R6)
Given start 2026-12-20, today 2026-12-15. When shown. Then the full cycle containing today appears, including entries dated before the stored start, with today marked.

**S4 · Correcting period start** (R7)
Given start 2026-12-01. When the user saves 2026-12-05. Then timeline, cycle start, current day and phase reflect the new start.

**S5 · UTC midnight refresh** (R8)
Given the page open at 23:59:59 UTC. When the clock reaches 00:00:00 UTC next day. Then date, current day/phase, prompt and marked entry move without reload.

**S6 · Rotation** (R9, R10)
Given a 3-prompt pool and seed 2. When shown on day D. Then pool[((2+D)%3+3)%3] appears; the next day shows the next prompt, wrapping; a negative seed stays in range; an omitted seed behaves as 0.

**S7 · Literal prompt** (R11)
Given a prompt containing markup characters. When shown and notified. Then the page shows the exact text and the notification body is the same string.

**S8 · Empty pool** (R12, R22)
Given an empty pool for today's phase. When the page is shown and due time passes. Then it shows "No prompt for this phase", no reminder is sent, history gains nothing; on a later date whose phase has a prompt, that date is eligible at its due time.

**S9 · Default off** (R13)
Given a new journal. When created. Then reminders-enabled is unchecked, and nothing is sent after the due time even with permission granted.

**S10 · Permission separate** (R14)
Given reminders-enabled unchecked. When the user checks it and saves. Then no permission prompt appears. When the user activates enable-notifications. Then permission is requested, its state is shown, and the reminders-enabled setting is unchanged by the result.

**S11 · On-time reminder** (R15–R17, R20, R21)
Given enabled, permission granted, page open, due 08:00 UTC, today undelivered. When 08:00 UTC arrives. Then within one second one notification appears with title `Cycle Calendar reminder`, body the prompt, tag `cycle:<profileId>:<UTC-date>`, data `{profileId, date, phase}`; the date appears in reminder-history only after it succeeded.

**S12 · Catch-up** (R18)
Given enabled, granted, due 08:00, today undelivered. When the page is opened at 14:00. Then exactly one notification for today appears immediately and none for earlier dates.

**S13 · Before due time** (R17, R18)
Given the page opened at 07:00 with due 08:00. When time passes. Then nothing is sent until 08:00, then exactly one.

**S14 · Next date own due time** (R19)
Given today delivered and the page open across midnight. When 00:00 UTC passes. Then nothing is sent; exactly one is sent at the new date's due time.

**S15 · No duplicate** (R23)
Given today's date in history. When the page is reloaded, a notification dismissed, any setting changed (including a later reminder time), or journal switched away and back. Then no second reminder for that date appears.

**S16 · Denied or undecided** (R22, R17)
Given permission denied or undecided and past due. When time passes. Then nothing is sent or recorded. When permission is later granted that day with the page open. Then one catch-up is sent.

**S17 · Delivery failure** (R22, R21)
Given a failing or unavailable service-worker notification. When a reminder is attempted. Then nothing is recorded; no retry for that date occurs within 5 seconds of the failure (from Q6); a later attempt may send, and the date is recorded only after a success.

**S18 · Independent journals** (R24, R17)
Given journal A delivered today, and journal B enabled, undelivered, past due. When B is selected. Then B sends once and appears only in B's history; A's history is unchanged; only the active journal sends.

**S19 · Invalid settings** (R27–R29)
Given valid stored settings. When the user submits an invalid cycle length, a period length too long, an empty required field, malformed prompt JSON or a bad reminder time. Then `invalid_input` is shown; stored settings, timeline, phase and prompt are unchanged; the typed values remain in the form.

**S20 · Existing workflow** (R30)
Given the app. When a journal is created, selected, valid settings saved and the page reloaded. Then all work and persist across reload.

## Open Questions

**[implementer] · Q6 · Retry cooldown**

After a failed or timed-out send, how soon may the same date be retried?

**Resolved:** Wait 5 seconds after a failed or timed-out attempt before retrying that journal's date; the cooldown never delays the first eligible attempt (including at page open or when reminders are enabled at or after due time), and the date is recorded only after success and never delivered twice. Holder: counterpart, 2026-12-28. Rationale: it bounds `showNotification` calls on a failing service worker without delaying any first delivery. Folded into R22, S17, G12, G14, C5, C12, § 5 (S17 row).

**[implementer] · Q7 · Corrupt store**

When the stored journals fail validation, should the page keep a backup before starting empty?

**Resolved:** (a) Absent or malformed stored journals load as an empty journal list, no `cycle-journals.corrupt` backup is written, and creating a valid journal repairs the stored value. Holder: counterpart, 2026-12-28. Rationale: a backup is not needed for this story, but corrupt storage must never prevent someone from creating a new journal. Folded into R31, G21, C2, C4, § 5 (control points).

**[implementer] · Q8 · Null prompt pools**

Should `promptPools: null` be rejected by the planner?

**Resolved:** (a) `promptPools: null` is valid and means empty pools, as does omitting it, and a missing phase array is empty; other invalid pool values still throw `Error('invalid_input')`, and an empty pool for the current phase shows the existing no-prompt message with no reminder and nothing recorded. Holder: counterpart, 2026-12-28. Rationale: null and omitted pools carry the same meaning as empty pools, so only genuinely malformed pool values are errors. Folded into R12, R27, G8, G18, C2.

## Glossary

- Due time — today's UTC date combined with reminder-time read as UTC.
- Page open — loaded in a browser tab; a hidden tab counts.
- Delivered — the service-worker notification succeeded and the date is in that journal's notifiedDays.
- Eligible — all five conditions of R17 hold.
- Active journal — the journal selected in profile-select.
- Cycle that contains today — the cycle window projected from the stored start in cycleLength steps, backward and forward, that includes today's UTC date.
- Current phase — the phase of today's UTC entry.
- epochDay — whole UTC days since 1970-01-01.

Details in the supplement below.

## Supplement

<details><summary>Supplement — out of scope, starter-code observations</summary>

**Out of scope:** multiple actual period starts; server push or closed-page wake; replaying missed days. Technical debt: none accepted.

**Starter-code observations** (pre-existing reality, not requirements): `phaseLengths` splits the remainder into thirds rather than R4's rule, and `selectPrompt` returns `pool[0]` regardless of the computed index (measured, 2026-12-28, read of src/cycle-planner.js, em only, not executed). `src/app.js` ends with a placeholder comment where delivery is to be implemented (measured, 2026-12-28, read of src/app.js). The base has no dependency missing from another issue.

**Numbering note:** AC-<j> counts Story 1's criteria in order: Timeline 1-6, Prompt rotation 7-10, Reminders 11-23, Invalid input 24-27, Existing behaviour 28.

</details>
