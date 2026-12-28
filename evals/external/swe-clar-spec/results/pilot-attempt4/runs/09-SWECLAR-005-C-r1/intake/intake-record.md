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
**Question:** What should a reminder do when the journal isn't open at the reminder time? (a) Catch-up, once per day: the first time the page is open at or after the reminder time on a UTC day, send one reminder carrying that day's prompt, log the day in `notifiedDays`, send nothing for earlier missed days. (b) Exact-time only: fire only if the page is open within a short window around the set time, otherwise skip the day. Recommendation: (a).

**Answer:** (a), for today only, when the page is next open at or after the journal's `reminderTime` in UTC; earlier missed days are never replayed; eligibility checked at least once a second while open. Only the active journal sends, and only if `remindersEnabled`, permission is granted, and today is not already delivered. Today's current-phase prompt is used; no prompt, denied permission or a failed send does not consume the day. Opening the page or enabling reminders after the due time triggers today's reminder promptly. Delivery via the registered service worker's `showNotification` (title `Cycle Calendar reminder`, body the literal prompt, tag `cycle:<profileId>:<UTC-date>`, data `{profileId, date, phase}`); the date is added to `notifiedDays` and shown in `reminder-history` only after success. Once delivered, no second send for that journal/date after closing, reloading, switching journals or changing settings. Per-journal history; disabling keeps it. Fix `selectPrompt` so prompts rotate; the UI explains reminders depend on the page being open.

**Provenance:** counterpart

### Q2
**Question:** Are all times and dates UTC (reminder time, "today", timeline dates)?
**Answer:** Yes; local-timezone handling is out of scope.
**Provenance:** assumed

### Q3
**Question:** How much of the timeline is shown?
**Answer:** The current cycle only (the whole cycle containing today's UTC date); no past or future cycles.
**Provenance:** assumed

### Q4
**Question:** How do prompts rotate?
**Answer:** By seed plus UTC epoch day, `((seed + epochDay) % n + n) % n`, default seed 0, within the current phase's pool.
**Provenance:** assumed

## Stories

### Cycle journal: rotating prompts, phase timeline and in-page reminders

**User story:** As a journal user who enters my cycle dates by hand, I want a clear phase timeline, a daily prompt that changes from day to day, and a browser reminder at my chosen time, so that I can keep a daily journaling habit without tracking the phase myself.

**Acceptance criteria**

*Daily prompt*
1. For an unchanged seed and unchanged pools, the same journal, phase and UTC date always give the same prompt. The prompt comes only from the current phase's pool, at index `((seed + epochDay) % n + n) % n`. `epochDay` is the count of UTC days since 1970-01-01, `n` is the pool size, and the default seed is 0. Consecutive UTC days advance the index when they use the same unchanged phase pool with more than one entry; the displayed text can still repeat if that pool contains duplicate strings. A phase change may select a different pool, so that index comparison no longer applies. The selected text is preserved literally.
2. An absent or empty pool gives no prompt. The page can display `No prompt for this phase`.

*Phase timeline*
3. The timeline covers the whole cycle containing today's UTC date (`asOf`), including when today is before `periodStart`. Start is `periodStart + floor((asOf − periodStart) / cycleLength) × cycleLength` days. Length is `cycleLength` days.
4. Phase allocation: `periodLength` menstrual days, then `floor((cycleLength − periodLength − 2) / 2)` follicular days, 2 ovulatory days, remaining luteal days.
5. One chronological `{day, date, phase}` entry per day, each with `data-day`, `data-date`, `data-phase`. Today's entry has `aria-current="date"`.
6. Works for existing journals with no migration step. The timeline updates when the journal's dates, `periodLength` or cycle length change. Changes to `seed` or `promptPools` also refresh the displayed prompt.
7. While the page stays open, the displayed date, timeline and prompt refresh after UTC midnight.

*Reminders: explanation and eligibility*
8. The page explains that reminders only work while the page is open. Wording and layout are design choices within this story.
9. A reminder is sent only when all hold: journal active, `remindersEnabled` true, notification permission granted, today's UTC date not delivered for that journal, page open at or after `reminderTime` (UTC).
10. Eligibility is checked at least once a second. When all eligibility conditions hold, a prompt exists and delivery succeeds, the reminder is sent promptly, including when the page is opened, or reminders enabled, after the due time.
11. Only today is caught up. Earlier missed days are never sent.

*Reminders: delivery and history*
12. Delivery uses the registered service worker's `showNotification`. Title `Cycle Calendar reminder`. Body is the literal current-phase prompt. Tag `cycle:<profileId>:<UTC-date>`. Data `{profileId, date, phase}`.
13. The UTC date is added to that journal's `notifiedDays`, and shown in `reminder-history`, only after `showNotification` succeeds.
14. If there is no prompt, permission is denied, or the send fails, nothing is recorded and today stays eligible. A later grant or retry delivers.
15. Once delivered, a journal/date pair never sends a second reminder: after closing the notification, reloading, switching journals or changing settings, and also across multiple open tabs. Delivery is at most once per journal per UTC date, and duplicates are not acceptable. The technical spec decides how this is achieved.
16. Each journal has its own history. Disabling reminders stops future sends and keeps the history.

*Regression*
17. Journal creation, switching, settings save, validation and storage behave as before.

**Proposed track:** spec (recorded for information) — user-visible behaviour, and the delivery rules and rotation formula are decisions where a wrong guess shows to users.

**Out of scope:** reminders while the page is closed (push or background sync); catch-up of earlier missed days; past or future cycles in the timeline; local-timezone handling.

## Unresolved

none (how cross-tab uniqueness is achieved is left to the technical spec)

## Status

confirmed
