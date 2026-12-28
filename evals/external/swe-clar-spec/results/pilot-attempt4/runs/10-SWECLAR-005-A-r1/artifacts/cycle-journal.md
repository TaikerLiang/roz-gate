# Cycle Journal — Specification

Status: draft for review. Scope: browser-only app (`index.html`, `src/app.js`, `src/cycle-planner.js`, `src/journal-store.js`, `sw.js`). No backend, accounts or push server. All data is synthetic and stored in `localStorage` under key `cycle-journals`.

## 1. Current state (observed in the starter)

- Multiple local journals (profiles) can be created, selected, and have settings saved (period start, cycle length, period length, seed, prompt pools, reminder time, reminders-enabled flag). Store shape: `{activeId, profiles:[{id,label,settings,notifiedDays[]}]}`. This must keep working.
- `buildCyclePlan` produces the current day, phase, cycle start and a one-cycle timeline; phases are menstrual, follicular, ovulatory, luteal (`phaseLengths`: period days, then thirds of the remainder, luteal absorbs the remainder).
- Gaps / defects to fix as part of this work:
  1. `selectPrompt` computes a rotating `index` but returns `pool[0]`, so prompts never rotate.
  2. `maybeNotify()` is an empty stub; `notifiedDays` is stored and displayed but never written.
  3. "Today" is the UTC date (`toISOString`), and the reminder time is labelled UTC. Users near a UTC day boundary may see the wrong day. See decision D1.
  4. The service worker is registered but never used to show notifications.
  5. Dates are accepted only for years 2000–2099 (`/^20\d\d-/`).
  6. The timeline shows only the current cycle; there is no view of the upcoming cycle.
  7. Settings `seed` and `promptPools` are editable only as a number and raw JSON.

## 2. Functional requirements

### FR-1 Manual cycle dates and settings (existing, preserved)
- FR-1.1 Creating a journal (label 1–60 chars after trim) makes it active and persists it. Invalid label → feedback `invalid_input`, no state change.
- FR-1.2 Saving settings validates via `validateSettings` and persists atomically; on failure show `invalid_input` and leave stored settings unchanged.
- FR-1.3 Switching the active journal persists `activeId` and re-renders everything for that journal.
- FR-1.4 Corrupt or invalid stored data falls back to an empty store (existing behaviour); it must not throw at load. Stores written by the starter version must load unchanged. Any new fields must be optional with defaults.

### FR-2 Phase timeline
- FR-2.1 The timeline lists every day of the cycle containing "today", each with day number, date, phase; today is marked `aria-current="date"`.
- FR-2.2 Phases are visually distinguishable without relying on colour alone (text label is already present; keep it).
- FR-2.3 Cycle placement is derived from the entered period start by repeating the cycle length forward and backward (dates before the start fall in earlier cycles).
- FR-2.4 Changing period start, cycle length or period length immediately updates the timeline, current day/phase and prompt.
- FR-2.5 (Proposed) Show the next cycle's start date ("Next period expected ~DATE"), clearly labelled as a projection of the manually entered values and not a medical prediction.
- FR-2.6 The page updates itself when the date rolls over without a reload (existing 500 ms check; may be relaxed).

### FR-3 Rotating prompts
- FR-3.1 One prompt per day, chosen from the pool for the current phase.
- FR-3.2 Selection is deterministic: `index = ((seed + epochDay) mod n + n) mod n`, `pool[index]`. Same seed + date + pool → same prompt on every reload; consecutive days advance by one position, wrapping.
- FR-3.3 Empty or missing pool → "No prompt for this phase" (existing); no error.
- FR-3.4 Seed range and pool limits (≤32 prompts, ≤200 chars, non-blank, only known phase keys) are unchanged.
- FR-3.5 Reminder notification body uses the same prompt as shown on screen for that date.

### FR-4 Browser reminders
- FR-4.1 A user can request notification permission via the existing button; the permission state is shown. Denied / unsupported states show clear feedback (`permission_unavailable`, `notification_unavailable`) and never break the rest of the app.
- FR-4.2 When reminders are enabled, permission is `granted`, and the service worker is ready, the app shows at most one reminder per journal per calendar day, at or after the configured reminder time while the app/tab is open (see D2 for closed-tab behaviour).
- FR-4.3 Delivery is via `registration.showNotification` (so `notificationclick` in `sw.js` focuses/opens the app). Title: journal label + phase; body: today's prompt. Use a per-journal/day `tag` to avoid duplicates.
- FR-4.4 After a successful show, append the date to that journal's `notifiedDays` and persist **before** any further reminder check, so re-renders, reloads and multiple tabs do not double-notify. Failure to show must NOT record the day (so it can retry).
- FR-4.5 Reminders for journals other than the active one are not sent unless D3 is resolved otherwise. Initial rule: only the active journal.
- FR-4.6 If the app is opened after the reminder time on a day not yet notified, send once (catch-up); never send for past days.
- FR-4.7 Disabling reminders stops delivery without deleting history. Changing reminder time on a day already notified does not re-notify that day.
- FR-4.8 `notifiedDays` is shown as history, most recent clearly identifiable; bound it (D5) so storage does not grow without limit.

## 3. Business rules

| # | Rule |
|---|------|
| BR-1 | Cycle length integer 8–60; period length integer 1…cycleLength−6; seed integer within int32; reminder time `HH:MM` 24h. |
| BR-2 | Phase sizes: menstrual = period length; rest R = cycle − period; follicular = ovulatory = floor(R/3); luteal = R − 2·floor(R/3). Sizes sum to cycle length. |
| BR-3 | Day number = (today − cycleStart) + 1; cycleStart = anchor + floor((today − anchor)/cycle)·cycle. |
| BR-4 | At most one reminder per journal per date. |
| BR-5 | A day is "notified" only after a notification was actually handed to the browser. |
| BR-6 | Data never leaves the browser; no network calls beyond loading app assets. |
| BR-7 | App is a planner/journal from user-entered dates; no health claims, fertility or contraception guidance. Keep the "independent demonstration schedule" disclaimer visible. |
| BR-8 | All user-supplied text is rendered with `textContent` (no HTML injection). |

## 4. Acceptance criteria

Planner (unit-testable, no DOM):
- AC-1 For cycle 28/period 5, start 2026-01-01: 2026-01-01 → day 1 menstrual; 2026-01-05 → day 5 menstrual; 2026-01-06 → follicular; 2026-01-29 → day 1 of next cycle with cycleStart 2026-01-29; 2025-12-31 → day 28 luteal, cycleStart 2025-12-04.
- AC-2 Phase sizes sum to cycle length for every cycle 8–60 and valid period length; none is negative or zero for valid inputs.
- AC-3 With pool of 3 and seed 0, prompts on three consecutive dates are three different entries in order, the fourth repeats the first. Negative seed and negative modulus are handled (index always within range).
- AC-4 Same inputs yield the same prompt on repeated calls; a different seed shifts the selection.
- AC-5 Invalid inputs (cycle 7 or 61, period 0, period > cycle−6, non-integer, bad date such as 2026-02-30, unknown pool key, 33 prompts, 201-char prompt, blank prompt) are rejected.

Store:
- AC-6 A store saved by the starter version loads; a journal without any new fields works.
- AC-7 Malformed JSON, duplicate ids, dangling `activeId`, bad `notifiedDays` date → empty store, no exception.
- AC-8 Create → reload → journal and active selection persist; save settings → reload → values persist.

Reminders (browser/E2E with stubbed `Notification` and fake clock):
- AC-9 Enabled + granted + time reached → exactly one notification, title/body per FR-4.3, today's date appended to `notifiedDays`, shown in history.
- AC-10 Before reminder time → none. Reload after time on un-notified day → one. Reload again → none. Two tabs open → one.
- AC-11 Permission `default` or `denied` → none, no `notifiedDays` change, feedback shown. Reminders disabled → none.
- AC-12 `showNotification` rejects → day not recorded; next tick retries (with backoff, not every 500 ms; D6).
- AC-13 Date rolls over at midnight (per D1 timezone) while open → timeline, today marker, prompt updated and a new day's reminder becomes eligible.
- AC-14 Clicking the notification focuses an existing window or opens `/`.
- AC-15 Switching journals mid-day does not notify the other journal unless D3 says so, and does not cause duplicates.
- AC-16 Prompt text containing `<script>` or HTML renders as plain text.

Non-functional:
- AC-17 Works with keyboard only; feedback region stays `aria-live`; no console errors on load with empty storage, denied permission, or no service-worker support (`navigator.serviceWorker` absent must not throw — currently it does).

## 5. Assumptions

- A1 Single device/browser profile; no sync.
- A2 Users enter dates manually; the app never infers or stores health data beyond what is entered.
- A3 Reminders only fire while a page of the app is open (no Push API, no Notification Triggers, no server). This is the main product limitation and is to be shown in UI copy.
- A4 The service worker at `/sw.js` is served from the site root so it can show notifications; the dev server serves `/`, `/src`, `/style.css`.
- A5 `localStorage` is available; quota/private-mode write failures are surfaced as feedback, not crashes.
- A6 One cycle length is used for all cycles (no per-cycle adjustment history).

## 6. Unresolved decisions

- D1 **Time zone.** Starter uses UTC for "today" and reminder time (labelled UTC). Local time is probably what users expect; switching changes which day a user sees for several hours daily and requires migrating the label and tests. Recommendation: local date and local reminder time, with the planner still taking an explicit `asOf` string. Needs product sign-off.
- D2 **Closed-tab reminders.** Options: (a) open-tab only with honest copy (assumed); (b) experimental Notification Triggers (not widely supported); (c) Push + server (out of scope). Confirm (a).
- D3 **Which journals remind.** Active only vs every enabled journal. Affects `notifiedDays` semantics and multi-journal noise.
- D4 **Reminder content privacy.** Notification text appears on lock screens; should the title omit phase / journal label? Recommendation: configurable, default to generic title.
- D5 **History retention.** Keep last N (suggest 60) notified days vs unlimited.
- D6 **Retry policy** after notification failure and polling interval (500 ms currently; suggest ≥ 30 s plus on `visibilitychange`/`focus`).
- D7 **Date range.** Keep 2000–2099 or widen.
- D8 **Prompt editing UX.** Keep raw JSON textarea or add per-phase editors; invalid JSON currently reports only `invalid_input`.
- D9 **Next-cycle projection (FR-2.5)** and **irregular cycles** (allow re-entering a new period start without losing the old one, history of past periods) — in or out of this release.
- D10 **Cross-tab dedupe mechanism** (re-read store before writing, `BroadcastChannel`, or Web Locks).
