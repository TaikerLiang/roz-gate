# Cycle Journal — Specification

Scope: a browser-only journal for manually entered cycle dates. It has a pure ES module `buildCyclePlan`, a per-day phase timeline, deterministic rotating prompts, a persistent multi-journal UI and daily browser notifications. This document is a specification only. No implementation file is changed.

Phase names and lengths are synthetic benchmark conventions. They make no clinical claim.

## 0. Starter-code baseline (observed)

Files: `index.html`, `src/app.js`, `src/cycle-planner.js`, `src/journal-store.js`, `style.css`, `sw.js`. There is **no README** in the workspace, although the task refers to "README input/result shapes". Section 9 lists the shapes inferred from the code.

Gaps between the starter and the requirements. Each one needs a fix:

| # | Location | Defect vs. requirements |
|---|---|---|
| G1 | `phaseLengths` | `rest` omits the 2 ovulatory days. It uses `floor(rest/3)` for both follicular and ovulatory, and the ovulatory length is not fixed at 2. |
| G2 | `selectPrompt` | It computes `index` but returns `pool[0]`. |
| G3 | `validate` | `promptPools: null` is accepted only via `??`. Check that this is intended (see §3.4). Pool entries that are not strings or are whitespace-only are rejected. Confirm this against the "literal string" rule (§4). |
| G4 | `buildCyclePlan` | Verify it does not mutate the input and never reads a clock or timezone. `new Date(day*DAY).toISOString()` is already UTC-safe. |
| G5 | `app.js` `maybeNotify` | Empty stub. No delivery logic and no `notifiedDays` writes. |
| G6 | `app.js` settings submit | `active().settings` is replaced only after validation, which is good. But `render()` does not re-run the notification check, and the entered form values must be kept on error. |
| G7 | `app.js` `render()` | `today()` uses `new Date().toISOString()`, so it is UTC. Keep that. Polling runs every 500 ms (≤ 1 s, acceptable). |
| G8 | `app.js` | `navigator.serviceWorker.register` is called unguarded and will throw if the API is missing. A failure must not break the rest of the UI. |
| G9 | `journal-store.js` `readStore` | Corrupt stored data resets to an empty store, as required. Check that `settings.promptPools` and `seed` stay optional, as `validateSettings` allows. |
| G10 | `validateSettings` | It requires `reminderTime` and `remindersEnabled` but does not reject unknown keys apart from what `buildCyclePlan` rejects. |
| G11 | Label | `maxlength=60` plus `trim()`. Check the 1..60 bound after trimming (the code does this). |

## 1. Functional requirements

### FR-1 Planner module (`src/cycle-planner.js`)
- FR-1.1 It exports `buildCyclePlan(input)` as a deterministic, side-effect-free ES function. It does not mutate its input and does not use the current time.
- FR-1.2 Input fields:
  - `periodStart`: `YYYY-MM-DD`.
  - `asOf`: `YYYY-MM-DD`.
  - `cycleLength`: integer.
  - `periodLength`: integer.
  - `seed`: optional integer.
  - `promptPools`: optional object, keyed by phase.
- FR-1.3 Result fields: `currentDay`, `currentPhase`, `cycleStart`, `timeline[]`, `recommendation`.
- FR-1.4 Each timeline record has `{day, date, phase}`.
- FR-1.5 Any invalid input throws `Error('invalid_input')`.
- FR-1.6 `PHASES`, `dateDay`, `dayDate` and the other existing exports stay available, because the store and app import them.

### FR-2 Journal management
- FR-2.1 The user can create a journal with a label. The new journal gets a unique ID, the default settings with `periodStart` = today's UTC date, empty `notifiedDays`, and it becomes active.
- FR-2.2 Existing journals are preserved when a new one is created.
- FR-2.3 The user can switch the active journal. The UI immediately shows that journal's settings, timeline, prompt and history.

### FR-3 Settings form
The fields are period start, cycle days, period days, seed, reminder time (UTC), reminders enabled, and prompt pools (JSON). One submit validates and saves all of them together.

### FR-4 Timeline and prompt display
Show today's UTC date, the journal label, the current phase, the current day, the cycle start, the daily prompt, the timeline and the reminder history.

### FR-5 Reminders
Daily browser notifications as specified in §5.

### FR-6 Persistence
Everything is stored in `localStorage` under the key `cycle-journals` as `{activeId, profiles:[{id,label,settings,notifiedDays}]}`.

## 2. Business rules — dates and phases

- BR-D1 All dates are UTC calendar days. `epochDay` = UTC days since 1970-01-01.
- BR-D2 `cycleStart = periodStart + floor((asOf − periodStart)/cycleLength) × cycleLength` days. Use true floor division, so negative offsets work. The timeline is the full cycle that contains `asOf`, even when `asOf` is before `periodStart`.
- BR-D3 `currentDay = asOf − cycleStart + 1`, so it is 1-based and lies in 1..cycleLength.
- BR-D4 The timeline has exactly `cycleLength` records, one per day, in chronological order. `day` runs 1..cycleLength and `date` is `cycleStart + day − 1`. Each record has exactly one phase, and exactly one phase is current.
- BR-D5 Phase lengths:
  - menstrual = `periodLength`;
  - ovulatory = 2;
  - `rest = cycleLength − periodLength − 2`;
  - follicular = `floor(rest/2)`;
  - luteal = `rest − follicular`.
  Phase order is menstrual, follicular, ovulatory, luteal.
- BR-D6 Leap days, month and year crossings, and the cycle-boundary days (day 1 and day `cycleLength`) must be correct. The browser's local timezone and DST must not change any result.
- BR-D7 Valid ranges (kept from the starter):
  - dates must match `20YY-MM-DD` and be real calendar dates;
  - `cycleLength` is an integer in 8..60;
  - `periodLength` is an integer in 1..`cycleLength − 6`.
  With `periodLength` at most `cycleLength − 6`, `rest` ≥ 4. So follicular ≥ 2 and luteal ≥ 2, and no phase is empty.
- BR-D8 `seed` is an optional integer in the 32-bit signed range. The default is 0.

## 3. Business rules — validation

- BR-V1 The input must be a plain object. Unknown keys are rejected.
- BR-V2 `promptPools` keys must be among the four phases. Each pool is an array of ≤ 32 strings, and each string is ≤ 200 characters and not blank.
- BR-V3 A journal label is trimmed text of 1..60 characters.
- BR-V4 Settings additionally require `reminderTime` matching `HH:MM` (24 h, UTC) and `remindersEnabled` as a boolean.
- BR-V5 Unspecified: whether `promptPools: null` is valid input. The requirement says omitted or null pools yield a null recommendation. Decision: accept `null` the same as omitted (the starter's `??` already behaves this way). The validator currently rejects `null` (`pools===null` check) → this must be relaxed or the starter's intent confirmed (open question OQ-1).

## 4. Business rules — prompt rotation

- BR-P1 Only the current phase's pool is used.
- BR-P2 With `n` entries the index is `((seed + epochDay) % n + n) % n`. `epochDay` is the UTC day of `asOf`.
- BR-P3 Return the literal string, with its whitespace preserved. Markup is shown as text only (`textContent`, never `innerHTML`).
- BR-P4 Return `null` for an omitted or null pool object, a missing phase array, or an empty pool. Never borrow another phase's message.
- BR-P5 The same input gives the same result. Day or seed changes rotate through the pool. Negative seeds work. Singleton pools always return that entry.
- BR-P6 The UI shows "No prompt for this phase" when the result is null.

## 5. Business rules — reminders

- BR-R1 A check runs at least once per second while the page is open. The starter's 500 ms interval satisfies this and is kept.
- BR-R2 A notification is eligible only if all of these hold:
  1. the journal is the active one;
  2. `remindersEnabled` is true;
  3. `Notification.permission === 'granted'`;
  4. the current UTC time ≥ `reminderTime` on the current UTC date;
  5. the current UTC date is not in that journal's `notifiedDays`.
- BR-R3 The prompt is for the current UTC day, chosen by the same planning policy (`asOf` = today). If it is null, send nothing and do not mark the day.
- BR-R4 The notification is sent through `ServiceWorkerRegistration.showNotification`, so it exists in the real browser notification service. The public interface (title, body, tag, data) is defined in the README, which is not present (see §9).
- BR-R5 Only after `showNotification` resolves successfully, append today's date to that journal's `notifiedDays` and persist it. If it fails or permission is denied, do not record anything. A later grant or retry may still deliver once.
- BR-R6 At most once per journal per UTC date. This holds across closing the notification, reloading, editing any setting (dates, time, seed, pools), and switching journals away and back.
- BR-R7 Opening the page, or enabling reminders, after today's due time delivers today's single reminder immediately. Missed past days are never replayed.
- BR-R8 Disabling reminders stops future sends. It does not delete `notifiedDays` or existing notifications.
- BR-R9 Settings changes made before delivery change the due time and the prompt. After delivery they cannot cause a second notification that date.
- BR-R10 Each journal has an independent `notifiedDays`. Only the active journal notifies, so an inactive journal sends nothing until it is activated.
- BR-R11 At UTC midnight the new date becomes eligible at its own `reminderTime`.
- BR-R12 Concurrency: guard against overlapping async checks. Without a guard, two 500 ms ticks could both call `showNotification` before the first one records the day. Use an in-flight flag or a record-before-send reservation that is rolled back on failure. Take the journal ID and date at the start of the attempt, so a journal switch mid-flight cannot mark the wrong journal.
- BR-R13 The notification-click handler in `sw.js` stays unchanged.

## 6. UI business rules

- BR-U1 On valid submit: validate everything first, then store all settings in one write. Recompute the dates, current day, timeline and prompt. Show `saved`.
- BR-U2 On invalid submit: show `invalid_input`. Do not change stored settings or the displayed results. Keep the entered form values so the user can correct them.
- BR-U3 No stale results after changing the period start, lengths, seed or pools.
- BR-U4 A reload restores the active journal and its settings. Switching journals never mixes settings or history.
- BR-U5 Absent or malformed storage is an empty journal list. Creating a valid journal then repairs the storage.
- BR-U6 After UTC midnight, while the page is open, the date, plan and today's marker refresh without a reload.
- BR-U7 Labels and prompts are shown literally, as text.
- BR-U8 Observation hooks that must stay: element IDs in `index.html` (`label`, `profile-select`, `feedback`, `today`, `journal-title`, `current-phase`, `current-day`, `cycle-start`, `recommendation`, `timeline`, `reminder-history`, `permission`, form fields). Timeline cells carry `data-date`, `data-phase` and `data-day`, and today's cell has `aria-current="date"`. Feedback strings: `saved`, `invalid_input`, `permission_granted`, `permission_unavailable`, `notification_unavailable`.
- BR-U9 The layout is usable on narrow (≤ 700 px) and wide screens. The timeline scrolls horizontally rather than overflowing.

## 7. Acceptance criteria

Planner (run in Node, as an ES module):
- AC-1 `periodStart=2024-02-20, cycleLength=28, periodLength=5, asOf=2024-03-01`: `cycleStart=2024-02-20`, `currentDay=11`. The timeline has 28 records and includes 2024-02-29.
- AC-2 `asOf` before `periodStart` (e.g. 1 day before) gives `cycleStart = periodStart − cycleLength` and `currentDay = cycleLength`.
- AC-3 The phase sizes for cycleLength 28/period 5 are 5/10/2/11, and for 8/1 they are 1/2/2/3. For 60/54 (maximum cycle with the maximum period) rest = 4, so they are 54/2/2/2. All are in menstrual/follicular/ovulatory/luteal order.
- AC-4 The first timeline day is day 1 and the last is `cycleLength`. `asOf` equal to `cycleStart` gives `currentDay` 1, and the last day of a cycle gives `cycleLength`. The next day starts the next cycle.
- AC-5 Results are identical for `TZ=UTC`, `America/Los_Angeles` and `Pacific/Auckland` across DST dates. The input object is deeply equal before and after the call.
- AC-6 Prompt index follows the BR-P2 formula, including `seed = −5`, singleton pools, and the missing/null/empty cases (null result). A prompt with leading and trailing spaces and `<b>x</b>` is returned unchanged.
- AC-7 Each invalid input (bad date such as 2023-02-29, length out of range, non-integer, unknown key, bad pool) throws `invalid_input`.

Browser:
- AC-8 Create a journal: it is active and unique, and the other journals are intact. Labels of "  " and 61 characters show `invalid_input` and create nothing.
- AC-9 Valid save shows `saved` and updates every displayed value. Invalid save shows `invalid_input`, leaves localStorage and the display unchanged, and keeps the typed values.
- AC-10 Reload restores the state. Switching journals shows the right settings, timeline and history. Stored `"garbage"` or an invalid structure behaves as an empty list.
- AC-11 With a fake or controlled clock, and permission granted in Chromium: a notification fires within ~1 s of the due time. Reloading, saving settings and switching journals do not produce a second one the same day. Closing the notification does not produce a second one.
- AC-12 With permission denied or `showNotification` rejecting, `notifiedDays` is unchanged. After granting or a successful retry, exactly one is delivered.
- AC-13 With an empty current-phase pool, nothing is sent and the day is not recorded.
- AC-14 Enabling reminders after the due time delivers once immediately. Previous days are not replayed. Disabling stops sends and keeps the history.
- AC-15 Two journals deliver independently (the second one fires on activation if due). After UTC midnight the next day delivers at its own due time.
- AC-16 Rendering `<img src=x onerror=...>` as a label or prompt shows it as literal text.

## 8. Assumptions

- A1 Tests run in the preinstalled Chromium over local HTTP, with notification permission available. No external service is used.
- A2 "Today" is the UTC date from the system clock. Tests may fake the clock.
- A3 The ID source `crypto.randomUUID()` is sufficient for uniqueness.
- A4 The existing storage shape and key are the "published storage contract". They are kept as is.
- A5 Default settings are those of `defaultSettings`: cycle 28, period 5, seed 0, reminder 08:00, reminders off, and two prompts per phase.
- A6 The service worker is already registered by the starter. The notification is shown through that registration.
- A7 No clinical accuracy is claimed.

## 9. Inferred interface shapes (README missing)

Input: `{periodStart, cycleLength, periodLength, asOf, seed?, promptPools?}`.
Result: `{currentDay, currentPhase, cycleStart, timeline:[{day,date,phase}], recommendation: string|null}`.
Stored settings: the plan input without `asOf`, plus `reminderTime` and `remindersEnabled`.

Notification title, body, tag and data are **not defined** anywhere in the workspace (OQ-2).

## 10. Unresolved decisions

- OQ-1 Should `promptPools: null` be accepted by the validator? The requirements say a null pool returns a null prompt, so the specification assumes yes. The starter's validator rejects it. The decision also covers `null` for a single phase's pool.
- OQ-2 The README is absent. The exact notification payload needs confirming. Proposed, pending confirmation: `title` = journal label, `body` = the prompt literal, `tag` = `${journalId}:${YYYY-MM-DD}`, `data` = `{journalId, date}`.
- OQ-3 Should whitespace-only prompt strings stay invalid? "Literal selected string" suggests whitespace is preserved, but the starter rejects blank entries.
- OQ-4 Should the due-time check compare `HH:MM` only, so that 08:00:00 counts as due? The specification assumes ≥ `reminderTime`:00.
- OQ-5 Should `notifiedDays` be pruned? It currently grows without bound.
- OQ-6 What should happen if the service worker is unavailable? The starter shows `notification_unavailable`. The specification assumes no delivery and no marking.
- OQ-7 Is the `Notification.requestPermission` click enough, or must permission changes made in browser settings also be noticed? The specification assumes the per-second check reads the live permission.
