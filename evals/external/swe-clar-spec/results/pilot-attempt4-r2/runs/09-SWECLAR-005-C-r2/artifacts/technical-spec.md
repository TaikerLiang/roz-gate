# Technical spec — Cycle journal: daily browser reminders, a complete phase timeline and working prompt rotation

Parent: `spec.md` (rules R1–R31, scenarios S1–S20, glossary terms used as defined there). Stack: static page, ES modules, `localStorage`, one service worker; no build step, no server.

**Test port** — src/test-port.js

## 1. Behavioral guarantees

**G1 · Timeline shape (R1, R2, R3, R5, S1, S3).** `#timeline` holds exactly `cycleLength` `.day` children, in day order 1..cycleLength, one per UTC date, consecutive dates, no gaps. Cycle start = `anchor + floor((today - anchor) / cycleLength) * cycleLength` (floor, so a today before the stored start yields an earlier cycle with entries dated before the stored start). Phase order per entry: menstrual, follicular, ovulatory, luteal.

**G2 · Phase lengths (R4, S1, S2).** With `r = cycleLength - periodLength - 2`: menstrual = `periodLength`, follicular = `floor(r/2)`, ovulatory = `2`, luteal = `r - floor(r/2)`. `phaseLengths(cycleLength, periodLength)` returns `[menstrual, follicular, ovulatory, luteal]` in `PHASES` order. Starter splits the remainder in thirds and has no fixed ovulatory length (measured, 2026-12-28, read of `src/cycle-planner.js`, not executed); this is a defect to fix, not a pinned behaviour.

**G3 · Current-day marker (R6, S1, S3).** Exactly one `.day` has `aria-current="date"`: the one whose `data-date` equals today's UTC date. `#current-phase` text = that entry's `data-phase`; `#current-day` text = its `data-day`.

**G4 · Start correction (R7, S4).** A valid save of a different `period-start` recomputes the plan from the stored settings and re-renders `#cycle-start`, `#timeline`, `#current-day`, `#current-phase`, `#recommendation` in the same synchronous turn as `#feedback` = `saved`.

**G5 · Midnight refresh (R8, S5).** The tick (C9) compares today's UTC date with the last-rendered date and re-renders when they differ. No reload, no user action; the render happens within one tick period (at most 1000 ms) after the clock crosses 00:00:00 UTC.

**G6 · Rotation (R9, R10, S6).** `selectPrompt(pool, seed = 0, epochDay)` returns `null` for an empty pool, else `pool[((seed + epochDay) % n + n) % n]`. `epochDay = dateDay(asOf)` (whole UTC days since 1970-01-01). `buildCyclePlan` passes `input.seed ?? 0`. The starter always returns `pool[0]` (measured, 2026-12-28, read of `src/cycle-planner.js`, not executed): defect to fix.

**G7 · Literal prompt (R11, S7).** The page writes the prompt with `textContent` (never `innerHTML`); the notification `body` is the same string, byte-identical, with no trimming or escaping.

**G8 · Empty pool (R12, S8) `(from Q8)`.** `plan.recommendation === null` renders `#recommendation` = `No prompt for this phase`. No attempt is made, nothing recorded. A phase with no pool at all (`promptPools` null or omitted, or the phase key absent) is an empty pool (G18, `(from Q8)`): same message, no reminder, nothing recorded.

**G9 · Default off (R13, S9).** `defaultSettings(today)` has `remindersEnabled: false`, `reminderTime: '08:00'`. A journal created through `#create-form` starts with `#reminders-enabled` unchecked.

**G10 · Permission separate (R14, S10).** `Notification.requestPermission()` is called only from the `#enable-notifications` click handler. Saving settings, toggling `#reminders-enabled`, creating or switching journals never call it. The click result writes `#permission` and `#feedback` (`permission_granted` if granted, else `permission_unavailable`) and does not touch stored settings or `#reminders-enabled`.

**G11 · Due time and cadence (R15, R16, S11, S13).** `due(date, reminderTime) = Date.parse(date + 'T' + reminderTime + ':00Z')`; the comparison `now >= due` is inclusive. Eligibility is evaluated at least once per 1000 ms while the page is loaded, hidden or not (C9).

**G12 · Eligibility and catch-up (R17, R18, R19, S11–S14, S16).** An attempt for (active journal, today's UTC date) starts iff ALL: `now >= due`; stored `remindersEnabled === true` for the active journal; `Notification.permission === 'granted'`; date not in that journal's `notifiedDays`; `plan.recommendation !== null`; no attempt for the same (profileId, date) in flight (C11); not inside the failure cooldown (C12; applies only after a failure, never to a first attempt, `(from Q6)`). There is no look-back: only today's date is ever considered, so earlier dates are never sent. A page loaded at or after due with today undelivered attempts on its first evaluation (C9). Unsaved form edits are never read by eligibility, only stored settings.

**G13 · Payload (R20, S11).** Delivery is `registration.showNotification(title, options)` with `registration = await navigator.serviceWorker.ready` (never `new Notification(...)`), with exactly `title = 'Cycle Calendar reminder'` and `options = { body: <prompt>, tag: 'cycle:<profileId>:<UTC-date>', data: { profileId, date, phase } }` (no other option keys; `date` = `YYYY-MM-DD` UTC; `phase` = `plan.currentPhase`). The date, plan and prompt are captured when the attempt starts.

**G14 · Record on success only (R21, R22, S8, S16, S17).** The date is appended to the notifiedDays of the journal whose id is in the payload (not "the active one"), only after the `showNotification` promise resolves; then `localStorage` is written and, if that journal is active, `#reminder-history` re-renders. Rejection, a missing `navigator.serviceWorker`, a failed registration, an attempt unresolved after 10 000 ms, denied or default permission, or no prompt record nothing. A resolution arriving after the 10 000 ms deadline is still recorded (idempotent set-add) so a shown notification is never re-sent. A failed or timed-out attempt starts the C12 cooldown for its key `(from Q6)`.

**G15 · No duplicates (R23, S15).** Because the check reads the stored `notifiedDays`, a recorded date is never attempted again after reload, notification dismissal (the page has no dismissal hook, C13), any settings save including a later `reminder-time`, or a journal switch away and back.

**G16 · Independent journals (R24, S18).** `notifiedDays` lives on each profile object. Only the active journal is evaluated. A success for journal X adds to X only.

**G17 · Closed page, dates only (R25, R26).** No push subscription, no periodic or background sync, no timer in `sw.js`. `#reminder-history` renders one `<li>` per stored date, text exactly `YYYY-MM-DD`, ascending, no times.

**G18 · Strict planner validation (R27, S19) `(from Q8)`.** `validate()` and `dateDay()` in `src/cycle-planner.js` keep their current rejection set and throw `Error('invalid_input')` (message exactly that string). Allowed keys: `periodStart, cycleLength, periodLength, asOf, seed, promptPools`. Constraints: dates `20YY-MM-DD` real calendar days; `cycleLength` integer 8..60; `periodLength` integer 1..`cycleLength - 6`; `seed` omitted or integer in the int32 range; pools an object whose keys are `PHASES`, each an array of at most 32 non-blank strings of at most 200 characters. `(from Q8)` `promptPools` omitted, `undefined` or `null` is valid and means `{}`; within a pools object a phase key that is absent means an empty array for that phase. Any other pools value throws `Error('invalid_input')`: a non-object (string, number, boolean), an array, an unknown key, a non-array phase value (including `null`), an array of more than 32 entries, or an entry that is not a string, is blank or exceeds 200 characters. An empty pool for the current phase yields `recommendation === null`, handled by G8. The starter already behaves so (measured, 2026-12-28, read of `src/cycle-planner.js` `validate()` and `buildCyclePlan`, not executed); keep it, neither loosened nor tightened.

**G19 · Invalid submit (R28, R29, S19).** On any thrown error in the `#settings-form` submit path: `#feedback` = `invalid_input`; `state`, `localStorage`, `#timeline`, `#current-phase`, `#current-day`, `#recommendation`, `#cycle-start`, `#reminder-history` are untouched; no field of the form is rewritten (`populate()` is not called). Settings validity = planner validity plus `reminderTime` matching `^([01]\d|2[0-3]):[0-5]\d$` and boolean `remindersEnabled`.

**G20 · Existing workflow (R30, S20).** `#create-form`, `#profile-select`, `#settings-form` keep their current behaviour and feedback strings (`saved`, `invalid_input`); stores written by the starter (same schema, C2) still load.

**G21 · Corrupt store (R31) `(from Q7)`.** When `localStorage['cycle-journals']` is absent, unparseable JSON, or fails `readStore()` validation (C2), the page loads with `emptyStore()` and no error surfaces. No backup is made: no key other than `cycle-journals` (and the port's `__port.` keys) is ever written, in particular no `cycle-journals.corrupt`. Loading alone does not rewrite the stored value. Submitting `#create-form` with a valid label after such a load must succeed (`#feedback` = `saved`, the journal is selected) and writes a valid C2 store holding exactly that one journal, replacing the corrupt value; after a reload that journal is present. The earlier unreadable content is discarded, not recoverable.

## 2. Clauses

**C1 · DOM ids (pinned).** Existing, unchanged: `create-form`, `label`, `profile-select`, `feedback`, `workspace`, `today`, `journal-title`, `current-phase`, `current-day`, `enable-notifications`, `permission`, `settings-form`, `period-start`, `cycle-length`, `period-length`, `seed`, `reminder-time`, `reminders-enabled`, `prompt-pools`, `recommendation`, `cycle-start`, `timeline`, `reminder-history`. Timeline entries: `.day` with `data-date`, `data-phase`, `data-day`. Feedback vocabulary: `saved`, `invalid_input`, `permission_granted`, `permission_unavailable`, `notification_unavailable` (shown only when service-worker registration fails at load). A send failure writes no feedback.

**C2 · Storage schema.** `localStorage['cycle-journals']` = JSON `{ activeId: string|null, profiles: [ { id: string, label: string(1..60, non-blank), settings: { periodStart: 'YYYY-MM-DD', cycleLength: int, periodLength: int, seed?: int, promptPools?: {menstrual?,follicular?,ovulatory?,luteal?: string[]} | null (null = empty, G18 `(from Q8)`), reminderTime: 'HH:MM' (UTC), remindersEnabled: boolean }, notifiedDays: ['YYYY-MM-DD', ...] } ] }`. No schema change and no migration: `notifiedDays` already exists on starter profiles. Writer invariants: ids unique; `notifiedDays` unique and ascending. A store that is absent, unparseable or failing `readStore()` validation loads as empty and the next write replaces it, no backup (G21, `(from Q7)`).

**C3 · `src/cycle-planner.js`.** Exports `PHASES`, `dateDay(str) -> epochDay`, `dayDate(epochDay) -> str`, `validate(input)`, `phaseLengths`, `selectPrompt`, `buildCyclePlan(input) -> { currentDay, currentPhase, cycleStart, timeline: [{day, date, phase}], recommendation: string|null }`. Pure; no `Date.now()`; time enters only as `asOf`.

**C4 · `src/journal-store.js`.** Exports `KEY`, `validateSettings`, `emptyStore`, `readStore`, `writeStore`, `defaultSettings`. `validateSettings` throws `Error('invalid_input')`. `readStore()` never throws: absent, unparseable or invalid storage returns `emptyStore()` and writes nothing (G21, `(from Q7)`). Starter already behaves so (measured, 2026-12-28, read of `src/journal-store.js`, not executed); keep it, and add no backup write.

**C5 · `src/reminders.js` (new, pure, no DOM).** Exports `due(date, reminderTime) -> ms`; `isEligible({now, profile, permission, plan, inFlight, cooldownUntil}) -> boolean` implementing G12 (`cooldownUntil`: epoch ms for the key under evaluation, or absent for no cooldown, C12 `(from Q6)`); `buildNotification(profile, date, plan) -> { title, options }` implementing G13. `src/app.js` calls these; it contains no second copy of the rules.

**C6 · Time source.** All "now" reads in `src/app.js`/`src/reminders.js` go through `new Date()` or `Date.now()`; all periodic work through `setInterval`/`setTimeout` looked up from `globalThis` at call time. This is what the port's virtual clock replaces.

**C7 · Permission source.** `Notification.permission` is read at every evaluation (not cached) and `Notification.requestPermission()` is awaited. If `Notification` is undefined: `#permission` text is `unsupported`, nothing is eligible, nothing throws. (Starter `render()` throws in that case: measured, 2026-12-28, read of `src/app.js`, not executed.)

**C8 · Service-worker source.** `navigator.serviceWorker` is read at call time. If undefined or `register('/sw.js')` rejects, the page stays functional, `#feedback` = `notification_unavailable`, and attempts record nothing (G14). The starter dereferences `navigator.serviceWorker` unguarded at module top level (measured, 2026-12-28, read of `src/app.js`, not executed): fix.

**C9 · Tick.** One `setInterval` with period `<= 1000` ms (starter: 500) runs: refresh-on-new-UTC-date (G5), refresh `#permission`, then the eligibility pass (G12). The same pass runs once synchronously at the end of start-up (after `populate()`) and again immediately after: a settings save, a journal create or switch, a permission request resolving, and `visibilitychange` to visible. These extra passes are additive; the interval remains.

**C10 · Record path.** On success: re-read `localStorage['cycle-journals']`, add the date to the matching profile's `notifiedDays` in that fresh copy (keep unique and ascending), write it, then update in-memory `state` to match. A profile deleted meanwhile records nothing. No other profile data is rewritten from a stale copy by this path.

**C11 · In-flight guard.** A set of `profileId|date` keys; a key is added when an attempt starts and removed when it settles or reaches the 10 000 ms deadline. At most one `showNotification` call is outstanding per key.

**C12 · Failure cooldown `(from Q6)`.** Per `profileId|date` key. Set only when an attempt fails (`showNotification` rejection, missing service worker, failed registration) or times out (C11's 10 000 ms deadline): `cooldownUntil = now at that moment + 5000` ms of `Date.now()` clock time; the key is not retried while `now < cooldownUntil` (the retry is eligible at `now >= cooldownUntil`, picked up by the next tick, C9). The cooldown never delays a first attempt: a key with no recorded failure has no cooldown, including on page open or when reminders become enabled at or after due time; the per-second tick (C9) and the extra passes keep running during a cooldown and only the failing key is skipped. A permission or setting change, a journal switch, or the extra C9 passes do not clear or shorten it. A success records the date (G14, C10) and discards the key's cooldown. Held in memory only, so a page reload clears it: the reloaded page's first evaluation is a first attempt.

**C13 · `sw.js`.** Unchanged in behaviour: `install`/`activate`/`notificationclick` only. No `notificationclose`, no `push`, no `sync` handlers; the page cannot observe dismissal.

**C14 · Test port.** See § 5. The port file is not imported by `index.html` or any app module; production behaviour does not depend on it.

## 3. Interfaces summary

| Surface | Contract |
|---|---|
| Page DOM | C1 |
| `localStorage['cycle-journals']` | C2 |
| Notification call | G13 |
| `buildCyclePlan` / `validate` | C3, G18 |
| Port | § 5 |

## 5. Test port — `src/test-port.js`

ES module, Node- or browser-side driver helper, no imports from app modules except re-exports. QA never reads or writes `localStorage` directly, never edits app code, and drives only through this file plus the DOM ids of C1.

**Exports**

- `fakesScript(opts) -> string` — JS source for the driver's before-any-page-script hook (e.g. Playwright `addInitScript`). `opts = { now: ISO-8601 UTC string, permission: 'default'|'granted'|'denied', requestResult: 'granted'|'denied'|'default'|'throw', sw: 'ok'|'fail'|'pending'|'register-fail'|'absent' }`. Installs the fakes below and `window.__port`. All fake state lives in `localStorage` keys prefixed `__port.` (clock offset, permission, sw mode, shown/attempt logs), so it survives reload of the same context; `opts` seed it only when no `__port.` state exists yet.
- `seedScript(store) -> string` — JS source that writes `store` (a C2-shaped object) to `localStorage['cycle-journals']` once per browser context (guarded by `__port.seeded`), so a reload does not reseed.
- `seedRawScript(raw) -> string` — as `seedScript`, but writes the string `raw` verbatim (e.g. `'{not json'`, or a well-formed object failing C2 validation, serialised); `raw = null` removes the key. Same `__port.seeded` guard. Control point for Given a corrupt or absent store (G21, `(from Q7)`).
- `buildCyclePlan`, `validate`, `dateDay`, `selectPrompt`, `phaseLengths` — re-exports of C3 for planner-level checks (G2, G6, G18); callable in Node.
- `STORE_KEY` — `'cycle-journals'`.

**In-page controls `window.__port`** (async ones resolve after the page's pending promise jobs and zero-delay real timers settle):

| Control | Behaviour |
|---|---|
| `clock.now()` / `clock.set(iso)` | read / set the virtual UTC time; `Date`, `Date.now`, `new Date()` follow it; fires nothing on set |
| `clock.advance(ms)` | moves virtual time forward in steps, firing each due virtual `setInterval`/`setTimeout` in time order; resolves when done |
| `permission.set(v)` | sets `Notification.permission` |
| `permission.setRequestResult(v)` | outcome of the next `requestPermission()`; `'throw'` rejects; a non-throw result also becomes the stored permission |
| `permission.requests` | count of `requestPermission()` calls |
| `sw.setMode(m)` | `'ok'`: `register` and `ready` resolve, `showNotification` resolves; `'fail'`: `showNotification` rejects; `'pending'`: `showNotification` stays unsettled until `sw.settle('ok'\|'fail')`; `'register-fail'`: `register` rejects and `ready` never resolves; `'absent'`: `navigator.serviceWorker` is undefined (init-time only) |
| `sw.shown` | array of `{ title, options }` (JSON clones) for every `showNotification` that resolved |
| `sw.attempts` | array of `{ title, options, at }` for every call, success or not |
| `sw.dismiss(tag)` | removes the entry from `sw.active`; the app is not told (C13) |
| `sw.active` | tags currently displayed |
| `store.read()` | parsed `cycle-journals` (read-only inspection of Given/Then state) |
| `store.seed(obj)` | replace `cycle-journals` mid-test (then the driver reloads) |
| `store.readRaw()` | the raw string in `cycle-journals`, or `null` if absent (read-only; shows whether corrupt content was kept or repaired) |
| `store.keys()` | sorted `localStorage` keys excluding the `__port.` prefix (read-only; shows no `cycle-journals.corrupt` was written, G21) |

**Given-state control points**

| Given needs | Control point |
|---|---|
| a date, time of day | `fakesScript({now})`, `clock.set` |
| journals with settings, seed, pools, notifiedDays, active journal | `seedScript(store)` |
| a new journal | the real `#create-form` |
| permission default / granted / denied | `fakesScript({permission})`, `permission.set` |
| permission request outcome | `permission.setRequestResult` |
| service worker ok / failing / unresolved / unavailable | `sw.setMode`, `fakesScript({sw})` |
| corrupt, malformed or absent stored journals | `seedRawScript(raw)`, `store.seed` is not enough (it takes a C2 object) |
| omitted seed | `seedScript` with a profile whose `settings` has no `seed`; or planner re-export |

**Observability walk** (S<k> x observable / observable via control point / limitation)

| S | Result |
|---|---|
| S1 | observable (`#timeline` `.day[data-*]`, `#current-phase`, `#current-day`; today via `clock`/`seedScript`) |
| S2 | observable via `seedScript` (cycle length 29/30) and `buildCyclePlan` re-export |
| S3 | observable via `seedScript` (start after `clock.now`) |
| S4 | observable (`#period-start` save, DOM re-render) |
| S5 | observable via `clock.set` + `clock.advance` |
| S6 | observable via `seedScript` (pool, seed incl. negative) + `clock.advance`; omitted seed via `buildCyclePlan` re-export or a seed-less seeded profile |
| S7 | observable via `seedScript` (markup string pool) + `sw.shown` |
| S8 | observable via `seedScript` (empty pool) + `clock.advance` + `sw.attempts` + `#reminder-history` |
| S9 | observable (`#create-form`, `#reminders-enabled`) + `clock.advance` + `sw.attempts` |
| S10 | observable via `permission.requests`, `permission.setRequestResult` |
| S11 | observable via `clock.advance(1000)`, `sw.shown`, `sw.setMode('pending')` + `sw.settle` for the record-after-success ordering |
| S12 | observable via `clock.set` before load + `sw.shown` |
| S13 | observable via `clock.set`, `clock.advance` |
| S14 | observable via `seedScript` (today in notifiedDays) + `clock.advance` across midnight |
| S15 | observable via `seedScript`, reload, `sw.dismiss`, settings save, `#profile-select`; dismissal is simulated, not a real OS dismissal |
| S16 | observable via `permission.set` |
| S17 | observable via `sw.setMode('fail' / 'register-fail' / 'absent')`, then `'ok'` after the C12 cooldown; cooldown observed through `sw.attempts[].at` plus `clock.advance` (no further attempt for that key before 5000 ms after the failure, one at or soon after it; a first attempt is never held, e.g. S11/S12 with `sw.setMode('ok')`) |
| S18 | observable via `seedScript` (two journals) + `#profile-select` + `sw.shown` |
| S19 | observable (typed values in the form, `#feedback`, unchanged DOM); bad reminder time via a cleared `#reminder-time` |
| S20 | observable (create, select, save, reload) |

Limitation rows: none. Note for the gate holder: the port fakes `navigator.serviceWorker` and `Notification`; the real browser notification display and the real `sw.js` `notificationclick` path are not exercised by any scenario.

Details in the supplement below.

## Supplement

<details><summary>Supplement — starter-code survey, design notes, alternatives</summary>

**Starter survey** (read 2026-12-28, not executed; no `node` or browser on the measuring host). Defects relevant here: `phaseLengths` thirds split; `selectPrompt` returns `pool[0]`; `maybeNotify` is an empty stub; `render()` reads `Notification.permission` unguarded; `navigator.serviceWorker.register` is unguarded and runs at module top level; `readStore` returns `emptyStore()` on any validation failure and the next `writeStore` overwrites the discarded data. Verified-by-reading as working: `buildCyclePlan` cycle-start floor arithmetic for dates before the anchor, `validate` strictness, settings-form rejection path leaving the form untouched, 500 ms tick with date-change re-render.

**Why a new `reminders.js`.** Eligibility and payload are pure functions of data; separating them from DOM and storage lets the implementer unit-test them and keeps the port free of app internals.

**Why port state in `localStorage`.** Init scripts re-run on every navigation; keeping virtual time, permission and logs in storage makes reload (S15) behave like the real browser instead of resetting the fakes.

**Alternatives considered.** (1) Real `Notification` plus headless permission grants: cannot express denied or failure outcomes deterministically. (2) Test-only hooks inside `app.js`: ships test code and gives QA a seam into internals. (3) Retry every tick after a failure: simple, but up to two `showNotification` calls per second per failing journal; C12's 5 s cooldown bounds it (ruled in Q6).

**Hidden tabs.** The contract fixes the requested timer period and the extra `visibilitychange` pass; the browser's own timer throttling of background tabs is outside the contract.

**Concurrency note.** Two tabs on the same journal can both pass the stored-state check before either records; the shared `tag` makes the second notification replace the first on screen. C10 limits the clobbering to the one field being written.

</details>
