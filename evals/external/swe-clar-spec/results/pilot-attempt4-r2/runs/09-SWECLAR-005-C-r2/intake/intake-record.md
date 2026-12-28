## Request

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

## Questions

### Q1
**Question:** What should happen when someone opens the journal after their reminder time has already passed?
- (a) Catch up once: if the journal is open, or gets opened, after the reminder time and today's reminder hasn't been sent, send it right then; at most one per day, recorded in the reminder history so a reload doesn't repeat it.
- (b) On time only: send the reminder only if the app is open within a short window around the chosen time; otherwise skip the day.

Recommendation: (a).

**Answer:** (a), catch up once. If the page opens at or after today's UTC reminder time, send today's reminder then, provided reminders are enabled for the active journal, notification permission is granted, today has not already been delivered for that journal, and today's phase has a prompt. Never replay earlier missed days. Check eligibility at least once per second while the page is open; a closed page does not need to wake itself. Reminders are off by default and `reminder-time` is UTC. `enable-notifications` requests permission separately from the `reminders-enabled` setting. Nothing is recorded on denied permission, send failure or no prompt. After the service-worker notification succeeds, the UTC date is added to that journal's `notifiedDays` and shown in `reminder-history`. Notification: title `Cycle Calendar reminder`, body the selected literal prompt, tag `cycle:<profileId>:<UTC-date>`, `data` with `profileId`, `date`, `phase`. Fix the prompt rotation defect. Support corrections to the stored period start; multiple actual period starts are not required.

**Provenance:** counterpart

### Q2
**Assumption:** The existing timeline view is where the result is shown, and completing it is part of this story (corrected by the counterpart during confirmation).

**Provenance:** assumed

### Q3
**Assumption:** `reminder-history` lists dates only, with no delivery times.

**Provenance:** assumed

### Q4
**Assumption:** A closed page sends nothing; there is no server push and no background wake.

**Provenance:** assumed

### Q5
**Assumption:** Missed days are never replayed.

**Provenance:** assumed

## Stories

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

**Proposed track:** `track: spec` (recorded for information). This is user-facing behaviour and domain modelling, and a wrong guess would be visible to users.

## Unresolved

none

## Status

confirmed
