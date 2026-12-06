# Frontend phase reports

## Freeze summary

| Phase | Commit | Browser gate |
| --- | --- | --- |
| F2 data layer | `0fbfc87` | PASS. The final production check closed a real browser socket and observed polling and reconnection without a page reload. |
| F3 map | `370e42d` | PASS. The map worker URL issue was fixed in F7. |
| F4 shell | `e9a27a4` | Replay, scenario, offline and recovery passed. True live weather was unavailable during the run. |
| F7 care | `964696e` | PASS, including the peak replay shortcut checked in F8. |
| F5 inspector | `5b139e6` | PASS on five real cells and keyboard selection. |
| F6 feed | `3789094` | Partial. Backend ticks returned new snapshots with zero change events. A new event appearing in the browser remains unverified. |
| F8 replay | `2cdb8f0` | PASS. Hour changes and return to live were verified in the browser. |
| F9 actions | `98ecf81` | PASS. The verified public entry survived reload. Historical intermediate audit rows are unavailable through the action API. |
| F10 reports | `142d6b9` | PASS. Both one-page PDFs and the About figures were verified. |
| F11 freeze | `git log -1 --format=%h --grep='^F11:'` | Three automated rehearsals and both Lighthouse checks passed. State coverage and manual checks are itemised below. |

F14 is conditional on every preceding gate passing. Its prerequisites remain open. F13 and F15 require separate backend phases. A presenter still needs to rehearse on the presentation machine, review the saved backup video and choose when to tag a release.

## F2 — Data layer

**Existing work found:** the uncommitted F2 implementation was already in `web/src/api/{client.ts,contracts.ts,contracts.test.ts}`, `web/src/lib/{format.ts,hash.ts}`, `web/src/state/{instance.ts,live.ts,live.test.ts}`. I built on these files; I did not redo the scaffold or design-system work from F0/F1.

- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 46 tests); `npm run build` passed. Vite emitted a large-chunk advisory (1,349.68 kB JS, 381.85 kB gzip).
- **Browser/API:** installed Chrome loaded the production app from the single local API origin using replay weather. Headless DOM showed `REPLAY WEATHER`, live link state, snapshot id, and `846 cells`; `/api/health` returned `ok`, source `replay_shifted`, `is_live: false`. A rehearsal tick changed the rendered snapshot id from 1 to 2 in 160 ms. Store tests cover WebSocket snapshot/status/heartbeat parsing, last-good retention, polling fallback, ETag/304, replay isolation, and reconnect timing.
- **Pass gate:** unit checks for saved data contracts, null formatting, reconnect schedule, and 304 passed. The live snapshot update and polling fallback behavior passed. A browser-driven socket cut/recovery was **NOT RUN**; Playwright is not installed, and no socket-only fault injection was performed.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`. No protected path was edited.
- **Flagged:** `docs/STATUS.md` is absent. The Vite build reports the current JS bundle exceeds its 500 kB advisory threshold; the plan's F11 gzip limit remains to be checked.
- **Commit:** `0fbfc87` (`F2: add live API data layer`).

## F3 — Live map

- **Implementation:** one MapLibre map instance reads `/api/cells`, joins score and care rows by `cell`, paints risk/flag/care-gap states through feature-state, retains selection by URL hash, includes emergency-marked hospital circles, attribution, legend, selectable top cells, and a plain-background fallback. Compact cell ids now keep enough leading characters to distinguish adjacent Houston cells.
- **Work carried forward:** the map needs its existing status bar and app shell to run through the production server. Those shell primitives are included as early integration; the F4 role-switch, responsive-layout, and offline/recovery gates remain for F4.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 46 tests); `npm run build` passed. `npm run contrast` passed all 23 checks. Vite still reports the JS chunk advisory (1,349.68 kB minified, 381.85 kB gzip).
- **Pass gate:** Chrome showed the 846-cell map and live snapshot. A rehearsal snapshot changed the browser snapshot id and 503 of 846 cells were repainted in 1.0 ms (below 50 ms). A top-cell selection updated the hash and selected-cell panel. Blocking `tile.openstreetmap.org` triggered the plain map fallback and its explanatory notice; the 846-cell live-region label remained. Null class is covered by unit tests.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; the threshold hash remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`. No protected path was edited.
- **Flagged:** MapLibre requested `/assets/maplibre-gl-worker.mjs?v=6.21.0`, which returned 404 in the backend log even though the map rendered in Chrome. Investigate before freeze if it affects other browsers. Keyboard-only selection was not manually exercised.
- **Commit:** `370e42d` (`F3: render live Houston risk map`).

## F4 — App shell and status bar

- **Implementation:** Added the Public/Authority demo switch, with the API client attaching `X-Demo-Role: authority` only in Authority mode. Public mode hides Actions; the header states this is a demo switch, not authentication. The existing shell keeps the status, weather source and age, Houston/UTC hour, snapshot, update countdown, flagged and care-gap counts, degraded/stale/offline notices, and limits footer visible.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 47 tests); `npm run build` passed; `npm run lint` completed with 3 existing Oxlint warnings (state update in an effect, and two fast-refresh export warnings); `python scripts/lint_wording.py` reported 0 findings. The build reports a 1,350.49 kB JS chunk (382.11 kB gzip) advisory.
- **Browser gate:** At 1440 px, the left rail remained vertical, the details panel measured 380 px, and document width matched viewport. At 390 px, the rail became a bottom row and there was no horizontal overflow. Public hid Actions; Authority showed it. In replay-shifted mode the UI showed `REPLAY WEATHER`, source `replay_shifted`, weather age, valid Houston/UTC hour, and snapshot information consistent with `/api/health` and `/api/snapshot/meta`. With the API stopped, the offline banner appeared after 42.5 seconds; after restart it cleared within 9 seconds and the live snapshot resumed.
- **Pass gate:** Layout and outage/recovery checks passed. The true-live-weather variant was **NOT RUN** because Open-Meteo was already daily-rate-limited; the replay-shifted live snapshot was verified. Scenario-hour chip verification is deferred until F8 provides the frontend scenario clock; the current API run remained labelled replay weather.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** MapLibre's worker module still returned 404 in the backend log although the map rendered. Oxlint emitted the three warnings named above. The true-live weather and scenario-hour UI checks remain outstanding as noted under the gate.
- **Commit:** `e9a27a4` (`F4: add status shell and demo role switch`).

## F7 — Care planner

- **Implementation:** Added the ranked care view with D75 and threshold summary, 28 listed hospitals, priority-ranked rows (top 50/show all), care-gap/emergency/minimum-index filters, and selected-cell hospital details. The same MapLibre instance shows dashed care-gap outlines, larger hospital markers, a dashed straight-line connector for the selected cell, and dims cells outside the active filters. D75 is displayed as 3.563 km. Missing care data stays unavailable rather than displaying zero.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (7 files, 50 tests); `npm run build` passed; `npm run lint` completed with 3 existing warnings in `state/instance.ts` and `ui/components.tsx`; `npm run contrast` passed all 23 checks; `python scripts/lint_wording.py` reported 0 findings. The build emits `maplibre-gl-worker-BIfDCW5g.mjs` (524.31 kB) and the app JS is 1,359.52 kB (384.57 kB gzip), with Vite's large-chunk advisory.
- **Browser gate:** On the live API snapshot with replay-shifted weather, the page displayed 846 ranked cells, 50 rows by default and 846 with Show all, D75 3.563 km, threshold 95, 28 hospitals, and the zero-gap explanation. Selecting a cell showed its nearest listed hospital, emergency tag, and straight-line distance. The care-gap filter produced the expected empty state for this hour. At 1440 px, the view had no horizontal overflow and the map was 734 px high; at 390 px, list and map stacked at 390 px with no overflow. The bundled worker endpoint returned HTTP 200 and the browser had no console errors.
- **Pass-when gate:** The ranked live list and zero-gap state render; filters update the displayed list and corresponding map emphasis; wording lint passes. **Passed.** The peak-replay button is present but inactive until F8 adds the replay clock.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** Three pre-existing Oxlint warnings remain. Peak-replay navigation depends on F8. The worker 404 noted under F3 is resolved by bundling MapLibre's worker URL.
- **Commit:** `964696e` (`F7: add Houston care planner`).

## F5 — Cell inspector

- **Implementation:** Added cell id copy, class/index/rank and threshold meter, a 13-feature explanation parser, compact contribution bars (up to six raising and three lowering) with an all-13 toggle, site-check prompts, hospital/D75 details, report open/download links, and an Authority-only Create action entry point. The UI consumes contribution values in model units; it does not render the explanation endpoint's internal margin fields.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (8 files, 56 tests); `npm run build` passed; `npm run lint` completed with 3 existing warnings in `state/instance.ts` and `ui/components.tsx`; `npm run contrast` passed 23 checks; `python scripts/lint_wording.py` reported 0 findings. The build emits a 1,364.94 kB JS bundle (385.91 kB gzip) and a 524.31 kB MapLibre worker, with Vite's bundle-size advisory.
- **Browser gate:** Five distinct live cells were checked against `/api/explain`; each returned 13 contributions and the visible compact feature labels matched the endpoint's direction-ranked entries. Show all rendered 13 entries. After a rehearsal snapshot changed from id 15 to 16, the old inspector content remained visible before the debounced refresh and the updated stamp then showed snapshot 16. Enter selected a focused cell row; Escape cleared it. The 404 cell showed “Cell not found” with Retry. Download returned HTTP 200 Markdown with `Content-Disposition`; Public hid Create action and Authority showed it. The 390 px inspector view had no horizontal overflow; no browser console errors were recorded.
- **Pass-when gate:** Five-cell explanations match the live endpoint; snapshot refresh keeps the prior panel content until the new explanation arrives; keyboard selection and clearing work. **Passed.** F9 will supply the full action form after the current action entry point.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** Three pre-existing Oxlint warnings remain. The action form is deferred to F9. The care-distance bar now uses the same 5.3 km scale in both F7 and the inspector, with the D75 marker positioned from the data value.
- **Diffstat:** 12 files changed, 324 insertions(+), 24 deletions(-).
- **Commit:** `5b139e6`.

## F6 — Live change feed

- **Implementation:** Added the live change summary and `Changing now` feed under the map. The feed loads `/api/changes`, refreshes from WebSocket `changes_summary.event_ids`, supports All/Flags/Care gaps filters, displays event type, shortened cell id, before/after index, hospital distance when applicable, and relative time, and routes row clicks to the map. New events receive a 1.5-second highlight and a polite count announcement throttled to 15 seconds. Added a top-ten list below the feed; it updates with each snapshot and remains keyboard-selectable. Stale snapshots keep old events, show no new rows, and display why the feed did not update.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (9 files, 61 tests); `npm run build` passed (1,372.28 kB JS / 387.81 kB gzip, 524.31 kB map worker; Vite bundle-size advisory); `npm run lint` completed with 3 pre-existing warnings in `state/instance.ts` and `ui/components.tsx`; `npm run contrast` passed 23 checks; `python ../scripts/lint_wording.py` reported 0 findings. The unit tests cover change parsing, filtering, merge order/deduplication, WebSocket summary retrieval, and the 15-second announcement throttle.
- **Browser gate:** The live page showed the change feed, summary counts matching the status bar (2 flagged, 0 care gaps), and ten top cells. Clicking a top-cell entry updated the selected-cell URL. Fresh replay startup made `/api/dev/tick` usable. Four replay advances (1, 6, 24 and 14 hours) returned HTTP 200 and produced new snapshots, but `/api/changes` remained `{"events":[]}` each time; no actual browser event row or announcement could be observed. **NOT RUN:** the live new-event pass-when could not be exercised because the backend emitted no change event. The front-end path is covered by the mocked WebSocket-summary unit test. Backend and protected files were not changed.
- **Pass-when gate:** Feed and counts render; top-cell navigation works. The “new rows appear within one snapshot” interaction is **NOT RUN** because the replay ticks emitted no backend change events. No backend workaround was made.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** The live-event browser interaction could not be observed until a backend snapshot emits a change event. Existing three Oxlint warnings remain. Production build emits the Vite bundle-size advisory.
- **Diffstat:** 13 files changed, 269 insertions(+), 12 deletions(-).
- **Commit:** `3789094` (`F6: add live change feed`).

## F8 — Replay hour clock

- **Implementation:** Added a collapsed replay control under the map, a 24-hour Houston profile with flagged bars and care-gap markers, six pinned-day preset chips, a native hour slider, and labelled scenario banners. The chosen UTC hour is stored in the hash. Scenario scores and care gaps load independently from live data after a 150 ms debounce; a newer hour aborts the prior request. A failed request keeps the previous replay and offers retry. The map, status bar, inspector explanation/report links, and care planner use the selected scenario hour; the live worker and change feed remain separate. The zero-gap care planner shortcut selects the peak flagged preset.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (10 files, 66 tests); `npm run build` passed (1,381.76 kB JS / 390.78 kB gzip, 524.31 kB map worker; Vite bundle-size advisory); `npm run lint` completed with 3 pre-existing warnings in `state/instance.ts` and `ui/components.tsx`; `npm run contrast` passed 23 checks; `python ../scripts/lint_wording.py` reported 0 findings. Tests cover pinned date and 24-hour profile, six presets, scenario response labels, separate live data, hash round-trip, and debounce/cancellation.
- **Browser gate:** Controls were collapsed by default. Opening them displayed 24 hours and six presets for saved replay day 2026-12-04. Peak preset selected 08:00 Houston, showed 191 flagged and 32 care gaps, changed the chip to `SCENARIO 08:00`, and applied the steel-blue frame. One slider step to 09:00 updated the URL and displayed 189 flagged; the scenario score request completed 164.3 ms after the keyboard step. The separate change feed stayed labelled live, while its summary counts matched the scenario status bar. Back to live removed `at` from the hash, restored `REPLAY WEATHER`, and kept the page mounted. The care planner's peak button selected 08:00 and 191 flagged. A selected cell's explain request and Markdown report link both carried the same `at` value.
- **Pass-when gate:** The profile counts and selected scenario counts agree; Back to live restores the live view without reload. The observed scenario request plus UI update was within 300 ms for a slider step. **Passed.**
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** Three pre-existing Oxlint warnings remain. The production build emits Vite's bundle-size advisory. F6's real-event browser check remains NOT RUN because the replay ticks produced no event rows.
- **Diffstat:** 17 files changed, 688 insertions(+), 44 deletions(-).
- **Commit:** `2cdb8f0`.

## F9 — Actions and public ledger

The Authority register filters by stage, priority, category and text. A selected cell opens the create form with a public area label. The drawer saves progress and stage transitions through the API. The public ledger selects the seven public fields.

- Browser gate PASS. Against a real API with replay weather and an isolated SQLite file, WM-0001 went from Open to In progress, Completed and Verified. Its public row persisted after reload and contained neither its cell nor its private description.
- Typecheck and build passed. Vitest passed 72 tests in 11 files. Wording had 0 findings, contrast passed 23 checks, and check_protected.sh printed OK.
- BLOCKERS: the action contract exposes creation and latest update times. The drawer also lists successful updates seen while it is open. Earlier individual updates cannot be loaded through this contract.

## F10 — Printable reports and limits

- F9 commit 98ecf81 changed 11 files (+645/−6).
- PASS. Chrome printed both a live report and a saved-hour report on one A4 page each. All 60 About table cells matched the model card text exactly. The limits list ended at 564 px on a 1366 × 768 viewport.
- Typecheck and production build passed, 73 tests passed in 12 files, wording had 0 findings and check_protected.sh printed OK. The build still has the Vite chunk advisory.

## F11 — Polish and freeze

The compiled app returned HTTP 200 at `http://127.0.0.1:8000/`. Chrome received a real snapshot on `ws://127.0.0.1:8000/ws/risk`. Closing that connection produced the polling indicator, followed by the live indicator on reconnection. The document retained its original navigation timestamp. The server used labelled replay weather.

| Check | Observed result |
| --- | --- |
| Production map performance | First scored paint 1,595.5 ms. One snapshot updated 846 cells in 1.1 ms. Compressed JavaScript, including the map worker, totalled 546,118 bytes. |
| Accessibility | Lighthouse accessibility scored 100 on Map and 100 on Care. Enter opened an action. Escape closed its drawer and returned focus to Open. The keyboard selection check for cells is recorded under F5. |
| Contrast and legend | 23 contrast checks passed. Sampled greyscale values for the five risk colours decreased in order from 231 to 218, 175, 108 and 50. |
| Rehearsals | Three automated Chrome runs completed on desktop (1440 × 900), phone (390 × 844) and tablet (768 × 1024) without horizontal page overflow. Each selected peak replay, visited Care, opened a report, returned to live, created and verified an action and reloaded its public entry. |
| Storage and video | The rehearsals used an isolated SQLite database seeded with five demos. The resulting action IDs were WM-0009 through WM-0011. A separate run produced a 15.2-second WebM backup. |
| Offline presentation | With tile requests blocked, the plain map and replay label were visible. A degraded status message displayed the stale banner. The browser also blocked the weather host. The backend used saved weather for this rehearsal. |
| Build | Typecheck, production build and all 73 Vitest tests in 12 files passed. Wording had 0 findings. The protected-file check printed OK. |

### Panel-state observations

The table records the visible states from controlled browser requests and socket messages. Shared states refer to the indication rendered by the enclosing panel.

| Panel | Loading | Empty | Error | Stale |
| --- | --- | --- | --- | --- |
| Map, status and top cells | Loading map cells | Waiting for first scored cells | Map cells unavailable, plain map on tile loss | Status banner shown |
| Change feed | Shares live connection status | No changes since opening | Feed unavailable when endpoint returns 404 | Gives a reason for receiving no new rows |
| Inspector | Loading explanation | No inspection prompts | Details unavailable | Flag status unavailable |
| Replay clock | Loading saved day | A valid pinned day has 24 hours | Retry profile | Saved scenario weather has a fixed source |
| Care list | Shares map and socket status | Filters returned no matching cells | Shares map error, no separate care error banner checked | Care-gap status unavailable |
| Authority actions | Loading actions | No actions yet | Actions unavailable | Stored actions read independently of weather |
| Create and detail drawer | Loading action details | Empty title validation | Action not found, Retry recovered | New action showed unavailable snapshot context |
| Public ledger | Loading ledger | No public actions | Ledger unavailable | Stored rows read independently of weather |
| Cell report | Loading report | Unknown cell uses error state | Report unavailable | Report showed STALE and a dash for the flag |
| About | Loading card | A valid card has limits | Model card unavailable, static limits visible | Card is independent of weather |

Lighthouse and keyboard spot checks did not exercise every keyboard-only journey, every control's physical touch size or a human screen reader. Representative layouts were checked on the three sizes. F6's real change-event observation and F4's true-live weather variant remain open. Vite retained the large-chunk advisory. Oxlint also reported effect and fast-refresh warnings. The action API does not expose a complete historical timeline.

F10 changed seven files (+139/−2). F11 changed 15 files (+126/−34), including four screenshots linked in the [frontend README](README.md).
