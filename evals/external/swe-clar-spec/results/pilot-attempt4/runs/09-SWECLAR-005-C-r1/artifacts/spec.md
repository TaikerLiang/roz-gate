# Spec: Cycle journal — rotating prompts, phase timeline, in-page reminders

## Problem

Journal users who enter cycle dates by hand get no usable phase timeline, a daily prompt that does not rotate, and no reminder. Success: the timeline, prompt and reminder behave exactly as the rules below state, at most one reminder is delivered per journal per UTC date, and the existing journal workflow is unchanged (R19).

## Rules

**R1 · UTC throughout** (assumed)
*Reminder time, "today", timeline dates and epoch days are all UTC; local timezone is out of scope.*

**R2 · Deterministic daily prompt** (from AC-1)
*Prompt = current-phase pool entry at `((seed + epochDay) % n + n) % n`, default seed 0, text literal; same inputs give the same prompt, and consecutive days advance the index within an unchanged pool of more than one entry.*

**R3 · No prompt fallback** (from AC-2)
*An absent or empty pool for the current phase gives no prompt; the page may show `No prompt for this phase`, and no other phase's pool is used.*

**R4 · Cycle window** (from AC-3)
*The timeline is the whole cycle containing today (`asOf`), including when today precedes `periodStart`: start = `periodStart + floor((asOf - periodStart) / cycleLength) × cycleLength` days, length = `cycleLength` days.*

**R5 · Current cycle only** (assumed)
*No past or future cycles are shown.*

**R6 · Phase allocation** (from AC-4)
*`periodLength` menstrual days, then `floor((cycleLength - periodLength - 2) / 2)` follicular, 2 ovulatory, remaining luteal.*

**R7 · Timeline entries** (from AC-5)
*One chronological `{day, date, phase}` entry per day, each carrying `data-day`, `data-date`, `data-phase`; today's entry alone has `aria-current="date"`.*

**R8 · Live refresh, no migration** (from AC-6)
*Existing journals work with no migration step; changes to dates, `periodLength`, cycle length, `seed` or `promptPools` refresh the timeline and displayed prompt.*

**R9 · Midnight rollover** (from AC-7)
*With the page open, the displayed date, timeline, current-day marker and prompt refresh after UTC midnight.*

**R10 · Open-page explanation** (from Q1)
*The page states that reminders only work while it is open; wording and layout are design choices.*

**R11 · Eligibility conditions** (from Q1)
*A reminder is sent only when the journal is active, `remindersEnabled`, permission is granted, today's UTC date is not delivered for it, and the page is open at or after `reminderTime` (UTC).*

**R12 · Prompt delivery check** (from Q1)
*Eligibility is checked at least once a second; when eligible with a prompt and a working send, the reminder goes promptly, including after opening the page or enabling reminders past the due time.*

**R13 · Today-only catch-up** (from Q1)
*Only today's reminder is caught up, once, with today's current-phase prompt; earlier missed days are never sent.*

**R14 · Delivery channel** (from Q1)
*Sent via the registered service worker's `showNotification`: title `Cycle Calendar reminder`, body the literal prompt, tag `cycle:<profileId>:<UTC-date>`, data `{profileId, date, phase}`.*

**R15 · Record after success** (from Q1)
*The UTC date joins that journal's `notifiedDays` and appears in `reminder-history` only after `showNotification` succeeds.*

**R16 · Failure keeps today open** (from Q1)
*With no prompt, denied permission or a failed send nothing is recorded and today stays eligible; a later grant, added prompt or retry delivers.*

**R17 · At most once** (from AC-15)
*Per journal and UTC date, never a second reminder after dismissal, reload, journal switch, settings change (including reminder time) or across open tabs; how is for the technical spec.*

**R18 · Per-journal history** (from Q1)
*Each journal has its own history; disabling reminders stops sends and keeps the history.*

**R19 · Existing workflow unchanged** (from AC-17)
*Journal creation, switching, settings save, validation (`invalid_input`) and storage behave as before, including treating unreadable stored data as an empty store.*

**R20 · Blocked-reminder notice** (from Q5)
*When the active journal has reminders enabled, is past its due time, has a prompt and today undelivered, but permission is not granted (denied or not asked) or the last send failed, the reminder area shows a short non-blocking status; wording is a design choice.*

**R21 · Notice follows the condition** (from Q5)
*The status clears or changes as soon as the condition does (delivered, disabled, permission granted, send works, new UTC day before due time); a blocked state never adds the date to `notifiedDays` or history, and today stays eligible (R15, R16).*

**R22 · History newest first** (from Q6)
*`reminder-history` lists a journal's delivered dates newest first; display only, stored `notifiedDays` order and contents are unchanged.*
*A date appears only after its notification succeeds (R15).*

## Glossary

- Active journal — the journal selected in the page's journal selector.
- Delivered — `showNotification` succeeded for that journal and UTC date and the date is in its `notifiedDays`.
- Eligible — every condition of R11 holds, a prompt exists (R3) and nothing is delivered for today.
- Due time — `reminderTime` on today's UTC date.

## Scenarios

### Daily prompt

**S1 · Prompt rotates day to day (happy)**
- Given journal "A" with seed 0 and a luteal pool of three distinct prompts, and today is a luteal day
- When the user opens the page on that day and again, with the phase unchanged, on the next UTC day
- Then the daily prompt shown is the pool entry at `((seed + epochDay) % 3 + 3) % 3` each day, and the second day shows the next entry in the pool, wrapping from the last to the first
- Rules: R2, R1

**S2 · Same inputs, same prompt (happy)**
- Given a journal with fixed seed, pools and phase
- When the user reloads the page several times on the same UTC date, or opens a second tab
- Then every view shows the identical prompt, with its text exactly as entered (spaces, punctuation and case preserved)
- Rules: R2

**S3 · Negative seed and large epoch day (edge)**
- Given a journal with seed -5 and a pool of 4 entries
- When the page shows the prompt
- Then the index is never negative and never outside the pool; the prompt is one of the four entries
- Rules: R2

**S4 · Duplicate strings in a pool (edge)**
- Given a phase pool whose entries are "Breathe", "Breathe", "Write"
- When two consecutive UTC days select index 0 then index 1
- Then the page may show "Breathe" on both days; no error appears and the text is shown literally
- Rules: R2

**S5 · Prompt comes only from the current phase (edge)**
- Given a journal whose follicular pool has entries and whose luteal pool is empty
- When today falls in the luteal phase
- Then no follicular entry is shown
- Rules: R2, R3

**S6 · Empty or missing pool (failure)**
- Given the current phase has no pool, or an empty pool
- When the page is displayed
- Then the daily prompt area reads `No prompt for this phase` and no error appears
- Rules: R3

**S7 · Prompt edits refresh the display (happy)**
- Given journal "A" showing a prompt
- When the user changes the seed or the prompt pools and saves
- Then the displayed prompt updates at once to the entry that the new seed or pools select for today
- Rules: R8

### Phase timeline

**S8 · Timeline for a typical cycle (happy)**
- Given periodStart 2026-12-01, cycle length 28, period length 5, today 2026-12-10
- When the user views the page
- Then the timeline lists 28 entries in date order, days 1 to 28, from 2026-12-01 to 2026-12-28, with 5 menstrual, 10 follicular, 2 ovulatory and 11 luteal days, and each entry shows its day, date and phase
- Rules: R4, R5, R6, R7

**S9 · Today is marked (happy)**
- Given the timeline in S8
- When the user looks at the entry dated today
- Then exactly that entry is marked as the current date, and no other entry is
- Rules: R7

**S10 · Today is before the period start (edge)**
- Given periodStart 2026-12-20, cycle length 28, today 2026-12-10
- When the user views the page
- Then the timeline shows the cycle that contains today, starting 2026-11-22 and ending 2026-12-19, with today's entry marked; no future cycle is shown
- Rules: R4, R5

**S11 · Today is in a later cycle (edge)**
- Given periodStart 2026-01-01, cycle length 30, today 2026-12-10
- When the user views the page
- Then the timeline is only the cycle that contains 2026-12-10; earlier and later cycles are not shown
- Rules: R4, R5

**S12 · Boundary lengths (edge)**
- Given the smallest allowed cycle (8 days, period 1) and a larger one (60 days, period 54)
- When each is displayed
- Then the number of entries equals the cycle length, there are always exactly 2 ovulatory days, and no phase has a negative length
- Rules: R4, R6

**S13 · Existing journal needs no migration (happy)**
- Given a journal saved before this change, with its existing settings and history
- When the user opens the page
- Then its timeline, prompt and history appear straight away, with no prompt to convert or re-enter data
- Rules: R8, R19

**S14 · Settings changes refresh the timeline (happy)**
- Given journal "A" showing a 28-day timeline
- When the user changes period start, cycle length or period length and saves with valid values
- Then the timeline, current phase, cycle start and prompt update to match without a reload
- Rules: R8

**S15 · Invalid settings leave the view unchanged (failure)**
- Given journal "A" showing a timeline
- When the user saves a cycle length of 7, or a period length above cycle length minus 6, or malformed pool JSON
- Then the page reports `invalid_input`, and the timeline, prompt and stored settings stay as they were
- Rules: R19

**S16 · UTC midnight rolls over (happy)**
- Given the page stays open across 00:00 UTC
- When the date changes
- Then the displayed date, the current-day marker, the current phase and the prompt update without a reload; a new cycle appears if the new day starts one
- Rules: R9

### Reminder explanation and eligibility

**S17 · Page explains the limitation (happy)**
- Given any journal is active
- When the user views the reminder settings
- Then the page states that reminders only work while the page is open
- Rules: R10

**S18 · Reminder is sent when due (happy)**
- Given the active journal has reminders enabled, permission granted, a prompt available for today, reminder time 08:00 UTC and today not delivered
- When the page is open and the UTC clock reaches 08:00
- Then within about a second one notification appears with title `Cycle Calendar reminder`, body equal to today's prompt exactly, and the date appears in the reminder history
- Rules: R11, R12, R14, R15

**S19 · Page opened after the due time (happy)**
- Given the same journal as S18, nothing delivered today, and the page was closed at 08:00
- When the user opens the page at 14:30 UTC
- Then the reminder for today arrives promptly after the page loads, carrying today's prompt, and today's date appears in the history
- Rules: R12, R13

**S20 · Enabling after the due time (edge)**
- Given the journal has reminders off, permission granted, reminder time 08:00 and the clock reads 14:30 UTC
- When the user turns reminders on and saves
- Then today's reminder is delivered promptly, once
- Rules: R12, R13

**S21 · Granting permission after the due time (edge)**
- Given reminders are enabled, a prompt exists, it is past the due time and permission is not yet granted
- When the user grants permission
- Then today's reminder is delivered promptly
- Rules: R11, R12, R16

**S22 · Missed days are not replayed (edge)**
- Given the page was closed for three days and the journal has no history for them
- When the user opens the page after the due time
- Then exactly one notification appears, for today; the history gains only today's date
- Rules: R13

**S23 · Before the due time nothing is sent (edge)**
- Given everything else eligible and reminder time 20:00 UTC
- When the page is open at 09:00 UTC
- Then no notification appears and the history is unchanged
- Rules: R11

**S24 · Reminders disabled (edge)**
- Given the journal has reminders disabled and it is past the due time
- When the page is open
- Then no notification appears
- Rules: R11, R18

**S25 · Only the active journal sends (edge)**
- Given journals "A" and "B" both with reminders enabled and past the due time, "A" active and delivered, "B" not
- When the user keeps "A" active
- Then nothing is sent for "B"; when the user switches to "B", today's reminder for "B" is delivered promptly with "B" tag and data
- Rules: R11, R12, R14, R17

**S26 · Changing the reminder time after the time has passed (edge)**
- Given today is already delivered for the journal
- When the user moves the reminder time later in the day, or earlier, and saves
- Then no second notification is sent for today
- Rules: R17

**S27 · Reminder time moved earlier before delivery (edge)**
- Given today is not yet delivered, reminder time 20:00 and the clock reads 15:00 UTC
- When the user saves reminder time 09:00
- Then today's reminder is delivered promptly
- Rules: R11, R12

### Reminder delivery and history

**S28 · Notification contents (happy)**
- Given a delivered reminder on 2026-12-10 for journal with id P in the luteal phase
- When the user inspects the notification the browser shows
- Then title is `Cycle Calendar reminder`, body is the prompt with its text unaltered, tag is `cycle:P:2026-12-10`, and its data is `{profileId: P, date: 2026-12-10, phase: luteal}`
- Rules: R14

**S29 · History only after success (happy)**
- Given an eligible journal
- When the notification is shown successfully
- Then the date appears in that journal's reminder history and is still there after reloading
- Rules: R15

**S30 · No prompt, no reminder (failure)**
- Given an eligible journal whose current phase has no prompt
- When the due time passes
- Then no notification appears, the history is unchanged, and the page shows `No prompt for this phase`
- Rules: R16, R3

**S31 · Late prompt delivers (edge)**
- Given the situation in S30
- When the user adds a prompt for the current phase and saves, still on the same UTC date
- Then today's reminder is delivered promptly
- Rules: R16

**S32 · Permission denied (failure)**
- Given reminders are enabled and the browser permission is denied
- When the due time passes
- Then no notification appears, the history is unchanged, the page shows the permission as denied, the reminder area shows the blocked-reminder status, and the date is not consumed
- Rules: R11, R16, R20

**S33 · Notification cannot be shown (failure)**
- Given an eligible journal, and the service worker is unavailable or the browser refuses to show the notification
- When delivery is attempted
- Then the history gains nothing, the reminder area shows the blocked-reminder status; when the problem clears the same day, the next check delivers today's reminder, once, and the status goes away
- Rules: R15, R16, R20, R21

**S34 · No duplicates after closing the notification (edge)**
- Given today's reminder was delivered
- When the user dismisses the notification
- Then no further reminder for that journal and date appears
- Rules: R17

**S35 · No duplicates after reload or switching (edge)**
- Given today's reminder was delivered for journal "A"
- When the user reloads the page, switches to "B" and back to "A", or edits and saves settings
- Then no second notification appears for "A" on that date
- Rules: R17

**S36 · Two tabs open (edge)**
- Given the same browser has two tabs open on the page, one journal eligible and due
- When the due time passes, or both tabs are opened after it
- Then exactly one notification appears for that journal and date
- Rules: R17

**S37 · Next day delivers again (happy)**
- Given today's reminder was delivered
- When the next UTC day reaches the due time with the page open
- Then a new reminder for the new date, with that day's prompt, is delivered, and the history lists both dates
- Rules: R9, R11, R12, R17

**S38 · Disabling keeps history (happy)**
- Given a journal with two dates in its history
- When the user disables reminders and saves, and later enables them again on a day already delivered
- Then the two dates stay listed throughout, nothing is sent while disabled, and re-enabling on an already delivered day sends nothing
- Rules: R18, R17

**S39 · Histories are separate (happy)**
- Given journals "A" and "B" with different delivered dates
- When the user switches between them
- Then each shows only its own history
- Rules: R18

**S46 · History lists newest first (happy)** (from Q6)
- Given a journal whose history holds delivered dates 2026-12-08 and 2026-12-09, and today 2026-12-10 is not yet delivered
- When today's reminder is delivered and the user views the reminder history, then reloads the page
- Then the history lists 2026-12-10, 2026-12-09, 2026-12-08 in that order both times, and a date whose send failed is not listed
- Rules: R22, R15

**S47 · Two tabs without Web Locks (edge)** (from Q7)
- Given a browser context without Web Locks, two tabs open on the page, one journal eligible and due, permission granted and sending working
- When the due time passes, or both tabs are opened after it
- Then exactly one notification appears for that journal and date, the date is in the history once, and no blocked-reminder status or error message appears because of the missing facility (from Q9)
- Rules: R17, R12, R20

### Blocked-reminder notice

**S42 · Permission not asked shows the notice (failure)** (from Q5)
- Given reminders are enabled, a prompt exists, it is past the due time, today is not delivered, and permission has not been asked
- When the user views the reminder area
- Then a short non-blocking status says reminders are on but cannot be sent, the history is unchanged, and the page remains usable
- Rules: R20

**S43 · Notice clears after grant (happy)** (from Q5)
- Given the state of S42 or S32 with the status showing
- When the user grants permission and the reminder is delivered
- Then the status disappears or no longer reports a block, and today's date appears in the history once
- Rules: R20, R21, R15

**S44 · No notice when nothing is blocked (edge)** (from Q5)
- Given permission is denied, and either reminders are disabled, or the time is before the due time, or today is already delivered, or the phase has no prompt
- When the user views the reminder area
- Then no blocked-reminder status appears (the no-prompt case shows `No prompt for this phase` only)
- Rules: R20, R21

**S45 · Notice resets on a new day (edge)** (from Q5)
- Given the status is showing for today and permission is still denied
- When UTC midnight passes and the new day is before the due time
- Then the status is gone until the new day's due time passes, and then it appears again; no date was recorded in between
- Rules: R21, R9

### Regression

**S40 · Journal workflow unchanged (happy)**
- Given the existing journal features
- When the user creates a journal with a label of 1 to 60 characters, switches journals, and saves valid settings
- Then each action succeeds with the same feedback and persisted result as before; a blank or over-long label is still rejected with `invalid_input`, and the data survives a reload
- Rules: R19

**S41 · Unreadable stored data (failure)**
- Given the stored journal data is corrupt or fails validation
- When the user opens the page
- Then the page starts with no journals, as before, and no reminder is sent
- Rules: R19

## Open Questions

**[product] · Q5 · Blocked-reminder notice**

When reminders are enabled and due but cannot be sent (permission denied or not yet asked, or the send failed), should the page say so?

**Resolved:** (a) show a short non-blocking status in the reminder area while blocked, updated or cleared when the condition changes; nothing is recorded unless `showNotification` succeeds. Counterpart, 2026-12-28. *Rationale: a user who enabled reminders and gets nothing otherwise cannot tell a block from a broken feature.* Folded into R20, R21, S32, S33, S42–S45.

**[product] · Q6 · History order**

In what order should `reminder-history` list the delivered dates?

**Resolved:** (b) newest delivered date first; display only, each journal's `notifiedDays` storage order stays intact, and a date is shown only after its notification succeeds. Counterpart, 2026-12-28. *Rationale: a daily habit grows the history without bound, and users want the latest reminder without scrolling.* Folded into R22, S46.

**[implementer] · Q7 · No Web Locks**

What should a browser or context without `navigator.locks` do about reminders?

**Resolved:** neither option: such a context still delivers reminders, through a cross-tab-atomic mechanism chosen in the technical spec (not a non-atomic `localStorage` claim); at most one delivery per journal per UTC date holds across tabs, and a date is recorded only after the registered service worker's `showNotification` succeeds. Counterpart, 2026-12-28. *Rationale: disabling reminders would punish those users needlessly, and a non-atomic claim would break the at-most-once rule.* Folded into G3, G4, C2, C3, C7, C8, S47 (technical-spec.md §1–§4).

**[implementer] · Q8 · Crash between send and record**

Do we accept one possible extra reminder if a tab dies after `showNotification` succeeds and before the date is written?

- (a) Accept it. The tag check covers it unless the user already dismissed the notification in that tiny gap. ← ✅ recommended
- (b) Write a claim before sending. That never duplicates, but a crash then loses that day's reminder, which conflicts with R15 and R16.

*A zero-duplicate guarantee and "record only after success" can't both hold when a tab can die mid-send.*

**[implementer] · Q9 · Notice without Web Locks**

When `navigator.locks` is missing (Q7), should `#reminder-status` also show as blocked?

**Resolved:** no: missing Web Locks alone is neither blocked nor a send failure; `#reminder-status` stays limited to permission not granted and send failure. Counterpart, 2026-12-28. *Rationale: without Web Locks reminders are still delivered, so there is nothing to warn about.* Folded into G4, C4, S47.

**[implementer] · Q10 · Lease holder stall**

The fallback lease expires after 15 s so a crashed tab cannot block the day, but a tab suspended longer than that between its ownership check and its send could send after another tab already did; do we keep the premise that no holder is suspended that long and measure it, or correct G4?

- (a) Keep the premise and measure browser tab-suspension behaviour before signing. ← ✅ recommended
- (b) Correct G4: on the no-Web-Locks path, at most once holds unless a holder is suspended past the lease; the tag check still covers an undismissed notification.

*Web Locks has no such timing premise, so only the fallback path is affected. Raised by the fold of Q7.*

**Sweep first:** the other spec docs were checked for question-shaped content (open-questions sections, "TBD"/"open:" items); none found, nothing moved.

## Out of Scope

- Reminders while the page is closed (push or background sync).
- Catch-up of earlier missed days.
- Past or future cycles in the timeline.
- Local-timezone handling.

Details in the supplement below.

## Supplement

<details><summary>Supplement — scope notes and base-code observations</summary>

- Base check: the starter files (`index.html`, `src/app.js`, `src/cycle-planner.js`, `src/journal-store.js`, `style.css`, `sw.js`) hold what this issue builds on; no code another issue delivers is missing. `maybeNotify` in `src/app.js` is an empty stub this issue completes, and the service worker has a `notificationclick` handler only.
- Q1 directs fixing `selectPrompt` so prompts rotate (R2); AC-4 (R6) and the 2-day ovulatory phase are the requirement, to be reconciled with the existing phase split by the implementer.
- Cross-tab uniqueness (R17) is deliberately left to the technical spec, per the intake record.
- Provenance: R1 and R5 are intake assumptions (Q2, Q3); the Q4 rotation formula is identical to AC-1 and carried as R2.

</details>
