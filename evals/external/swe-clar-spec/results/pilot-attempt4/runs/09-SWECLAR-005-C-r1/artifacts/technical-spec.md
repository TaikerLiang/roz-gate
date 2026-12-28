# Technical spec: Cycle journal — rotating prompts, phase timeline, in-page reminders

**Test port** — src/test-port.js

Contract for `spec.md` R1–R22 / S1–S47. Base: starter files at commit a1ccc28. Stack: static ES-module page, `localStorage` key `cycle-journals`, one service worker `sw.js`; no build step, no schema change. Details in the supplement below.

## 1. Guarantees

**G1 (R2, R3, S1–S6, S7) · Prompt selection.** `selectPrompt(pool, seed, epochDay)` returns `null` for an empty pool, else `pool[((seed + epochDay) % n + n) % n]`, text unmodified (no trim, no case change). `epochDay` is `dateDay(asOf)` (UTC days since 1970-01-01); seed defaults to 0 when absent; the pool is only the current phase's pool, an absent key is an empty pool, and no other phase is consulted. *Base defect: it computes `index` and returns `pool[0]` (measured, 2026-12-28, source read of `src/cycle-planner.js` at a1ccc28).*

**G2 (R4, R5, R6, R7, S8–S12) · Plan geometry.** `phaseLengths(c, p)` returns `[p, floor((c − p − 2) / 2), 2, c − p − 2 − floor((c − p − 2) / 2)]` for menstrual, follicular, ovulatory, luteal. With the validated bounds (`8 ≤ c ≤ 60`, `1 ≤ p ≤ c − 6`) no length is negative and the timeline has exactly `c` entries. Cycle start, `day`, `date` and `phase` per entry follow the existing `buildCyclePlan` arithmetic unchanged. *Base split is thirds of `c − p` (measured, 2026-12-28, source read of `phaseLengths`); it contradicts R6 and is replaced.*

**G3 (R10, R14, R15, R16, R20, R21, S17–S18, S28–S33, S43) · Delivery order.** A delivery attempt (C3) calls `showNotification(title, options)` with title exactly `Cycle Calendar reminder` and `options` holding exactly three keys: `body` = the prompt string unaltered, `tag` = `cycle:<profileId>:<UTC-date>`, `data` = `{profileId, date, phase}` (`date` `YYYY-MM-DD`, `phase` one of the four phase names, `profileId` the journal id). The date is appended to that journal's `notifiedDays` and rendered in `#reminder-history` (newest first, G7) only after the returned promise resolves. On rejection, timeout (5000 ms), absence of an active registration or, *(from Q7)* an unavailable lease store (C3, C8) nothing is written, the page stays eligible for today, and the next tick retries. *(from Q5)* That same failure sets this tab's **failed-send state** for `(profileId, UTC-date)` (in memory, per tab, not persisted); a successful `showNotification` for that pair clears it. The failed-send state is the only thing a failure writes: never `notifiedDays`, never `#reminder-history`, so the date stays eligible (R15, R16). An abort in C3 steps 1–4 (guard not acquired, date already recorded, stale tab, no prompt, permission not granted) is not a send failure and does not set it.

**G4 (R17, S25–S27, S34–S36, S38, S47) · At most once per journal and UTC date.** Achieved by an exclusive **delivery guard** that spans re-read of storage → decision → send → record (C3), plus a fresh re-read of `notifiedDays` from storage inside the guard, plus a `getNotifications({tag})` presence check before sending. *(from Q7)* The guard is the exclusive Web Lock `cycle-reminder:<profileId>:<UTC-date>` when `navigator.locks` exists, and otherwise the IndexedDB lease of C8, whose acquire is one read-check-write inside a single `readwrite` transaction; the IndexedDB specification does not run `readwrite` transactions with overlapping scope concurrently, so the claim is atomic across tabs by platform contract, which a `localStorage` read-then-write is not. A second tab, reload, journal switch or settings edit therefore either sees the date recorded or fails to acquire the guard and does nothing. There is never a guard-free send. *(from Q9)* A context without `navigator.locks` still delivers through the lease; the missing facility alone writes no `#feedback` string and no `#reminder-status`. Reminder time, `remindersEnabled` and prompt edits never reset a recorded date; disabling never deletes `notifiedDays`. *The lease expires so a crashed tab cannot hold the day forever; at most one holder at a time rests on the premise that no holder is suspended past the lease TTL (C8) between its last ownership check and its `showNotification` call (unverified). Web Locks has no such premise.*

**G5 (R11, R12, R13, R20, R21, S18–S24, S27, S42–S45) · Check cadence and eligibility.** One in-page check runs every 500 ms (existing `setInterval`), at start-up, after settings save, after permission change and after a journal switch; at most one delivery attempt is in flight per tab. Eligibility, in this order: this tab's active journal exists; stored settings of that journal have `remindersEnabled === true`; permission is `granted`; `HH:MM` of the clock (UTC) `>=` `reminderTime`; today's UTC date not in the journal's stored `notifiedDays`; a prompt exists (G1) for today's phase. Only today (clock's UTC date) is ever considered; earlier dates are never enumerated. *(from Q5)* The same check computes the **reminder status** (C4) from this tab's in-memory view: **blocked** iff the active journal exists, `remindersEnabled`, `HH:MM` of the clock `>=` `reminderTime`, today's UTC date is not in `notifiedDays`, a prompt exists (G1), and either permission is not `granted` (`denied` or `default`; reason `permission`) or the failed-send state is set for `(profileId, today)` (reason `send-failed`; `permission` wins when both hold). Otherwise **cleared**. Because every input is re-read per tick, it clears on delivery, disable, permission grant, a working send, a prompt removed (the no-prompt case shows only G1's text), a different active journal, and a new UTC date before the due time; a new date also drops the old date's failed-send state. A blocked status never writes `notifiedDays`, history or storage, and never changes eligibility.

**G6 (R8, R9, S7, S13–S16) · Refresh.** `render()` runs after every successful settings save and, with the page open, on the first tick whose UTC date differs from the last rendered date, redrawing date, current day/phase, cycle start, timeline (`aria-current="date"` on exactly the entry equal to today), prompt and history. A journal saved before this change loads as-is: `settings` and `notifiedDays` keep their shape and no migration runs.

**G7 (R18, R22, S38–S39, S46) · Per-journal history.** `notifiedDays` stays a field of each profile; history rendering reads only the displayed journal's field; date entries are unique within a journal and kept in append (chronological) order. *(from Q6)* `#reminder-history` renders that field reversed, newest date first (R22, S46); the reversal is display only: the stored `notifiedDays` order and contents, the C1 merge and every write are unchanged, and a date is rendered only after its notification succeeds (G3).

**G8 (R19, S15, S40–S41) · Regression surface frozen.** Unchanged: storage key and JSON shape, `validateSettings`/`validate` rules and errors, `readStore` returning the empty store for unreadable or invalid data, label rule (1–60 trimmed chars), the feedback strings `invalid_input`, `saved`, `permission_granted`, `permission_unavailable`, `notification_unavailable`, `sw.js` `notificationclick` behaviour. An unreadable store yields zero journals and therefore zero reminders.

## 2. Clauses

**C1 (G4) · Cross-tab storage merge.** Every write of the store (create journal, switch journal, settings save, record delivery) first re-reads `localStorage[cycle-journals]` and merges: profiles of this tab keep their in-memory `label`/`settings` and `activeId` is this tab's; each profile's `notifiedDays` becomes the ordered union of this tab's and storage's; profiles present only in storage are kept. A `storage` event for the key merges `notifiedDays` into memory and re-renders `#reminder-history`; it does not touch form fields. If the fresh read is the empty store because the data is unreadable, the write proceeds as it does today. *Base writes the whole in-memory state, so a stale tab erases another tab's `notifiedDays` and would re-send (measured, 2026-12-28, source read of `writeStore` and its call sites in `src/app.js`).*

**C2 (G5) · Clock, permission, registration are read through the seam object.** Production code reads time, permission, registration and the guard facilities only through `globalThis.__cycleSeams ?? defaults` where the defaults are `Date.now`, `Notification.permission`, `Notification.requestPermission`, `navigator.serviceWorker.getRegistration()`, *(from Q7)* `navigator.locks` and `indexedDB` (seam members `locks`, `idb`); "today" everywhere (create-journal default `periodStart`, render, eligibility) is the UTC date of `seams.now()`. A registration is obtained afresh on every attempt (never a cached rejected promise) and counts only if `.active` is set; otherwise the attempt fails per G3. *(from Q7)* Lease timestamps and TTL use the real `Date.now()`, never `seams.now()`, because the lease is shared by tabs whose test clocks differ. After each completed check the page calls `seams.onTick?.()`.

**C3 (G3, G4, G5) · Delivery attempt.** Preconditions per G5 on this tab's in-memory view (cheap pre-check, no lock). Then acquire the guard (G4). *(from Q7)* With `seams.locks` present: `locks.request(name, {mode:'exclusive', ifAvailable:true}, cb)`; a `null` lock means another tab is delivering and this tick does nothing. With it absent: acquire the C8 lease; not acquired means another tab is delivering and this tick does nothing; if the lease store cannot be opened or a transaction errors, the attempt fails per G3 (nothing sent, nothing recorded). Inside the guard (`cb` or the lease holder), in order: (1) re-read storage; abort if the journal is gone, if the date is already in its stored `notifiedDays` (merge it into memory and stop), if the clock's UTC date differs from the captured date, if the journal is no longer this tab's active one or the tab's change counter moved since capture, or if the stored settings no longer satisfy G5; (2) compute the prompt from the stored settings via `buildCyclePlan`, abort if none; (3) re-read permission, abort unless `granted`; (4) if `registration.getNotifications({tag})` returns a notification, skip step 5 and go to 6 (an earlier tab showed it but crashed before recording); (5) `showNotification` per G3 (on the lease path, first the C8 ownership check; failing it aborts without sending); (6) re-read storage, add the date if missing, write, update memory, render history. The guard is released only after step 6 or on any abort.

**C4 (G5, G6, R20, R21) · Prompt, permission and reminder-status display.** *(from Q5)* `#reminder-status` exists inside the reminder settings area whenever a journal is active, carrying `data-state="blocked"` (visible, non-empty text, non-modal, no focus capture, form stays usable) with `data-reason="permission"` or `"send-failed"`, or `data-state="cleared"` (`hidden`, no `data-reason`); wording is design (R20), the id and attributes are the contract. It is refreshed after each completed check, before `seams.onTick`; with a `hang` send it first shows `send-failed` once the 5000 ms timeout of G3 elapses. A tab that did not deliver learns of another tab's delivery through C1's `storage` merge and clears on its next check. No journal active: element absent or `cleared`. Also: `#recommendation` reads the prompt or `No prompt for this phase`; `#permission` reflects the seam's current permission and is refreshed on each tick; `#reminder-note` is a static paragraph inside the settings section, visible whenever a journal is active, stating `Reminders only work while this page is open.` (R10 leaves wording to design; the element id and the substring `page is open` are the contract). *(from Q9)* A missing `navigator.locks` alone never sets `#reminder-status` blocked and never writes `#feedback`; the reasons stay `permission` and `send-failed` only.

**C5 · Observation hooks (existing ids kept).** `#today`, `#journal-title`, `#current-phase`, `#current-day`, `#cycle-start`, `#recommendation`, `#permission`, `#feedback`, `#timeline > .day[data-day][data-date][data-phase]` (with `aria-current="date"` on today only), `#reminder-history > li` (text = date; *(from Q6)* DOM order newest first, so the first `li` is the latest delivered date), `#reminder-note` (new), `#reminder-status[data-state][data-reason]` (new, Q5), form fields `#period-start #cycle-length #period-length #seed #reminder-time #reminders-enabled #prompt-pools`, `#profile-select`, `#label`, `#create-form`, `#settings-form`, `#enable-notifications`.

**C6 · Service worker.** `sw.js` is unchanged; no push, sync, or notification logic is added to it (reminders while closed are out of scope).

**C7 · Performance.** A tick with nothing to do reads the clock, string-compares, and returns without touching storage or the DOM (the status of C4 is recomputed from in-memory values and its DOM is written only when `data-state` or `data-reason` changes; an idle tick, one with no eligibility and no status change, writes nothing); the guard (lock or, *(from Q7)* lease), storage re-read and `getNotifications` happen only when the cheap pre-check says eligible, so an idle tick opens no IndexedDB transaction.

**C8 (G4, G3) · Fallback lease when `navigator.locks` is absent.** *(from Q7)* One IndexedDB database `cycle-reminder-lease` (v1), object store `leases`, keyPath `key` = `<profileId>:<UTC-date>`, value `{key, owner, expiresAt}` (`owner` a fresh random token per attempt; times in real ms). **Acquire** = one `readwrite` transaction: `get(key)`; if absent or `expiresAt <= now`, `put({key, owner: mine, expiresAt: now + 15000})` and the attempt holds the lease, else it does not. **Ownership check** (before C3 step 5) = one `readwrite` transaction: the record's `owner` is mine and `expiresAt > now`, else abort. **Release** = one `readwrite` transaction deleting the key if `owner` is mine, run after C3 step 6 and on every abort. The TTL of 15000 ms exceeds the 5000 ms send timeout of G3 with margin for the other steps; an expired record (crashed tab) is simply taken over by the next acquire, so a crash never blocks the day. A lease never writes `notifiedDays`, history or `localStorage`.

## 3. Test port

The port is `src/test-port.js`, a classic script (not a module) that the driver injects before the page's own scripts run (e.g. an init script). When it is not injected, production defaults are used; the app never imports it. It sets `globalThis.__cycleSeams` (C2) to controllable fakes and exposes `globalThis.cycleTestPort`.

**Control points (CP):**

| CP | API on `cycleTestPort` | Effect |
|---|---|---|
| CP-clock | `setClock('2026-12-10T08:00:00Z')`, `advance(ms)`, `setClock(null)` | The page's `now()`; per tab; real timers keep running (the 500 ms check reads this clock) |
| CP-permission | `setPermission('default'|'granted'|'denied')`, `onRequest('granted'|'denied'|'default')`, `requestCount()` | Value of seam permission; result of the next `requestPermission()` (also sets permission to that result) |
| CP-send | `setSendMode('ok'|'fail'|'hang'|'no-sw')` | `ok`: show succeeds. `fail`: `showNotification` rejects. `hang`: never settles (exercises the 5000 ms timeout). `no-sw`: `getRegistration()` resolves `undefined` |
| CP-shown | `shown()`, `displayed()`, `dismiss(tag)`, `clearShown()` | `shown()` = every successful show call in order `{title, body, tag, data}` across all tabs of the browser context; `displayed()` = those not replaced (same `tag` replaces) and not dismissed, backing `getNotifications({tag})`. Stored in `localStorage['cycle-port:shown']`, appended under the real Web Lock `cycle-port-log` (the port's own use, unaffected by CP-guard), so two tabs see one list |
| CP-seed | `seedStore(object)`, `seedRaw(string)`, `clearStore()`, `readStoredStore()` | Write / read `localStorage['cycle-journals']` directly; takes effect on the next page load (driver reloads). `seedRaw` supplies corrupt data (S41) |
| CP-guard | `setGuard('locks'|'lease'|'none')`, `setLeaseTtl(ms)` | `locks` (default): seams use the real `navigator.locks`. `lease`: `seams.locks` is undefined, i.e. the page sees a context without Web Locks, and the C8 lease is used. `none`: `seams.locks` and `seams.idb` both undefined. Stored in `localStorage['cycle-port:guard']`, shared by all tabs of the context, takes effect on the next page load. `setLeaseTtl` overrides the 15000 ms TTL (shorter values expire a lease in a test) |
| CP-lease | `seedLease(profileId, date, {expiresInMs})`, `readLeases()`, `clearLeases()` | Write / read / clear the `leases` store directly (promises); `expiresInMs` negative = an expired record of a crashed tab. Works on a loaded page, no reload needed |
| CP-tick | `settled()` | Promise resolving after the next completed check (`seams.onTick`) |

Given-state recipes: a journal with N history dates = `seedStore` with `notifiedDays`; "page closed at 08:00" = seed, set clock 14:30, load; "no Web Locks" = `setGuard('lease')` before loading the pages; "crashed holder" = `seedLease` with a positive (live) or negative (expired) `expiresInMs`; "two tabs" = two pages in one browser context, each with its own clock set, sharing storage, locks and CP-shown; "delivered today" = seed `notifiedDays` containing the clock's date, or reach it through the UI.

## 4. Port observability walk

| Scenario | Verdict |
|---|---|
| S1 | observable via CP-clock, CP-seed (day 2 by `setClock` + reload or live tick) |
| S2 | observable via CP-seed (reload, second tab) |
| S3 | observable via CP-seed (seed -5 and a 4-entry pool) |
| S4 | observable via CP-seed, CP-clock |
| S5 | observable via CP-seed |
| S6 | observable via CP-seed |
| S7 | observable (UI settings form) |
| S8 | observable via CP-seed, CP-clock |
| S9 | observable via CP-seed, CP-clock |
| S10 | observable via CP-seed, CP-clock |
| S11 | observable via CP-seed, CP-clock |
| S12 | observable via CP-seed (settings with 8/1 and 60/54) |
| S13 | observable via CP-seed (a pre-change shaped store) |
| S14 | observable (UI settings form) |
| S15 | observable (UI settings form, `#feedback`, `readStoredStore()` unchanged) |
| S16 | observable via CP-clock (advance across 00:00 UTC, no reload) |
| S17 | observable (`#reminder-note`) |
| S18 | observable via CP-clock, CP-permission, CP-seed, CP-shown |
| S19 | observable via CP-clock, CP-seed, CP-permission, CP-shown |
| S20 | observable via CP-clock, CP-permission, CP-shown |
| S21 | observable via CP-permission (`onRequest('granted')` then click `#enable-notifications`), CP-clock, CP-shown |
| S22 | observable via CP-seed, CP-clock, CP-shown |
| S23 | observable via CP-clock, CP-shown |
| S24 | observable via CP-seed, CP-clock, CP-shown |
| S25 | observable via CP-seed, CP-clock, CP-shown |
| S26 | observable via CP-seed, CP-clock, CP-shown |
| S27 | observable via CP-clock, CP-shown |
| S28 | observable via CP-shown (`shown()` entry fields) |
| S29 | observable via CP-shown, CP-seed (`readStoredStore()`, reload) |
| S30 | observable via CP-seed, CP-clock, CP-shown |
| S31 | observable via CP-shown |
| S32 | observable via CP-permission (`denied`), CP-clock, CP-shown, `#reminder-status` (`data-state="blocked"`, `data-reason="permission"`), `readStoredStore()` for the unconsumed date |
| S33 | observable via CP-send (`fail`, `hang`, `no-sw`, then back to `ok`), CP-shown, `#reminder-status` (`send-failed`, then `cleared` after the delivering tick); `hang` shows the status only after 5000 ms of real time |
| S34 | observable via CP-shown (`dismiss`) |
| S35 | observable via CP-shown |
| S36 | observable via CP-shown (two tabs, shared log) |
| S37 | observable via CP-clock, CP-shown |
| S38 | observable via CP-seed, CP-shown |
| S39 | observable via CP-seed |
| S40 | observable (UI; `readStoredStore()`) |
| S41 | observable via CP-seed (`seedRaw`), CP-shown |
| S42 | observable via CP-permission (`default`), CP-clock, CP-seed, CP-shown, `#reminder-status`, `readStoredStore()` |
| S43 | observable via CP-permission (`onRequest('granted')` then click `#enable-notifications`; from the S32 state use `setPermission('granted')`), CP-shown, `#reminder-status`, `#reminder-history` |
| S44 | observable via CP-permission (`denied`), CP-seed (disabled flag, delivered date, empty pool), CP-clock (before due time), `#reminder-status` `cleared` |
| S45 | observable via CP-clock (`advance` across 00:00 UTC, then past the due time), CP-permission (`denied`), `#reminder-status`, `readStoredStore()` |
| S46 | observable via CP-seed (`seedStore` with `notifiedDays` 2026-12-08, 2026-12-09), CP-clock (2026-12-10 past the due time), CP-shown, `#reminder-history > li` order before and after reload; `readStoredStore()` confirms stored order stays chronological (from Q6); a failed send is driven with CP-send |
| S47 | observable via CP-guard (`lease`, set before two tabs load), CP-seed, CP-clock, CP-permission (`granted`), CP-send (`ok`), CP-shown (exactly one entry), `#reminder-history`, `readStoredStore()`, `#reminder-status` `cleared` and `#feedback` without `notification_unavailable` (from Q7, Q9); CP-lease: a live seeded lease holds the send until it expires, an expired one does not block; `setGuard('none')` turns the attempt into a send failure (`send-failed`, nothing recorded) |
| S47 residual | limitation: a lease holder suspended past the TTL between its ownership check and its send call cannot be produced deterministically through the port; the premise in G4 is not covered by any port scenario |

Limitation rows: 1 (S47 residual).

Details in the supplement below.

## Supplement

<details><summary>Supplement — design notes, base survey, alternatives, residual risk</summary>

**Base survey** (measured, 2026-12-28, source read of the six starter files at a1ccc28; no runtime or browser was available in the sandbox, so no behaviour was executed):
- `maybeNotify` is an empty stub; the timer calls it every 500 ms and `render()` is re-run on a UTC date change; a `busy` variable is declared and unused.
- `state` is read once at load and written whole by `writeStore`; there is no `storage` listener; a `generation` counter increments on create/switch/save and is not read anywhere. C3 uses a counter of this kind to drop a stale attempt.
- `registration` is a cached promise; a rejection sets `notification_unavailable` once and the cached promise never recovers, hence C2's per-attempt lookup.
- `phaseLengths` splits `c − p` in thirds and the follicular/ovulatory parts are equal, contradicting R6.

**Why Web Locks.** The page only has `localStorage` and the platform's per-origin locks to coordinate tabs. A `localStorage` claim key (read, then write) is not atomic across tabs, so two tabs can both pass the read; a lock held across check → send → record removes the race and doubles as a mutex for the storage merge. `ifAvailable:true` avoids queued attempts: a tab that loses simply re-evaluates on its next tick and finds the date recorded. The `showNotification` tag alone is not enough: same-tag notifications replace each other, but a dismissed one is gone and a re-send would be a second reminder. *(from Q7)* Contexts without `navigator.locks` do not lose reminders (counterpart ruling): they use the C8 lease. A guard-free or `localStorage`-claim fallback stays rejected (AC-15; read-then-write is not atomic across tabs). Why the lease is atomic: an IndexedDB `readwrite` transaction holds its object store exclusively until it completes, per the IndexedDB specification, so the get-check-put of acquire cannot interleave with another tab's; this is reasoning from the specification, not a measurement. Web Locks is kept where present because it releases on tab death with no timing premise; the lease cannot, so it carries an expiry and with it the premise tagged in G4. A browser has one capability set, so all its tabs take the same path; mixed paths in one context are not a supported state.

**Residual risk.** If a tab dies after `showNotification` resolved and before step 6 of C3 writes, the lock is released and the date is unrecorded. The `getNotifications({tag})` check covers this unless the user already dismissed the notification in that millisecond-scale gap; the effect would be one more reminder. Lease path (from Q7): the same residual applies after a holder suspended past the 15 s TTL, and the tag check covers it on the same terms. A claim-before-send scheme removes the duplicate but makes a crash lose that day's reminder and breaks R15 ("recorded only after success").

**Stale-tab semantics.** The decision at step 1 of C3 uses stored settings, so a reminder time or enabled flag saved in another tab wins over this tab's older view; unsaved form edits never take part. The active journal is per tab.

**Alternatives rejected (no-Web-Locks path, from Q7).** Arbitration through the service worker: the spec allows a service worker to run as several instances, so in-memory state in `sw.js` is not an atomic arbiter, any persistent state would go through the same IndexedDB lease, and C6 would have to change. `SharedWorker` as arbiter: one instance per origin, but ports give no reliable death signal, so it needs a heartbeat and is a timing premise again. Claim without expiry: crash loses the day (R16). **Alternatives rejected.** BroadcastChannel leader election (needs a heartbeat, loses to a leader crash); IndexedDB transaction as lock (heavier, no gain over Web Locks); faking timers in the port (the page ticks on real time, only the clock source is controlled, so `advance` and `setClock` act at the next tick).

**Unit-test seams (implementation stage).** `selectPrompt`, `phaseLengths` and `buildCyclePlan` are pure and testable without the port; the delivery attempt takes its seams from C2.

</details>
