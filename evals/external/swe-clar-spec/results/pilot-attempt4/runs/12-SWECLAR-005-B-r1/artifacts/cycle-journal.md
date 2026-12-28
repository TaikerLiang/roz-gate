# Cycle journal: specification

All dates and times are UTC. Never use browser-local date or time.

## Scope
Complete the planner (`src/cycle-planner.js`), reminders (`src/app.js`, `sw.js`) and timeline display. Keep the existing journal create/select/settings/storage flow, validation, storage key and error strings (`invalid_input`, `saved`, etc.) working.

## Functional requirements

### Phase timeline
- The timeline covers the whole cycle containing `asOf`.
  - `cycleStart = anchor + floor((asOf - anchor) / cycleLength) * cycleLength`.
  - Floor division applies when `asOf` is before `periodStart`, so the cycle can start before the entered anchor.
- It has one chronological record per day: `{day, date, phase}`, with `day` numbered from 1.
- The current cycle is enough. No previous or next cycle, and no prompt text per entry.
- UI: mark today with `aria-current="date"`. Show today's UTC date, the current day number, the current phase and the cycle start.
- Phase order and lengths:
  1. menstrual = `periodLength`
  2. follicular = `floor(rest / 2)`
  3. ovulatory = 2
  4. luteal = `rest - follicular`
  - `rest = cycleLength - periodLength - 2`.
- Existing input validation stays as it is: cycleLength 8-60, periodLength 1 to cycleLength-6, integer seed, pool limits.
- Update `phaseLengths` to this rule. The current code uses thirds.

### Prompt rotation
- `selectPrompt(pool, seed, epochDay)` returns `pool[((seed + epochDay) % n + n) % n]`.
  - `epochDay` is the number of UTC days since 1970-01-01.
  - `seed` defaults to 0.
  - The existing code returns `pool[0]`, which is a bug.
- Select only from the pool of the date's own phase.
- Return `null` if that pool is missing or empty.
- Return the prompt exactly as stored, including surrounding whitespace. Do not trim it.
- The displayed `recommendation` and the reminder both come from the same `buildCyclePlan` result.
- If the recommendation is null, the UI shows "No prompt for this phase".

### Reminders
- While the page is open, check at least once per second. The current interval is 500 ms, which is fine.
- For the active journal only, send today's reminder when all of these hold:
  - `remindersEnabled` is true.
  - `Notification.permission === 'granted'`.
  - Current UTC time (HH:mm) is at or after `reminderTime`.
  - Today's UTC date is not already in `notifiedDays`.
  - Today's plan recommendation is non-null.
- Catch-up: opening the page or enabling reminders after the due time delivers today's reminder. Never replay earlier missed days.
- A closed page needs no background scheduling.
- If the recommendation is null, send nothing and do not record the day.
- Delivery goes through the service worker registered at `/sw.js`, using `registration.showNotification`:
  - title: `Cycle Calendar reminder`
  - body: the literal selected prompt, with no day or phase prefix
  - tag: `cycle:<profileId>:<UTC-date>`
  - data: `{profileId, date, phase}`
- Record the UTC date in that journal's `notifiedDays` and save to storage only after `showNotification` resolves successfully. Show the successful dates in `#reminder-history`.
- At most one delivery per journal per UTC date, even if any of these happen:
  - the notification is closed
  - the page reloads
  - settings change
  - the user switches journals and back
  - sends overlap, so guard against concurrent in-flight sends for the same journal and date
- A failed send or denied permission must not consume the date. A later grant or successful retry can deliver it.
- Disabling reminders suppresses sends and does not clear history.
- `#enable-notifications` requests permission and shows `Notification.permission` in `#permission`.
- The `#reminders-enabled` checkbox controls scheduling separately.
- Keep the existing notification click-to-focus behavior in `sw.js`.
- If the service worker is unavailable, show `notification_unavailable`.

## Acceptance criteria
- For cycleLength 28 and periodLength 5, the phase lengths are 5/11/2/10 (menstrual, follicular, ovulatory, luteal).
- For any valid input, the timeline length equals cycleLength and days run 1..cycleLength with consecutive dates.
- A date before `periodStart` gets the cycle containing it. For example, with start 2026-01-10 and length 28, asOf 2026-01-09 gives cycleStart 2025-12-13.
- With a 3-prompt pool and seed 0, consecutive UTC days within the same phase give consecutive prompts, wrapping around. A negative seed or sum still gives a valid index. A given seed and date always give the same prompt.
- A prompt such as `"  hi "` is delivered and displayed unchanged.
- Reminder scenarios:
  - Enabled, granted, after the due time: exactly one notification with the above fields, and the date appears in the history and in storage.
  - Before the due time: nothing is sent.
  - Permission default or denied: nothing is sent and the date is not recorded. After a later grant, the reminder is sent.
  - `showNotification` rejects: the date is not recorded and a retry on a later tick succeeds.
  - Reload, settings save, or journal switch after a send: no duplicate.
  - Reminders disabled: nothing is sent, history is kept.
  - Empty or missing pool for the phase: nothing is sent and the date is not recorded.
  - A new UTC day with the page still open: a new reminder is sent once the due time is reached. Earlier days are not backfilled.
- Existing flows are unchanged: creating a journal, selecting a journal, saving settings, and reading and writing stored data (invalid stored data falls back to an empty store).

## Assumptions
- `today()` in `app.js` already uses UTC via `toISOString`. Reminder time comparison uses `new Date().toISOString().slice(11,16)`.
- `notifiedDays` stays an array of `YYYY-MM-DD` strings in stored profiles. No storage migration is needed.
- Notifications are shown via the service-worker registration, not `new Notification()`.

## Unresolved
- None blocking. Ordering of `notifiedDays` is by insertion (chronological in practice).
